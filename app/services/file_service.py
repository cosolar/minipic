import asyncio
import re
from datetime import datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import delete as sa_delete
from sqlalchemy import func, or_, select
from sqlalchemy import update as sa_update
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients import rustfs
from app.config import settings
from app.db.base import AsyncSessionLocal
from app.db.models import (
    Album,
    AlbumItem,
    Favorite,
    RustfsMetaData,
    User,
)
from app.schemas.file import FileQuery
from app.services import alert_service, storage_config, usage_service
from app.utils.log import get_logger
from app.utils.snowflake import gen_id
from app.utils.time import now_shanghai

log = get_logger("file")


async def attach_owner_names(session: AsyncSession, outs: list) -> list:
    """为 FileOut 列表补齐 owner_name（昵称优先、其次用户名；无上传人时回退 SYSTEM）。"""
    ids: set[int] = set()
    for out in outs:
        oid = getattr(out, "owner_id", None)
        if oid:
            try:
                ids.add(int(oid))
            except (TypeError, ValueError):
                pass
    names: dict[int, str] = {}
    avatars: dict[int, str] = {}
    if ids:
        rows = (
            await session.execute(
                select(User.id, User.nickname, User.username, User.avatar).where(User.id.in_(ids))
            )
        ).all()
        for uid, nickname, username, avatar in rows:
            show = (nickname or "").strip() or (username or "").strip()
            if show:
                names[int(uid)] = show
            if avatar and str(avatar).startswith("data:image/"):
                avatars[int(uid)] = f"/api/auth/avatar/{int(uid)}"
    for out in outs:
        uid = None
        oid = getattr(out, "owner_id", None)
        if oid:
            try:
                uid = int(oid)
            except (TypeError, ValueError):
                uid = None
        out.owner_name = names.get(uid) if uid is not None else None
        if not out.owner_name:
            out.owner_name = "SYSTEM"
        out.owner_avatar = avatars.get(uid) if uid is not None else None
    return outs


async def create(session: AsyncSession, **kwargs) -> RustfsMetaData:
    from app.utils.tags import normalize_tags

    if "tags" in kwargs:
        kwargs["tags"] = normalize_tags(kwargs.get("tags"))
    elif kwargs.get("tags") is None:
        kwargs.setdefault("tags", "")
    rec = RustfsMetaData(id=gen_id(), **kwargs)
    session.add(rec)
    await session.commit()
    await session.refresh(rec)
    # 写入后刷新该用户物化占用（配额校验与统计走快照）
    if rec.owner_id is not None:
        try:
            await usage_service.refresh_owner(session, rec.owner_id)
        except Exception as e:
            log.warning("刷新存储占用快照失败 owner=%s error=%s", rec.owner_id, e)
    return rec


async def get(session: AsyncSession, id_: int) -> RustfsMetaData | None:
    return await session.get(RustfsMetaData, id_)


# 内容去重锁：同 (bucket, md5) 的并发上传在「查重→写入」窗口内串行化，
# 避免两个请求同时查不到记录、各自创建一份。不能对 (bucket, md5) 建唯一索引
# ——S3 网关语义要求同内容的不同 key 各有独立记录，唯一约束会直接冲突。
# 使用引用计数锁：最后一个持有者释放后自动从字典移除，长期运行不会累积泄漏。
_dedup_locks: dict[tuple[str, str], object] = {}


async def dedup_lock(bucket: str, md5: str):
    """获取指定 (bucket, md5) 的串行化锁（上传路径去重窗口用）。"""
    from app.utils.locks import get_refcounted_lock

    return get_refcounted_lock(_dedup_locks, (bucket, md5))


