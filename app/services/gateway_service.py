"""S3 协议网关（/s3）访问密钥管理（每用户可多对，全局唯一）。

密钥对落库于 gateway_credentials（每行归属一个用户，可多行），并在进程内按
Access Key 缓存供 SigV4 校验热路径同步读取；网关按 Access Key 反查归属用户，
上传对象写入管理员配置的平台统一对象存储、元数据归属该用户。.env 的
GATEWAY_* 仅作首次启动时的种子密钥（归属平台管理员）。
"""
import secrets
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.base import AsyncSessionLocal
from app.db.models import GatewayCredential
from app.utils.log import get_logger
from app.utils.time import now_shanghai

log = get_logger("gateway")


@dataclass
class GatewayCred:
    access_key_id: str
    secret_access_key: str
    owner_id: int | None = None
    id: int | None = None
    name: str | None = None
    updated_by: str | None = None
    updated_at: datetime | None = None


# 进程内缓存：SigV4 校验是同步函数，无法 await 查库。
# _loaded=False 表示尚未从数据库加载（单测/工具脚本场景回退 .env）。
_by_ak: dict[str, GatewayCred] = {}
_loaded: bool = False


def _to_dataclass(row: GatewayCredential) -> GatewayCred:
    return GatewayCred(
        id=row.id,
        owner_id=row.owner_id,
        name=row.name,
        access_key_id=row.access_key_id,
        secret_access_key=row.secret_access_key,
        updated_by=row.updated_by,
        updated_at=row.updated_at,
    )


def get_cached(owner_id: int | None = None) -> GatewayCred | None:
    """取缓存的网关凭据（兼容旧调用）；owner_id 非空时返回该用户最早的一条。"""
    if owner_id is not None:
        for cred in _by_ak.values():
            if cred.owner_id == owner_id:
                return cred
        return None
    return next(iter(_by_ak.values()), None)


def get_cred_for_key(access_key_id: str) -> GatewayCred | None:
    """按 Access Key 取凭据（含归属用户）；不匹配或未初始化返回 None。"""
    if not access_key_id:
        return None
    if _loaded:
        return _by_ak.get(access_key_id)
    # 数据库尚未加载（如单元测试直接调用验签）：回退到环境变量配置
    if settings.GATEWAY_ACCESS_KEY_ID and access_key_id == settings.GATEWAY_ACCESS_KEY_ID:
        return GatewayCred(
            access_key_id=settings.GATEWAY_ACCESS_KEY_ID,
            secret_access_key=settings.GATEWAY_SECRET_ACCESS_KEY,
        )
    return None


def get_secret_for_key(access_key_id: str) -> str | None:
    """按 Access Key 取 Secret；不匹配或未初始化返回 None。"""
    cred = get_cred_for_key(access_key_id)
    return cred.secret_access_key if cred else None


def _generate_pair() -> tuple[str, str]:
    # Access Key 形如 MRF3F9A2C1B4D5E6F7，Secret 为 40 位 URL 安全随机串
    ak = "MRF" + secrets.token_hex(8).upper()
    sk = secrets.token_urlsafe(30)
    return ak, sk


async def _unique_pair(session: AsyncSession) -> tuple[str, str]:
    """生成全局唯一的密钥对：Access Key 与 Secret Key 都不允许与任何已有/种子密钥重复。"""
    for _ in range(20):
        ak, sk = _generate_pair()
        if ak == settings.GATEWAY_ACCESS_KEY_ID or sk == settings.GATEWAY_SECRET_ACCESS_KEY:
            continue
        res = await session.execute(
            select(GatewayCredential.id).where(
                or_(
                    GatewayCredential.access_key_id == ak,
                    GatewayCredential.secret_access_key == sk,
                )
            )
        )
        if res.first() is None:
            return ak, sk
    raise RuntimeError("生成唯一 S3 网关密钥失败，请重试")


async def _refresh_cache(session: AsyncSession) -> list[GatewayCred]:
    res = await session.execute(select(GatewayCredential).order_by(GatewayCredential.id.asc()))
    rows = list(res.scalars().all())
    globals()["_by_ak"] = {r.access_key_id: _to_dataclass(r) for r in rows}
    globals()["_loaded"] = True
    return [_to_dataclass(r) for r in rows]


async def load_credentials(session=None) -> GatewayCred | None:
    """启动时加载全部网关密钥；库中无任何密钥时用 .env 初始化一对（归属平台管理员）。"""
    if session is not None:
        return await _load_with(session)
    async with AsyncSessionLocal() as s:
        return await _load_with(s)


