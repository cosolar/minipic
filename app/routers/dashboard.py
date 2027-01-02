"""工作台概览数据：管理员查看全平台图片与访问统计；普通用户仅统计自己的资产与访问。"""
from datetime import datetime, time

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import get_session
from app.db.models import AccessStatDaily, RustfsMetaData, User
from app.routers.auth import get_current_user
from app.schemas.file import FileOut, FileQuery
from app.services import (
    album_service,
    favorite_service,
    file_service,
    storage_config,
    token_service,
    visit_service,
)
from app.utils.time import now_shanghai

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/overview", summary="工作台概览数据")
async def overview(
    current: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    cfg = storage_config.get_storage_config(current.id)
    # 管理员查看全平台图片与访问统计（scope=None）；普通用户仅限自己
    scope = None if current.role == "admin" else current.id

    stats = await file_service.stats(session, owner_id=scope)
    today = now_shanghai().date()
    today_start = datetime.combine(today, time.min)

    upload_cond = [
        RustfsMetaData.status == 1,
        ~RustfsMetaData.object_key.like("derived/%"),
        RustfsMetaData.created_at >= today_start,
    ]
    if scope is not None:
        upload_cond.append(RustfsMetaData.owner_id == scope)
    today_uploaded = (
        await session.execute(select(func.count()).select_from(RustfsMetaData).where(*upload_cond))
    ).scalar_one()

    today_access = await visit_service.today_stats(session, owner_id=scope)
    all_access = await visit_service.total_stats(session, owner_id=scope)
    # Token / 相册 / 收藏属于个人资产，始终按当前登录用户统计
    token_count = await token_service.count_active(session, user_id=current.id)
    album_count = await album_service.count_albums(session, owner_id=current.id)
    favorite_count = await favorite_service.count(session, current.id)

    recent_items, _total = await file_service.list_files(
        session, FileQuery(page=1, page_size=8, sort_by="created_at", order="desc"), owner_id=scope
    )

    # 近 7 天上传趋势（按天分组；date() 在 MySQL / SQLite 均可用）
    days = 7
    start_day = (today.toordinal() - (days - 1))
    start_date = datetime.fromordinal(start_day)
    trend_cond = [
        RustfsMetaData.status == 1,
        ~RustfsMetaData.object_key.like("derived/%"),
        RustfsMetaData.created_at >= start_date,
    ]
    if scope is not None:
        trend_cond.append(RustfsMetaData.owner_id == scope)
    upload_rows = (
        await session.execute(
            select(func.date(RustfsMetaData.created_at), func.count())
            .where(*trend_cond)
            .group_by(func.date(RustfsMetaData.created_at))
        )
    ).all()
    upload_map = {str(d)[:10]: int(c) for d, c in upload_rows}
    view_days = await visit_service.daily_stats(session, days=days, owner_id=scope)
    trend = [
        {
            "day": d["day"],
            "uploads": upload_map.get(d["day"], 0),
            "views": d["views"],
            "unique_views": d["unique_views"],
            "bytes": d["bytes"],
        }
        for d in view_days
    ]

    return {
        "code": 0,
        "message": "ok",
        "total_count": int(stats["total_count"] or 0),
        "total_size": int(stats["total_size"] or 0),
        "variant_size": int(stats["variant_size"] or 0),
        "used_size": int(stats["used_size"] or 0),
        "quota_gb": cfg.quota_gb,
        "user_quota_gb": current.quota_gb,
        "today_uploaded": int(today_uploaded or 0),
        "today_views": today_access["views"],
        "today_unique_views": today_access["unique_views"],
        "today_bytes": today_access["bytes"],
        "total_views": all_access["views"],
        "total_unique_views": all_access["unique_views"],
        "total_bytes": all_access["bytes"],
        "token_count": token_count,
        "album_count": album_count,
        "favorite_count": favorite_count,
        "trend": trend,
        "recent": [
            o.model_dump(mode="json")
            for o in await file_service.attach_owner_names(
                session, [FileOut.model_validate(i) for i in recent_items]
            )
        ],
    }


@router.get("/insights", summary="工作台增强统计：格式分布、热点图片、存储排行、桶分布与访问峰值")
async def insights(
    current: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    # 先落库内存缓冲中的访问统计，保证热点图片统计实时可见
    await visit_service.flush_pending(session)
    scope = None if current.role == "admin" else current.id
    base_cond = [
        RustfsMetaData.status == 1,
        ~RustfsMetaData.object_key.like("derived/%"),
    ]
    if scope is not None:
        base_cond.append(RustfsMetaData.owner_id == scope)

    # 格式分布
    fmt_rows = (
        await session.execute(
            select(
                func.coalesce(RustfsMetaData.ext, "unknown"),
                func.count(),
                func.coalesce(func.sum(RustfsMetaData.size), 0),
            )
            .where(*base_cond)
            .group_by(RustfsMetaData.ext)
            .order_by(func.count().desc())
        )
    ).all()
    formats = [
        {"ext": ext or "unknown", "count": int(c or 0), "bytes": int(s or 0)}
        for ext, c, s in fmt_rows
    ]

    # 存储占用 Top 图片
    top_size_rows = (
        await session.execute(
            select(RustfsMetaData)
            .where(*base_cond)
            .order_by(RustfsMetaData.size.desc())
            .limit(5)
        )
    ).scalars().all()
    top_storage = [
        {
            "id": str(r.id),
            "name": r.original_name or r.file_name or r.object_key,
            "ext": r.ext,
            "size": int(r.size or 0),
            "width": r.width,
            "height": r.height,
        }
        for r in top_size_rows
    ]

    # 访问量 Top 图片
    view_cond = []
    if scope is not None:
        view_cond.append(AccessStatDaily.owner_id == scope)
    view_rows = (
        await session.execute(
            select(
                AccessStatDaily.file_id,
                func.coalesce(func.sum(AccessStatDaily.views), 0),
                func.coalesce(func.sum(AccessStatDaily.unique_views), 0),
            )
            .where(AccessStatDaily.file_id > 0, *view_cond)
            .group_by(AccessStatDaily.file_id)
            .order_by(func.sum(AccessStatDaily.views).desc())
            .limit(5)
        )
    ).all()
    view_ids = [int(fid) for fid, _v, _u in view_rows]
    file_map: dict[int, RustfsMetaData] = {}
    if view_ids:
        recs = (
            await session.execute(select(RustfsMetaData).where(RustfsMetaData.id.in_(view_ids)))
        ).scalars().all()
        file_map = {int(r.id): r for r in recs}
    top_files = []
    for fid, views, uniq in view_rows:
        rec = file_map.get(int(fid))
        top_files.append(
            {
                "id": str(fid),
                "name": (rec.original_name or rec.file_name or rec.object_key) if rec else "",
                "ext": rec.ext if rec else None,
                "views": int(views or 0),
                "unique_views": int(uniq or 0),
            }
        )

    # 桶分布
    bucket_rows = (
        await session.execute(
            select(
                RustfsMetaData.bucket,
                func.count(),
                func.coalesce(func.sum(RustfsMetaData.size), 0),
            )
            .where(*base_cond)
            .group_by(RustfsMetaData.bucket)
            .order_by(func.count().desc())
        )
    ).all()
    buckets = [
        {"bucket": b, "count": int(c or 0), "bytes": int(s or 0)}
        for b, c, s in bucket_rows
    ]

    # 近 30 天访问峰值与日均
    month = await visit_service.daily_stats(session, days=30, owner_id=scope)
    total_views = sum(d["views"] for d in month)
    peak = max(month, key=lambda d: d["views"]) if month else {"day": "", "views": 0}
    return {
        "code": 0,
        "message": "ok",
        "formats": formats,
        "top_storage": top_storage,
        "top_files": top_files,
        "buckets": buckets,
        "month_views": total_views,
        "avg_daily_views": round(total_views / 30, 1),
        "peak_day": peak,
        "trend_30d": month,
    }
