"""邮箱验证码服务：生成、发送间隔限制、一次性校验与尝试次数限制。"""
import hashlib
import secrets
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import EmailVerificationCode
from app.utils.snowflake import gen_id
from app.utils.time import now_shanghai

CODE_TTL_MINUTES = 10
RESEND_INTERVAL_SECONDS = 60
MAX_ATTEMPTS = 5


class CodeTooFrequent(Exception):
    """同一邮箱发送验证码过于频繁。"""


def normalize_email(email: str | None) -> str:
    return (email or "").strip().lower()


def _hash_code(email: str, code: str) -> str:
    return hashlib.sha256(f"{email}:{code}".encode("utf-8")).hexdigest()


def generate_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


async def issue_code(
    session: AsyncSession, email: str, purpose: str = "register"
) -> tuple[str, EmailVerificationCode]:
    """生成并保存验证码，返回 (明文验证码, 记录)。发送间隔内重复请求抛 CodeTooFrequent。"""
    email = normalize_email(email)
    now = now_shanghai()
    recent = (
        await session.execute(
            select(EmailVerificationCode)
            .where(
                EmailVerificationCode.email == email,
                EmailVerificationCode.purpose == purpose,
                EmailVerificationCode.used == 0,
            )
            .order_by(EmailVerificationCode.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if recent is not None and recent.created_at is not None:
        if (now - recent.created_at).total_seconds() < RESEND_INTERVAL_SECONDS:
            raise CodeTooFrequent("验证码发送过于频繁，请稍后再试")

    code = generate_code()
    row = EmailVerificationCode(
        id=gen_id(),
        email=email,
        code_hash=_hash_code(email, code),
        purpose=purpose,
        expires_at=now + timedelta(minutes=CODE_TTL_MINUTES),
        used=0,
        attempts=0,
        created_at=now,
    )
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return code, row


async def verify_code(
    session: AsyncSession, email: str, code: str, purpose: str = "register"
) -> bool:
    """校验验证码；成功即标记已使用，失败累计尝试次数，超过上限作废。"""
    email = normalize_email(email)
    code = (code or "").strip()
    if not code:
        return False
    now = now_shanghai()
    row = (
        await session.execute(
            select(EmailVerificationCode)
            .where(
                EmailVerificationCode.email == email,
                EmailVerificationCode.purpose == purpose,
                EmailVerificationCode.used == 0,
            )
            .order_by(EmailVerificationCode.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if row is None or row.expires_at is None or row.expires_at < now:
        return False
    if int(row.attempts or 0) >= MAX_ATTEMPTS:
        return False
    if row.code_hash != _hash_code(email, code):
        row.attempts = int(row.attempts or 0) + 1
        if row.attempts >= MAX_ATTEMPTS:
            row.used = 1
        await session.commit()
        return False
    row.used = 1
    await session.commit()
    return True