async def _load_with(session: AsyncSession) -> GatewayCred | None:
    from app.services import user_service

    admin_id = await user_service.platform_owner_id(session)
    res = await session.execute(
        select(GatewayCredential).order_by(GatewayCredential.id.asc())
    )
    rows = list(res.scalars().all())
    if not rows:
        if not (settings.GATEWAY_ACCESS_KEY_ID and settings.GATEWAY_SECRET_ACCESS_KEY):
            log.warning("尚未配置 S3 网关密钥：库中无记录且缺少 GATEWAY_ACCESS_KEY_ID / SECRET")
            await _refresh_cache(session)
            return None
        row = GatewayCredential(
            owner_id=admin_id,
            name="默认密钥",
            access_key_id=settings.GATEWAY_ACCESS_KEY_ID,
            secret_access_key=settings.GATEWAY_SECRET_ACCESS_KEY,
            updated_by="env",
        )
        session.add(row)
        try:
            await session.commit()
            await session.refresh(row)
            log.info(
                "S3 网关密钥已从环境变量初始化 ak=%s owner_id=%s",
                settings.GATEWAY_ACCESS_KEY_ID, admin_id,
            )
        except IntegrityError:
            await session.rollback()
    creds = await _refresh_cache(session)
    return creds[0] if creds else None


async def list_creds(session: AsyncSession, owner_id: int) -> list[GatewayCred]:
    """列出某个用户自己的全部 S3 网关密钥。"""
    res = await session.execute(
        select(GatewayCredential)
        .where(GatewayCredential.owner_id == owner_id)
        .order_by(GatewayCredential.id.asc())
    )
    return [_to_dataclass(r) for r in res.scalars().all()]


async def create_credential(
    session: AsyncSession,
    owner_id: int,
    operator: str | None = None,
    name: str | None = None,
) -> GatewayCred:
    """为指定用户新建一对密钥；Access Key / Secret Key 全局唯一。"""
    for attempt in range(5):
        ak, sk = await _unique_pair(session)
        row = GatewayCredential(
            owner_id=owner_id,
            name=(name or "").strip() or None,
            access_key_id=ak,
            secret_access_key=sk,
            updated_by=operator,
        )
        session.add(row)
        try:
            await session.commit()
        except IntegrityError:
            await session.rollback()
            if attempt == 4:
                raise
            continue
        await session.refresh(row)
        await _refresh_cache(session)
        log.info("已生成 S3 网关密钥 ak=%s owner_id=%s operator=%s", ak, owner_id, operator)
        return _to_dataclass(row)
    raise RuntimeError("生成唯一 S3 网关密钥失败，请重试")


async def ensure_credentials(
    session: AsyncSession,
    owner_id: int | None = None,
    operator: str | None = None,
) -> GatewayCred:
    """确保该用户至少有一对网关密钥；没有时自动生成一对。"""
    from app.services import user_service

    if owner_id is None:
        owner_id = await user_service.platform_owner_id(session)
    if owner_id is None:
        raise RuntimeError("平台尚未初始化管理员账号，无法生成 S3 网关密钥")
    creds = await list_creds(session, owner_id)
    if creds:
        return creds[0]
    return await create_credential(session, owner_id, operator, name="默认密钥")


async def rotate_credential(
    session: AsyncSession,
    owner_id: int,
    cred_id: int,
    operator: str | None = None,
) -> GatewayCred:
    """轮换指定密钥（仅能操作自己的密钥）：生成新密钥对，旧密钥随即失效。"""
    row = await session.get(GatewayCredential, cred_id)
    if row is None or row.owner_id != owner_id:
        raise LookupError("key not found")
    for attempt in range(5):
        ak, sk = await _unique_pair(session)
        row.access_key_id = ak
        row.secret_access_key = sk
        row.updated_by = operator
        row.updated_at = now_shanghai()
        try:
            await session.commit()
        except IntegrityError:
            await session.rollback()
            row = await session.get(GatewayCredential, cred_id)
            if row is None or row.owner_id != owner_id:
                raise LookupError("key not found")
            if attempt == 4:
                raise
            continue
        await session.refresh(row)
        await _refresh_cache(session)
        log.info("S3 网关密钥已轮换 id=%s ak=%s owner_id=%s operator=%s", cred_id, ak, owner_id, operator)
        return _to_dataclass(row)
    raise RuntimeError("轮换 S3 网关密钥失败，请重试")


async def rotate_credentials(
    session: AsyncSession, owner_id: int | None = None, operator: str | None = None
) -> GatewayCred:
    """兼容旧调用：轮换该用户最早的一对密钥（没有则先创建）。"""
    cred = await ensure_credentials(session, owner_id, operator)
    return await rotate_credential(session, cred.owner_id, cred.id, operator)


async def delete_credential(session: AsyncSession, owner_id: int, cred_id: int) -> None:
    """删除指定密钥（仅能删除自己的密钥），删除后使用该密钥的请求立即 403。"""
    row = await session.get(GatewayCredential, cred_id)
    if row is None or row.owner_id != owner_id:
        raise LookupError("key not found")
    await session.delete(row)
    await session.commit()
    await _refresh_cache(session)
    log.info("已删除 S3 网关密钥 id=%s owner_id=%s", cred_id, owner_id)