async def get_by_md5(
    session: AsyncSession,
    md5: str,
    bucket: str | None = None,
    owner_id: int | None = None,
) -> RustfsMetaData | None:
    """按内容 MD5 查找已有记录（用于秒传去重）。

    bucket 必填：去重必须限定在目标桶内。若不限制，把同一文件传到 B 桶时
    会命中 A 桶的记录并返回"秒传成功"，但 B 桶实际并无该对象，
    后续下载/删除全部指向错误位置。

    注意：同一 md5 在同桶内可能存在多条记录——S3 网关语义要求每个 key
    都有一条自己的记录，秒传拷贝后同内容会落在不同 key 上。因此这里是
    「任意一条即可」的取法（优先最新），绝不能 scalar_one_or_none，
    否则一旦出现第二条同内容记录，后续上传全部 502。
    """
    stmt = (
        select(RustfsMetaData)
        .where(RustfsMetaData.md5 == md5, RustfsMetaData.status == 1)
        .order_by(RustfsMetaData.id.desc())
    )
    if bucket:
        stmt = stmt.where(RustfsMetaData.bucket == bucket)
    # 多租户：内容去重只在同一归属用户内复用记录，避免跨用户共享记录后
    # 一方删除导致另一方外链失效；owner_id=None 表示平台级调用（不限归属）
    if owner_id is not None:
        stmt = stmt.where(RustfsMetaData.owner_id == owner_id)
    res = await session.execute(stmt.limit(1))
    return res.scalars().first()


async def get_by_object_key(
    session: AsyncSession, bucket: str, object_key: str, owner_id: int | None = None
) -> RustfsMetaData | None:
    """按 (bucket, object_key) 查记录；多租户下不同租户可同名桶同 key，
    传入 owner_id 时限定归属，未传时返回最早的一条（兼容平台级/代理入口）。"""
    stmt = select(RustfsMetaData).where(
        RustfsMetaData.object_key == object_key, RustfsMetaData.bucket == bucket
    )
    if owner_id is not None:
        stmt = stmt.where(RustfsMetaData.owner_id == owner_id)
    res = await session.execute(stmt.order_by(RustfsMetaData.id.asc()).limit(1))
    return res.scalars().first()


async def find_by_object_key(
    session: AsyncSession, bucket: str, object_key: str
) -> list[RustfsMetaData]:
    """按 (bucket, object_key) 返回所有租户下的记录（公开代理入口用于解析归属）。"""
    stmt = (
        select(RustfsMetaData)
        .where(RustfsMetaData.object_key == object_key, RustfsMetaData.bucket == bucket)
        .order_by(RustfsMetaData.id.asc())
    )
    res = await session.execute(stmt)
    return list(res.scalars().all())


async def list_files(
    session: AsyncSession, q: FileQuery, owner_id: int | None = None
) -> tuple[list[RustfsMetaData], int]:
    """分页查询正常状态（status=1）的用户对象。

    - owner_id 非空时只返回该用户的数据（普通用户）；None 表示平台级查询（管理员）。
    - 平台内部派生对象（derived/ 前缀）不属于用户图库，任何查询都不应暴露。
    """
    conds = [
        RustfsMetaData.status == 1,
        ~RustfsMetaData.object_key.like("derived/%"),
    ]
    if owner_id is not None:
        conds.append(RustfsMetaData.owner_id == owner_id)

    if q.keyword:
        kw = q.keyword.strip()
        if kw:
            conds.append(
                or_(
                    RustfsMetaData.original_name.contains(kw),
                    RustfsMetaData.file_name.contains(kw),
                    RustfsMetaData.remark.contains(kw),
                )
            )
    if q.ext:
        exts = [e.strip().lower() for e in q.ext.split(",") if e.strip()]
        if exts:
            conds.append(RustfsMetaData.ext.in_(exts))
    if q.bucket:
        conds.append(RustfsMetaData.bucket == q.bucket)
    if q.md5:
        conds.append(RustfsMetaData.md5 == q.md5)
    if q.min_size is not None:
        conds.append(RustfsMetaData.size >= q.min_size)
    if q.max_size is not None:
        conds.append(RustfsMetaData.size <= q.max_size)
    if q.start_date:
        try:
            conds.append(RustfsMetaData.created_at >= datetime.fromisoformat(q.start_date))
        except ValueError:
            pass
    if q.tag:
        tag = (q.tag or "").strip()
        if tag:
            conds.append(
                or_(
                    RustfsMetaData.tags == tag,
                    RustfsMetaData.tags.like(f"{tag},%"),
                    RustfsMetaData.tags.like(f"%,{tag}"),
                    RustfsMetaData.tags.like(f"%,{tag},%"),
                )
            )
    if q.end_date:
        try:
            conds.append(RustfsMetaData.created_at <= datetime.fromisoformat(q.end_date))
        except ValueError:
            pass

    # 直接 count 主表条件，避免 MySQL 把带 WHERE 的子查询物化后全量计数
    total = (
        await session.execute(select(func.count()).select_from(RustfsMetaData).where(*conds))
    ).scalar_one()

    sort_fields = {"created_at", "updated_at", "size"}
    sort_by = q.sort_by if q.sort_by in sort_fields else "created_at"
    sort_col = getattr(RustfsMetaData, sort_by)
    order = q.order if q.order in ("asc", "desc") else "desc"
    page = max(1, int(q.page or 1))
    page_size = min(max(1, int(q.page_size or 20)), 200)
    stmt = (
        select(RustfsMetaData)
        .where(*conds)
        .order_by(sort_col.asc() if order == "asc" else sort_col.desc())
        .limit(page_size)
        .offset((page - 1) * page_size)
    )
    res = await session.execute(stmt)
    items = list(res.scalars().all())
    return items, total


