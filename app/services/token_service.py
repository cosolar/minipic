"""开发者 API Token 服务。

Token 明文形如 `mtr_<43位随机串>`，只在创建时返回一次；
数据库仅保存 SHA-256 摘要与展示用前缀，即使库被拖走也无法还原明文。
"""
import hashlib
import secrets
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ApiToken, User
from app.utils.log import get_logger
from app.utils.snowflake import gen_id
from app.utils.time import now_shanghai

log = get_logger("token")

TOKEN_PREFIX = "mtr_"
PREFIX_DISPLAY_LEN = 12  # mtr_ + 8 位随机字符，用于列表识别
VALID_SCOPES = ("upload", "read", "delete")
SCOPE_DESCRIPTIONS = {
    "upload": "上传文件",
    "read": "读取文件列表与详情",
    "delete": "删除文件",
}


def _hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def generate_token() -> tuple[str, str, str]:
    """生成 (明文, 展示前缀, 摘要)。"""
    raw = TOKEN_PREFIX + secrets.token_urlsafe(32)
    return raw, raw[:PREFIX_DISPLAY_LEN], _hash_token(raw)


def normalize_scopes(scopes: list[str] | None) -> list[str]:
    """过滤非法 scope 并去重；为空时默认 upload（最小权限）。"""
    seen: list[str] = []
    for s in scopes or []:
        s = (s or "").strip().lower()
        if s in VALID_SCOPES and s not in seen:
            seen.append(s)
    return seen or ["upload"]


def scopes_of(row: ApiToken) -> list[str]:
    return [s for s in (row.scopes or "").split(",") if s in VALID_SCOPES]


def has_scope(row: ApiToken, scope: str) -> bool:
    return scope in scopes_of(row)


def _calc_expires(expires_in_days: int | None):
    if not expires_in_days:
        return None
    return now_shanghai() + timedelta(days=int(expires_in_days))


async def create_token(
    session: AsyncSession,
    *,
    user: User,
    name: str,
    scopes: list[str] | None = None,
    expires_in_days: int | None = None,
) -> tuple[ApiToken, str]:
    raw, prefix, digest = generate_token()
    row = ApiToken(
        id=gen_id(),
        user_id=user.id,
        name=name.strip(),
        prefix=prefix,
        token_hash=digest,
        scopes=",".join(normalize_scopes(scopes)),
        expires_at=_calc_expires(expires_in_days),
        created_by=user.username,
    )
    session.add(row)
    await session.commit()
    await session.refresh(row)
    log.info("创建 API Token user=%s token_id=%s prefix=%s scopes=%s", user.username, row.id, row.prefix, row.scopes)
    return row, raw


async def list_tokens(session: AsyncSession, user_id: int | None = None) -> list[ApiToken]:
    stmt = select(ApiToken).order_by(ApiToken.created_at.desc())
    if user_id is not None:
        stmt = stmt.where(ApiToken.user_id == user_id)
    res = await session.execute(stmt)
    return list(res.scalars().all())


async def get_token(session: AsyncSession, token_id: int) -> ApiToken | None:
    return await session.get(ApiToken, token_id)


async def update_token(
    session: AsyncSession,
    row: ApiToken,
    *,
    name: str | None = None,
    scopes: list[str] | None = None,
    expires_in_days: int | None = None,
    expires_at=None,
    reset_expires: bool = False,
) -> ApiToken:
    if name is not None:
        row.name = name.strip()
    if scopes is not None:
        row.scopes = ",".join(normalize_scopes(scopes))
    if reset_expires:
        row.expires_at = None
    elif expires_at is not None:
        row.expires_at = expires_at
    elif expires_in_days is not None:
        row.expires_at = _calc_expires(expires_in_days)
    row.updated_at = now_shanghai()
    await session.commit()
    await session.refresh(row)
    return row


async def revoke_token(session: AsyncSession, row: ApiToken) -> ApiToken:
    if row.revoked_at is None:
        row.revoked_at = now_shanghai()
        await session.commit()
        await session.refresh(row)
    return row


async def delete_token(session: AsyncSession, row: ApiToken) -> None:
    await session.delete(row)
    await session.commit()


async def verify_token(session: AsyncSession, raw: str) -> tuple[ApiToken, User] | None:
    """按明文校验 Token：存在、未吊销、未过期、所属用户可用。"""
    raw = (raw or "").strip()
    if not raw.startswith(TOKEN_PREFIX):
        return None
    digest = _hash_token(raw)
    res = await session.execute(select(ApiToken).where(ApiToken.token_hash == digest))
    row = res.scalars().first()
    if not row or row.revoked_at is not None:
        return None
    if row.expires_at is not None and row.expires_at <= now_shanghai():
        return None
    user = await session.get(User, row.user_id)
    if not user or user.status != 1:
        return None
    return row, user


async def touch_token(session: AsyncSession, row: ApiToken, ip: str | None) -> None:
    """更新最近使用时间；60 秒内重复调用不写库，避免高并发上传放大写入。"""
    now = now_shanghai()
    if row.last_used_at and (now - row.last_used_at).total_seconds() < 60:
        return
    row.last_used_at = now
    row.last_used_ip = ip
    try:
        await session.commit()
    except Exception:  # 统计类更新失败不影响主流程
        await session.rollback()


async def count_active(session: AsyncSession, user_id: int | None = None) -> int:
    stmt = select(func.count()).select_from(ApiToken).where(ApiToken.revoked_at.is_(None))
    if user_id is not None:
        stmt = stmt.where(ApiToken.user_id == user_id)
    res = await session.execute(stmt)
    return int(res.scalar_one() or 0)
