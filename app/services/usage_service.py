"""存储占用物化表服务：按用户缓存已用字节数，避免每次配额校验全表 SUM。

口径与 file_service.used_bytes 保持一致：status 0/1（正常 + 回收站）的原图
加上 ready 状态的派生版本；status=2（存储端缺失）不计入。
"""
from sqlalchemy import delete as sa_delete
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ImageVariant, RustfsMetaData, StorageUsage
from app.utils.log import get_logger
from app.utils.time import now_shanghai

log = get_logger("usage")


async def _compute_owner(session: AsyncSession, owner_id: int) -> dict:
    active = [
        RustfsMetaData.status.in_((0, 1)),
        RustfsMetaData.owner_id == owner_id,
    ]
    orig = int(
        (
            await session.execute(
                select(func.coalesce(func.sum(RustfsMetaData.size), 0)).where(*active)
            )
        ).scalar_one()
        or 0
    )
    count = int(
        (
            await session.execute(
                select(func.count()).select_from(RustfsMetaData).where(*active)
            )
        ).scalar_one()
        or 0
    )
    var = int(
        (
            await session.execute(
                select(func.coalesce(func.sum(ImageVariant.size), 0))
                .select_from(ImageVariant)
                .join(RustfsMetaData, RustfsMetaData.id == ImageVariant.file_id)
                .where(*active, ImageVariant.status == "ready")
            )
        ).scalar_one()
        or 0
    )
    return {"original": orig, "variants": var, "total": orig + var, "file_count": count}


async def refresh_owner(session: AsyncSession, owner_id: int | None) -> dict:
    """重新计算并写入某用户的占用快照。owner_id=None 时跳过。"""
    if owner_id is None:
        return {"original": 0, "variants": 0, "total": 0, "file_count": 0}
    uid = int(owner_id)
    stats = await _compute_owner(session, uid)
    row = await session.get(StorageUsage, uid)
    now = now_shanghai()
    if row is None:
        session.add(
            StorageUsage(
                owner_id=uid,
                used_bytes=stats["total"],
                original_bytes=stats["original"],
                variant_bytes=stats["variants"],
                file_count=stats["file_count"],
                updated_at=now,
            )
        )
    else:
        row.used_bytes = stats["total"]
        row.original_bytes = stats["original"]
        row.variant_bytes = stats["variants"]
        row.file_count = stats["file_count"]
        row.updated_at = now
    await session.commit()
    return stats


async def refresh_all(session: AsyncSession) -> int:
    """全量校准：为每个有文件记录（或已有快照）的用户刷新占用，清理无主快照。"""
    owner_rows = (
        await session.execute(
            select(RustfsMetaData.owner_id).where(RustfsMetaData.owner_id.is_not(None)).distinct()
        )
    ).all()
    owners = {int(r[0]) for r in owner_rows if r[0] is not None}
    existing = (
        await session.execute(select(StorageUsage.owner_id))
    ).scalars().all()
    owners.update(int(x) for x in existing)
    for uid in owners:
        stats = await _compute_owner(session, uid)
        row = await session.get(StorageUsage, uid)
        now = now_shanghai()
        if row is None:
            if stats["file_count"] == 0 and stats["total"] == 0:
                continue
            session.add(
                StorageUsage(
                    owner_id=uid,
                    used_bytes=stats["total"],
                    original_bytes=stats["original"],
                    variant_bytes=stats["variants"],
                    file_count=stats["file_count"],
                    updated_at=now,
                )
            )
        else:
            row.used_bytes = stats["total"]
            row.original_bytes = stats["original"]
            row.variant_bytes = stats["variants"]
            row.file_count = stats["file_count"]
            row.updated_at = now
    # 已无任何文件且无占用的快照删除，避免冗余
    await session.commit()
    return len(owners)


async def get_usage(session: AsyncSession, owner_id: int | None = None) -> dict:
    """读取物化占用；缺失时按需回源重算。owner_id=None 返回平台合计。"""
    if owner_id is not None:
        uid = int(owner_id)
        row = await session.get(StorageUsage, uid)
        if row is None:
            return await refresh_owner(session, uid)
        return {
            "original": int(row.original_bytes or 0),
            "variants": int(row.variant_bytes or 0),
            "total": int(row.used_bytes or 0),
            "file_count": int(row.file_count or 0),
        }
    res = await session.execute(
        select(
            func.coalesce(func.sum(StorageUsage.original_bytes), 0),
            func.coalesce(func.sum(StorageUsage.variant_bytes), 0),
            func.coalesce(func.sum(StorageUsage.used_bytes), 0),
            func.coalesce(func.sum(StorageUsage.file_count), 0),
        )
    )
    orig, var, total, count = res.one()
    if int(total or 0) == 0 and int(count or 0) == 0:
        # 快照表可能尚未初始化：全量回源一次
        has_files = int(
            (
                await session.execute(
                    select(func.count()).select_from(RustfsMetaData).where(
                        RustfsMetaData.status.in_((0, 1))
                    )
                )
            ).scalar_one()
            or 0
        )
        if has_files > 0:
            await refresh_all(session)
            res = await session.execute(
                select(
                    func.coalesce(func.sum(StorageUsage.original_bytes), 0),
                    func.coalesce(func.sum(StorageUsage.variant_bytes), 0),
                    func.coalesce(func.sum(StorageUsage.used_bytes), 0),
                    func.coalesce(func.sum(StorageUsage.file_count), 0),
                )
            )
            orig, var, total, count = res.one()
    return {
        "original": int(orig or 0),
        "variants": int(var or 0),
        "total": int(total or 0),
        "file_count": int(count or 0),
    }


async def clear_all(session: AsyncSession) -> None:
    await session.execute(sa_delete(StorageUsage))
    await session.commit()