async def list_objects_page(
    session: AsyncSession,
    bucket: str,
    owner_id: int | None,
    *,
    prefix: str = "",
    start_after: str = "",
    limit: int = 1000,
) -> tuple[list[RustfsMetaData], bool]:
    """S3 ListObjectsV2 分页查询：按 object_key 升序返回正常对象，支持 prefix/续页。

    返回 (本页记录, 是否还有下一页)。用于替代一次性列出整桶，避免大桶截断。
    """
    limit = max(1, min(int(limit or 1000), 1000))
    stmt = select(RustfsMetaData).where(
        RustfsMetaData.status == 1,
        RustfsMetaData.bucket == bucket,
        ~RustfsMetaData.object_key.like("derived/%"),
    )
    if owner_id is not None:
        stmt = stmt.where(RustfsMetaData.owner_id == owner_id)
    if prefix:
        escaped = prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        stmt = stmt.where(RustfsMetaData.object_key.like(f"{escaped}%", escape="\\"))
    if start_after:
        stmt = stmt.where(RustfsMetaData.object_key > start_after)
    stmt = stmt.order_by(RustfsMetaData.object_key.asc()).limit(limit + 1)
    rows = list((await session.execute(stmt)).scalars().all())
    return rows[:limit], len(rows) > limit


async def used_bytes(session: AsyncSession, owner_id: int | None = None) -> dict:
    """统计实际占用：原图 + 派生版本（读取 storage_usage 物化快照）。

    口径：status 0/1 的对象仍真实占用存储（回收站里的对象在彻底删除前同样计入），
    status=2（存储端已缺失）不计。owner_id=None 返回平台合计。
    """
    return await usage_service.get_usage(session, owner_id)


async def stats(session: AsyncSession, owner_id: int | None = None) -> dict:
    """返回文件统计：原图大小/数量 + 派生大小 + 合计占用。"""
    cond = [RustfsMetaData.status == 1, ~RustfsMetaData.object_key.like("derived/%")]
    if owner_id is not None:
        cond.append(RustfsMetaData.owner_id == owner_id)
    size_res = await session.execute(
        select(func.coalesce(func.sum(RustfsMetaData.size), 0)).where(*cond)
    )
    count_res = await session.execute(select(func.count()).where(*cond))
    usage = await used_bytes(session, owner_id)
    return {
        "total_size": int(size_res.scalar_one() or 0),
        "total_count": int(count_res.scalar_one() or 0),
        "variant_size": usage["variants"],
        "used_size": usage["total"],
    }


async def _human_gb(nbytes: int) -> str:
    return f"{nbytes / (1024 ** 3):.2f} GB"


