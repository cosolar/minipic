"""个人专属存储桶服务：注册自动建桶、桶归属与使用权限校验。

模型约定：
- 普通用户（role=user）：拥有唯一专属桶 `u{雪花ID}`（支持 `U{雪花ID}` 别名输入），
  只能在自己的专属桶上传/读写，访问其他存储桶一律 403；
- 管理员（role=admin）：可以使用平台所有存储桶。
- 所有桶都放在管理员配置的平台统一对象存储中（密钥仅后端持有），
  通过「每人一个独立物理桶」实现桶级隔离；文件物理路径即 `{桶名}/{文件路径}`。
"""
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients import rustfs
from app.db.models import StorageBucket, User
from app.services import storage_config
from app.utils.bucket import (
    is_personal_bucket_name,
    normalize_bucket_alias,
    personal_bucket_name,
)
from app.utils.log import get_logger
from app.utils.snowflake import gen_id
from app.utils.time import now_shanghai

log = get_logger("user-bucket")


async def ensure_personal_bucket(
    session: AsyncSession, user_id: int, *, create_remote: bool = True
) -> StorageBucket:
    """确保指定用户的专属桶存在（本地配置 + 存储端真实桶），幂等。"""
    uid = int(user_id)
    name = personal_bucket_name(uid)
    res = await session.execute(select(StorageBucket).where(StorageBucket.name == name).limit(1))
    row = res.scalars().first()
    if row is not None:
        if row.owner_id is None:
            row.owner_id = uid
            await session.commit()
        return row

    cfg = storage_config.get_storage_config()
    if create_remote and storage_config.is_storage_configured(cfg):
        try:
            await rustfs.create_bucket(name)
            log.info("已在对象存储创建用户专属桶 bucket=%s user_id=%s", name, uid)
        except HTTPException as e:
            if e.status_code == 409:
                log.info("用户专属桶已存在于对象存储 bucket=%s", name)
            else:
                log.warning("存储端创建专属桶返回错误（稍后上传时重试）bucket=%s detail=%s", name, e.detail)
        except Exception as e:
            log.warning("存储端创建专属桶失败（稍后上传时重试）bucket=%s error=%s", name, e)

    row = StorageBucket(
        id=gen_id(),
        owner_id=uid,
        name=name,
        label="个人专属桶",
        purpose="专属隔离存储桶（桶名含用户雪花ID）",
        is_default=0,  # 个人默认桶由 user_bucket_service 解析，不抢占平台全局默认桶标记
        enabled=1,
        created_at=now_shanghai(),
        updated_at=now_shanghai(),
    )
    session.add(row)
    try:
        await session.commit()
        await session.refresh(row)
    except IntegrityError:
        # 并发请求同时为同一用户建桶：回滚后读取已存在的记录
        await session.rollback()
        res = await session.execute(select(StorageBucket).where(StorageBucket.name == name).limit(1))
        existing = res.scalars().first()
        if existing is not None:
            return existing
        raise
    return row


# 本进程内已确认存在的个人物理桶：避免每次 S3 请求都向存储端重复探测/建桶
_remote_ensured: set[str] = set()


async def ensure_remote_bucket(name: str) -> None:
    """按需确保个人专属物理桶存在（S3 网关首次访问时懒创建，幂等）。"""
    if not name or name in _remote_ensured:
        return
    try:
        await rustfs.create_bucket(name)
        _remote_ensured.add(name)
        log.info("已按需创建个人专属物理桶 bucket=%s", name)
    except HTTPException as e:
        if e.status_code == 409:
            _remote_ensured.add(name)
        else:
            log.warning("按需创建个人专属桶失败 bucket=%s detail=%s", name, e.detail)
    except Exception as e:
        log.warning("按需创建个人专属桶失败 bucket=%s error=%s", name, e)


async def resolve_upload_bucket(
    session: AsyncSession,
    user: User,
    requested: str | None,
    *,
    allow_default: bool = False,
) -> str:
    """按用户角色解析并校验上传目标桶，返回规范物理桶名。

    - 普通用户：未指定桶时默认使用本人专属桶；指定了非本人专属桶则抛 403。
    - 管理员：可使用任意已启用桶；allow_default=True 且未指定时回退平台默认桶。
    """
    from app.services import upload_service

    req = (requested or "").strip()
    if user.role == "admin":
        if not req:
            if not allow_default:
                raise HTTPException(status_code=400, detail="请指定存储桶")
            return await upload_service.resolve_default_bucket(owner_id=user.id)
        return await upload_service.resolve_bucket(req, owner_id=user.id)

    row = await ensure_personal_bucket(session, user.id)
    if not row.enabled:
        raise HTTPException(status_code=403, detail=f"专属存储桶已停用：{row.name}")
    if req and normalize_bucket_alias(req) != row.name:
        log.warning(
            "普通用户使用其他存储桶被拒 username=%s requested=%s own=%s",
            user.username, req, row.name,
        )
        raise HTTPException(
            status_code=403,
            detail=f"没有使用存储桶 {req} 的权限，普通用户只能使用自己的专属桶 {row.name}",
        )
    return await upload_service.resolve_bucket(row.name, owner_id=user.id)


async def check_bucket_permission(user: User, requested: str | None, own_name: str) -> None:
    """非上传场景的桶权限校验（如秒传预检）。"""
    req = (requested or "").strip()
    if user.role == "admin":
        return
    if req and normalize_bucket_alias(req) != own_name:
        raise HTTPException(
            status_code=403,
            detail=f"没有使用存储桶 {req} 的权限，普通用户只能使用自己的专属桶 {own_name}",
        )


__all__ = [
    "ensure_personal_bucket",
    "resolve_upload_bucket",
    "check_bucket_permission",
    "personal_bucket_name",
    "normalize_bucket_alias",
    "is_personal_bucket_name",
]
