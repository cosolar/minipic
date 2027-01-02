"""短链服务：token 全局唯一生成、查询、列表与删除，支持有效期 / 访问密码 / 访问统计。"""
import re
import secrets
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.security import hash_password, verify_password
from app.db.models import RustfsMetaData, ShortLink
from app.utils.snowflake import gen_id
from app.utils.time import now_shanghai

# 去除易混淆字符（0/O、1/l/I）的 57 字符字母表，短链更清爽可读
_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{4,32}$")
# 12 位 57 字符随机空间约 1.18e21：10 万条短链的生日碰撞概率约 4.25e-12，
# 同时抗暴力枚举扫描；数据库唯一约束 + 冲突重试兜底保证绝不重复。
DEFAULT_TOKEN_LEN = 12


def _random_token(length: int = DEFAULT_TOKEN_LEN) -> str:
    return "".join(secrets.choice(_ALPHABET) for _ in range(length))


async def get_by_token(session: AsyncSession, token: str) -> ShortLink | None:
    tok = (token or "").strip()
    if not tok or len(tok) > 32:
        return None
    res = await session.execute(select(ShortLink).where(ShortLink.token == tok).limit(1))
    return res.scalar_one_or_none()


async def latest_for_file(session: AsyncSession, file_id: int) -> ShortLink | None:
    res = await session.execute(
        select(ShortLink)
        .where(ShortLink.file_id == file_id)
        .order_by(ShortLink.created_at.desc(), ShortLink.id.desc())
        .limit(1)
    )
    return res.scalars().first()


def is_expired(link: ShortLink) -> bool:
    return bool(link.expires_at and link.expires_at < now_shanghai())


def check_password(link: ShortLink, password: str | None) -> bool:
    if not link.password_hash:
        return True
    return verify_password(password or "", link.password_hash)


def _apply_options(
    link: ShortLink,
    *,
    expires_in_days: int | None = None,
    password: str | None = None,
    clear_expiry: bool = False,
    clear_password: bool = False,
) -> None:
    if clear_expiry:
        link.expires_at = None
    elif expires_in_days is not None:
        days = int(expires_in_days)
        link.expires_at = (now_shanghai() + timedelta(days=days)) if days > 0 else None
    if clear_password:
        link.password_hash = None
    elif password:
        pwd = password.strip()
        if len(pwd) < 4:
            raise ValueError("访问密码至少 4 位")
        link.password_hash = hash_password(pwd)


async def update_link(
    session: AsyncSession,
    link: ShortLink,
    *,
    expires_in_days: int | None = None,
    clear_expiry: bool = False,
    password: str | None = None,
    clear_password: bool = False,
) -> ShortLink:
    """更新短链有效期 / 访问密码（密码只存 bcrypt 摘要）。"""
    _apply_options(
        link,
        expires_in_days=expires_in_days,
        password=password,
        clear_expiry=clear_expiry,
        clear_password=clear_password,
    )
    await session.commit()
    await session.refresh(link)
    return link


async def record_hit(session: AsyncSession, link: ShortLink) -> None:
    """记录一次成功访问（访问次数 + 最近访问时间）。"""
    link.hits = int(link.hits or 0) + 1
    link.last_accessed_at = now_shanghai()
    try:
        await session.commit()
    except Exception:
        await session.rollback()


async def create_for_file(
    session: AsyncSession,
    rec: RustfsMetaData,
    created_by: str,
    *,
    custom_token: str | None = None,
    renew: bool = False,
    expires_in_days: int | None = None,
    password: str | None = None,
) -> ShortLink:
    """为文件创建短链（token 全局唯一）。

    - 默认幂等：该文件已有短链且未指定自定义 token / 未要求 renew 时直接返回已有短链；
      若同时传入有效期或密码参数，会更新已有短链的设置；
    - 自定义 token：全局唯一，若已被其他文件占用抛 ValueError；同一文件重复指定同 token 幂等返回。
    """
    custom = (custom_token or "").strip()
    if custom:
        if not TOKEN_RE.match(custom):
            raise ValueError("自定义短链 token 需为 4-32 位字母、数字、- 或 _")
        existing = await get_by_token(session, custom)
        if existing is not None:
            if existing.file_id == rec.id:
                if password is not None or expires_in_days is not None:
                    return await update_link(
                        session, existing,
                        expires_in_days=expires_in_days, password=password,
                    )
                return existing
            raise ValueError(f"短链 token 已被占用：{custom}")
        link = ShortLink(
            id=gen_id(),
            token=custom,
            file_id=rec.id,
            owner_id=rec.owner_id,
            created_by=created_by,
        )
        _apply_options(link, expires_in_days=expires_in_days, password=password)
        session.add(link)
        try:
            await session.commit()
            await session.refresh(link)
            return link
        except IntegrityError:
            await session.rollback()
            again = await get_by_token(session, custom)
            if again is not None and again.file_id == rec.id:
                return again
            raise ValueError(f"短链 token 已被占用：{custom}")

    if not renew:
        existing = await latest_for_file(session, rec.id)
        if existing is not None:
            if password is not None or expires_in_days is not None:
                return await update_link(
                    session, existing,
                    expires_in_days=expires_in_days, password=password,
                )
            return existing

    for _ in range(12):
        token = _random_token()
        if await get_by_token(session, token) is not None:
            continue
        link = ShortLink(
            id=gen_id(),
            token=token,
            file_id=rec.id,
            owner_id=rec.owner_id,
            created_by=created_by,
        )
        _apply_options(link, expires_in_days=expires_in_days, password=password)
        session.add(link)
        try:
            await session.commit()
            await session.refresh(link)
            return link
        except IntegrityError:
            await session.rollback()
            continue
    raise RuntimeError("短链 token 生成冲突次数过多，请稍后重试")


async def list_links(
    session: AsyncSession, owner_id: int | None, file_id: int | None = None
) -> list[ShortLink]:
    stmt = select(ShortLink).order_by(ShortLink.created_at.desc(), ShortLink.id.desc())
    if owner_id is not None:
        stmt = stmt.where(ShortLink.owner_id == owner_id)
    if file_id is not None:
        stmt = stmt.where(ShortLink.file_id == file_id)
    res = await session.execute(stmt.limit(500))
    return list(res.scalars().all())


async def latest_by_files(session: AsyncSession, file_ids: list[int]) -> dict[int, ShortLink]:
    """批量取一批文件的最新短链（用于列表页附带 short_url，避免 N+1 查询）。"""
    if not file_ids:
        return {}
    res = await session.execute(
        select(ShortLink)
        .where(ShortLink.file_id.in_(file_ids))
        .order_by(ShortLink.created_at.asc(), ShortLink.id.asc())
    )
    out: dict[int, ShortLink] = {}
    for row in res.scalars().all():
        out[row.file_id] = row  # 升序遍历，后写入的为最新
    return out


async def delete_link(session: AsyncSession, link: ShortLink) -> None:
    await session.delete(link)
    await session.commit()