async def check_quota(session: AsyncSession, add_bytes: int, owner_id: int | None = None) -> None:
    """写入前校验配额，超限抛 413。

    配额分两层：
    1. 平台统一存储配置里的配额（storage_settings.quota_gb），按平台全部用户已用空间校验；
    2. 可选的用户个人配额（users.quota_gb>0），由管理员在「用户管理」中设置。
    派生版本随原图生成，不单独预留（相对原图占比小且可再生成）。
    """
    add = int(add_bytes or 0)
    if add <= 0:
        return
    cfg = storage_config.get_storage_config(owner_id)
    storage_limit = int(cfg.quota_gb or 0) * 1024 ** 3
    if storage_limit > 0:
        used = (await used_bytes(session))["total"]
        pct = int(used * 100 / storage_limit) if storage_limit else 0
        if pct >= int(site_threshold()):
            alert_service.notify_async(
                "quota",
                "平台存储配额告警",
                alert_service.quota_message("平台", used, storage_limit),
                key="quota:platform",
                extra={"used": used, "limit": storage_limit, "percent": pct},
            )
        if used + add > storage_limit:
            alert_service.notify_async(
                "quota_exceeded",
                "平台存储配额已满",
                f"平台存储配额已用尽，新的上传将被拒绝。{alert_service.quota_message('平台', used + add, storage_limit)}",
                key="quota:platform",
                level="critical",
                extra={"used": used + add, "limit": storage_limit},
            )
            raise HTTPException(
                status_code=413,
                detail=(
                    f"平台存储配额不足：已用 {await _human_gb(used)} / 配额 {cfg.quota_gb} GB，"
                    f"本次需要 {await _human_gb(add)}"
                ),
            )
    if owner_id is not None:
        user = await session.get(User, owner_id)
        user_quota = int(user.quota_gb or 0) if user else 0
        if user_quota > 0:
            limit = user_quota * 1024 ** 3
            used = (await used_bytes(session, owner_id))["total"]
            pct = int(used * 100 / limit) if limit else 0
            if pct >= int(site_threshold()):
                alert_service.notify_async(
                    "quota",
                    "个人存储配额告警",
                    alert_service.quota_message(
                        f"用户 {user.username}（ID {owner_id}）的", used, limit
                    ),
                    key=f"quota:user:{owner_id}",
                    extra={"user_id": owner_id, "used": used, "limit": limit, "percent": pct},
                )
            if used + add > limit:
                alert_service.notify_async(
                    "quota_exceeded",
                    "个人存储配额已满",
                    f"用户 {user.username} 的上传因个人配额不足被拒绝。{alert_service.quota_message('个人', used + add, limit)}",
                    key=f"quota:user:{owner_id}",
                    level="critical",
                    extra={"user_id": owner_id, "used": used + add, "limit": limit},
                )
                raise HTTPException(
                    status_code=413,
                    detail=(
                        f"个人存储配额不足：已用 {await _human_gb(used)} / 配额 {user_quota} GB，"
                        f"本次需要 {await _human_gb(add)}"
                    ),
                )


def site_threshold() -> int:
    """配额告警阈值百分比（来自站点设置，默认 90）。"""
    from app.services import site_config

    return max(1, min(int(site_config.get_site_config().alert_quota_percent or 90), 100))


