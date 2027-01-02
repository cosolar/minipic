"""存储桶本地配置服务（平台统一）：展示名、用途、默认桶与上传开关。

桶本身由管理员配置的平台统一 S3 兼容存储管理；本服务只负责平台侧元数据，
所有用户共用同一套存储桶配置。上传时 `is_upload_enabled` 会检查本地记录的
enabled 状态：显式停用的桶拒绝上传。
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import AsyncSessionLocal
from app.db.models import StorageBucket
from app.utils.log import get_logger
from app.utils.snowflake import gen_id
from app.utils.time import now_shanghai

log = get_logger("bucket")


def _platform_owner() -> int | None:
    from app.services import storage_config

    return storage_config.get_platform_owner_id()


async def list_configs(
    session: AsyncSession, owner_id: int | None = None, *, include_personal: bool = False
) -> list[StorageBucket]:
    """列出平台存储桶配置。

    默认排除普通用户的个人专属桶（u{雪花ID}）：它们由系统按用户自动维护，
    不应出现在管理员的存储桶管理/默认桶候选中，也不能被误停用或删除。
    """
    from app.utils.bucket import is_personal_bucket_name

    res = await session.execute(select(StorageBucket).order_by(StorageBucket.created_at.asc()))
    rows = list(res.scalars().all())
    if not include_personal:
        rows = [r for r in rows if not is_personal_bucket_name(r.name)]
    return rows


async def get_config(
    session: AsyncSession, name: str, owner_id: int | None = None
) -> StorageBucket | None:
    from app.utils.bucket import normalize_bucket_alias

    res = await session.execute(
        select(StorageBucket).where(StorageBucket.name == normalize_bucket_alias(name))
    )
    return res.scalars().first()


async def get_default_name(session: AsyncSession | None = None, owner_id: int | None = None) -> str | None:
    """返回平台被设为默认且启用的桶名。"""
    stmt = select(StorageBucket.name).where(
        StorageBucket.is_default == 1, StorageBucket.enabled == 1
    )
    if session is not None:
        res = await session.execute(stmt)
        return res.scalars().first()
    async with AsyncSessionLocal() as s:
        res = await s.execute(stmt)
        return res.scalars().first()


async def is_upload_enabled(session: AsyncSession, name: str, owner_id: int | None = None) -> bool:
    """桶在平台本地配置中被显式停用时返回 False；未配置过视为允许。"""
    row = await get_config(session, name)
    return True if row is None else bool(row.enabled)


async def upsert_config(
    session: AsyncSession,
    *,
    name: str,
    owner_id: int | None = None,
    label: str | None = None,
    purpose: str | None = None,
    is_default: bool | None = None,
    enabled: bool | None = None,
    operator: str | None = None,
) -> StorageBucket:
    row = await get_config(session, name)
    if row is None:
        row = StorageBucket(
            id=gen_id(),
            owner_id=owner_id or _platform_owner(),
            name=name,
            label=(label or "").strip() or None,
            purpose=(purpose or "").strip() or None,
            is_default=1 if (is_default or False) else 0,
            enabled=1 if (enabled is None or enabled) else 0,
        )
        session.add(row)
    else:
        if label is not None:
            row.label = label.strip() or None
        if purpose is not None:
            row.purpose = purpose.strip() or None
        if enabled is not None:
            row.enabled = 1 if enabled else 0
        if is_default is not None:
            row.is_default = 1 if is_default else 0
    if row.is_default:
        # 默认桶在平台范围内互斥
        stmt = select(StorageBucket).where(
            StorageBucket.is_default == 1, StorageBucket.name != name
        )
        others = (await session.execute(stmt)).scalars().all()
        for other in others:
            other.is_default = 0
    row.updated_at = now_shanghai()
    await session.commit()
    await session.refresh(row)
    log.info(
        "更新存储桶配置 bucket=%s default=%s enabled=%s operator=%s",
        name, row.is_default, row.enabled, operator,
    )
    return row


async def delete_config(session: AsyncSession, row: StorageBucket) -> None:
    await session.delete(row)
    await session.commit()