async def list_buckets(session: AsyncSession, owner_id: int | None = None) -> list[dict]:
    """返回各桶的文件数量统计（仅正常状态）。

    管理员返回存储端全部桶并叠加计数；普通用户仅返回自己名下的桶（含专属桶），
    不暴露平台其他用户的存储桶。存储端不可达时回退纯本地元数据聚合。
    """
    # 普通用户（owner_id 非空）只统计自己的文件；管理员（None）统计全平台文件
    scope = owner_id
    # 1) 优先从存储端获取真实桶列表
    try:
        rustfs_buckets = await rustfs.list_buckets(owner_id=owner_id)
    except Exception as e:  # 存储端不可达时回退本地元数据
        log.warning("从存储端拉取桶列表失败，回退本地元数据聚合：%s", e)
        rustfs_buckets = None

    cond = [RustfsMetaData.status == 1, ~RustfsMetaData.object_key.like("derived/%")]
    if scope is not None:
        cond.append(RustfsMetaData.owner_id == scope)

    if rustfs_buckets is None:
        res = await session.execute(
            select(RustfsMetaData.bucket, func.count())
            .where(*cond)
            .group_by(RustfsMetaData.bucket)
            .order_by(func.count().desc())
        )
        # cond 已限定 owner_id=scope（本人），所有聚合桶均为本人数据；确保专属桶在列
        out = [{"bucket": b, "count": c} for b, c in res.all()]
        if scope is not None:
            from app.utils.bucket import personal_bucket_name

            own = personal_bucket_name(scope)
            if not any(r["bucket"] == own for r in out):
                out.insert(0, {"bucket": own, "count": 0})
        return out

    # 2) 以 RustFS 桶为权威集合，统计每个桶的元数据数量
    # 按创建时间正序排序（creation_date 缺失时排到最后）
    rustfs_buckets = sorted(
        rustfs_buckets,
        key=lambda b: b.get("creation_date") or datetime.max,
    )
    names = [b["name"] for b in rustfs_buckets]
    if scope is not None:
        # 普通用户只能看到自己名下的桶（本人专属桶 + 名下历史记录所在桶），不暴露平台其他桶
        from app.utils.bucket import personal_bucket_name

        own_personal = personal_bucket_name(scope)
        owned_rows = await session.execute(
            select(RustfsMetaData.bucket).where(RustfsMetaData.owner_id == scope).distinct()
        )
        allowed = {own_personal, *(r[0] for r in owned_rows.all())}
        names = [n for n in names if n in allowed]
        if own_personal not in names:
            names.insert(0, own_personal)
    if names:
        res = await session.execute(
            select(RustfsMetaData.bucket, func.count())
            .where(*cond, RustfsMetaData.bucket.in_(names))
            .group_by(RustfsMetaData.bucket)
        )
        count_map = {b: c for b, c in res.all()}
    else:
        count_map = {}
    # 保持 RustFS 返回的桶顺序，无元数据的桶计数为 0
    return [{"bucket": n, "count": count_map.get(n, 0)} for n in names]


async def update(session: AsyncSession, rec: RustfsMetaData, **kwargs) -> RustfsMetaData:
    for k, v in kwargs.items():
        if v is not None:
            setattr(rec, k, v)
    rec.updated_at = now_shanghai()
    await session.commit()
    await session.refresh(rec)
    return rec


async def overwrite_fields(
    session: AsyncSession, rec: RustfsMetaData, **kwargs
) -> RustfsMetaData:
    """整字段覆盖写入（None 也会写入，区别于 update 的部分更新语义）。

    用于同名 key 被覆盖上传：元数据必须完整反映新对象，
    update 会跳过 None，从而残留旧对象的宽高/类型等字段。
    """
    for k, v in kwargs.items():
        setattr(rec, k, v)
    rec.updated_at = now_shanghai()
    await session.commit()
    await session.refresh(rec)
    return rec


async def delete(session: AsyncSession, rec: RustfsMetaData) -> None:
    """仅删除元数据行（低层方法，不做清理；业务删除请用 recycle/purge）。"""
    await session.delete(rec)
    await session.commit()


# ----------------------------- 对象生命周期（回收站 / 彻底删除） ----------------------------- #


async def recycle(session: AsyncSession, rec: RustfsMetaData, operator: str | None = None) -> RustfsMetaData:
    """移入回收站（软删除）：保留对象与相册/收藏引用，可恢复；到期由巡检彻底清理。"""
    if rec.status == 0:
        return rec
    rec.status = 0
    rec.deleted_at = now_shanghai()
    rec.deleted_by = operator
    rec.updated_at = now_shanghai()
    await session.commit()
    await session.refresh(rec)
    log.info("移入回收站 file_id=%s key=%s operator=%s", rec.id, rec.object_key, operator)
    return rec


async def restore(session: AsyncSession, rec: RustfsMetaData, operator: str | None = None) -> RustfsMetaData:
    """从回收站恢复；恢复前确认存储端对象仍存在，否则提示无法恢复。"""
    if rec.status != 0:
        raise HTTPException(status_code=400, detail="该文件不在回收站中")
    try:
        await rustfs.head_object(rec.object_key, bucket=rec.bucket, owner_id=rec.owner_id)
    except Exception:
        raise HTTPException(status_code=409, detail="源文件在存储中已不存在，无法恢复")
    rec.status = 1
    rec.deleted_at = None
    rec.deleted_by = None
    rec.updated_at = now_shanghai()
    await session.commit()
    await session.refresh(rec)
    log.info("从回收站恢复 file_id=%s operator=%s", rec.id, operator)
    return rec


async def references(session: AsyncSession, rec: RustfsMetaData) -> dict:
    """查询文件被引用情况，用于删除前的影响提示。"""
    album_rows = (
        await session.execute(
            select(Album.id, Album.name)
            .join(AlbumItem, AlbumItem.album_id == Album.id)
            .where(AlbumItem.file_id == rec.id)
        )
    ).all()
    fav_count = int(
        (
            await session.execute(
                select(func.count()).select_from(Favorite).where(Favorite.file_id == rec.id)
            )
        ).scalar_one()
        or 0
    )
    return {
        "albums": [{"id": str(a), "name": n} for a, n in album_rows],
        "favorite_count": fav_count,
        "retention_days": int(settings.RECYCLE_RETENTION_DAYS or 0),
    }


async def _remove_references(session: AsyncSession, file_id: int) -> None:
    """清理相册/收藏/短链引用以及封面指针（彻底删除时调用）。"""
    from app.db.models import ShortLink

    await session.execute(sa_delete(ShortLink).where(ShortLink.file_id == file_id))
    await session.execute(sa_delete(AlbumItem).where(AlbumItem.file_id == file_id))
    await session.execute(sa_delete(Favorite).where(Favorite.file_id == file_id))
    await session.execute(
        sa_update(Album).where(Album.cover_file_id == file_id).values(cover_file_id=None)
    )


async def purge(
    session: AsyncSession,
    rec: RustfsMetaData,
    operator: str | None = None,
    *,
    strict: bool = True,
) -> None:
    """彻底删除：存储对象 + 派生版本 + 相册/收藏引用 + 元数据，不可恢复。

    strict=True 时对象删除失败会抛 502 并保留元数据（接口语义：不谎报成功）；
    后台清理（到期回收、空回收站）传 strict=False，失败项保留待下轮。
    """
    from app.services import image_service

    try:
        await rustfs.delete_object(rec.object_key, bucket=rec.bucket, owner_id=rec.owner_id)
    except Exception as e:
        log.warning("彻底删除：存储对象删除失败 file_id=%s key=%s error=%s", rec.id, rec.object_key, e)
        if strict:
            raise HTTPException(status_code=502, detail=f"存储删除失败：{e}")
    try:
        await image_service.cleanup_variants(session, rec.id, owner_id=rec.owner_id)
    except Exception as e:
        log.warning("彻底删除：清理派生版本失败 file_id=%s error=%s", rec.id, e)
    try:
        await _remove_references(session, rec.id)
    except Exception as e:
        log.warning("彻底删除：清理引用失败 file_id=%s error=%s", rec.id, e)
    owner_id = rec.owner_id
    await session.delete(rec)
    await session.commit()
    if owner_id is not None:
        try:
            await usage_service.refresh_owner(session, owner_id)
        except Exception as e:
            log.warning("刷新存储占用快照失败 owner=%s error=%s", owner_id, e)
    log.info("彻底删除完成 file_id=%s key=%s operator=%s", rec.id, rec.object_key, operator)


async def _purge_by_id(file_id: int, operator: str | None, strict: bool) -> tuple[int, str | None]:
    async with AsyncSessionLocal() as session:
        rec = await session.get(RustfsMetaData, file_id)
        if not rec:
            return file_id, None
        try:
            await purge(session, rec, operator, strict=strict)
            return file_id, None
        except Exception as e:
            try:
                await session.rollback()
            except Exception:
                pass
            return file_id, str(e)


async def purge_many(
    ids: list[int], operator: str | None = None, *, strict: bool = True, concurrency: int = 6
) -> dict:
    """并发彻底删除多条记录（每条独立 session），返回 deleted / failed。"""
    sem = asyncio.Semaphore(max(1, concurrency))

    async def _one(fid: int):
        async with sem:
            return await _purge_by_id(fid, operator, strict)

    results = await asyncio.gather(*(_one(int(i)) for i in ids))
    deleted = [fid for fid, err in results if err is None]
    failed = [{"id": fid, "error": err} for fid, err in results if err is not None]
    return {"deleted": deleted, "failed": failed}


async def empty_trash(session: AsyncSession, owner_id: int | None = None, operator: str | None = None) -> dict:
    """清空回收站（owner_id=None 仅用于平台级内部调用，API 一律传当前用户 ID）。"""
    stmt = select(RustfsMetaData.id).where(RustfsMetaData.status == 0)
    if owner_id is not None:
        stmt = stmt.where(RustfsMetaData.owner_id == owner_id)
    ids = [int(i) for i in (await session.execute(stmt)).scalars().all()]
    if not ids:
        return {"deleted": 0, "failed": []}
    res = await purge_many(ids, operator, strict=False)
    return {"deleted": len(res["deleted"]), "failed": res["failed"]}


async def list_trash(session: AsyncSession, owner_id: int | None, page: int, page_size: int) -> tuple[list[RustfsMetaData], int]:
    cond = [RustfsMetaData.status == 0, ~RustfsMetaData.object_key.like("derived/%")]
    if owner_id is not None:
        cond.append(RustfsMetaData.owner_id == owner_id)
    total = int(
        (await session.execute(select(func.count()).select_from(RustfsMetaData).where(*cond))).scalar_one()
        or 0
    )
    page = max(1, page)
    page_size = min(max(1, page_size), 100)
    rows = (
        await session.execute(
            select(RustfsMetaData)
            .where(*cond)
            .order_by(RustfsMetaData.deleted_at.desc(), RustfsMetaData.id.desc())
            .limit(page_size)
            .offset((page - 1) * page_size)
        )
    ).scalars().all()
    return list(rows), total


async def purge_expired(session: AsyncSession) -> int:
    """巡检清理：回收站超过保留天数的记录 + 缺失状态超期的元数据。返回清理条数。"""
    days = int(settings.RECYCLE_RETENTION_DAYS or 0)
    if days <= 0:
        return 0
    cutoff = now_shanghai() - timedelta(days=days)
    stmt = select(RustfsMetaData.id).where(
        or_(
            (RustfsMetaData.status == 0)
            & (RustfsMetaData.deleted_at.is_not(None))
            & (RustfsMetaData.deleted_at < cutoff),
            (RustfsMetaData.status == 2) & (RustfsMetaData.updated_at < cutoff),
        )
    )
    ids = [int(i) for i in (await session.execute(stmt)).scalars().all()]
    if not ids:
        return 0
    res = await purge_many(ids, "system", strict=False)
    log.info("回收站到期清理 attempted=%d deleted=%d failed=%d", len(ids), len(res["deleted"]), len(res["failed"]))
    return len(res["deleted"])


async def bulk_recycle(session: AsyncSession, ids: list[int], operator: str | None = None) -> dict:
    """批量移入回收站；不存在的 id 计入 not_found。"""
    res = await session.execute(select(RustfsMetaData).where(RustfsMetaData.id.in_(ids)))
    records = list(res.scalars().all())
    found = {r.id for r in records}
    now = now_shanghai()
    recycled: list[int] = []
    for rec in records:
        if rec.status == 1:
            rec.status = 0
            rec.deleted_at = now
            rec.deleted_by = operator
            rec.updated_at = now
            recycled.append(int(rec.id))
    await session.commit()
    return {"deleted": recycled, "not_found": [i for i in ids if i not in found]}


_EXT_CONTENT_TYPE = {
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "gif": "image/gif",
    "webp": "image/webp",
    "bmp": "image/bmp",
    "svg": "image/svg+xml",
    "ico": "image/x-icon",
    "pdf": "application/pdf",
    "mp4": "video/mp4",
    "mov": "video/quicktime",
}

_MD5_RE = re.compile(r"^[0-9a-fA-F]{32}$")
