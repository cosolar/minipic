from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.security import hash_password, verify_password
from app.db.models import User
from app.utils.snowflake import gen_id


async def get_by_username(session: AsyncSession, username: str) -> User | None:
    res = await session.execute(select(User).where(User.username == username))
    return res.scalar_one_or_none()


async def get_by_email(session: AsyncSession, email: str) -> User | None:
    res = await session.execute(select(User).where(User.email == email))
    return res.scalar_one_or_none()


async def create_user(
    session: AsyncSession,
    username: str,
    password: str,
    nickname: str | None = None,
    role: str = "user",
    quota_gb: int | None = None,
    email: str | None = None,
) -> User:
    user = User(
        id=gen_id(),
        username=username,
        password_hash=hash_password(password),
        nickname=nickname,
        email=email,
        role=role,
        quota_gb=quota_gb,
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    if user.role != "admin":
        # 普通用户分配专属存储桶配置 u{雪花ID}；真实物理桶延迟到首次使用时创建，
        # 避免批量注册直接在存储端刷出大量空桶（create_remote=False）。
        from app.services import user_bucket_service

        await user_bucket_service.ensure_personal_bucket(
            session, user.id, create_remote=False
        )
    return user


async def platform_owner_id(session: AsyncSession) -> int | None:
    """平台级对象（共享桶的同步导入等）的默认归属用户：最早创建的管理员。

    普通用户通过 Web / 开放 API / 个人 S3 网关密钥上传的对象始终归其本人；
    个人专属桶 u{uid} 的同步会按桶名还原归属，不依赖这里的平台管理员。
    """
    res = await session.execute(
        select(User.id).where(User.role == "admin").order_by(User.created_at.asc(), User.id.asc()).limit(1)
    )
    return res.scalar_one_or_none()


def authenticate(user: User | None, password: str) -> bool:
    if not user or user.status != 1:
        return False
    return verify_password(password, user.password_hash)


_AVATAR_MAX_CHARS = 600_000
_BIO_MAX_LEN = 200


async def update_profile(
    session: AsyncSession,
    user: User,
    username: str | None = None,
    nickname: str | None = None,
    avatar: str | None = None,
    bio: str | None = None,
) -> User:
    """更新用户名、昵称、头像与个人简介；字段为 None 表示不修改。"""
    if username is not None:
        username = username.strip()
        if not username:
            raise ValueError("用户名不能为空")
        if len(username) > 32:
            raise ValueError("用户名最多 32 个字符")
        if username != user.username:
            existing = await get_by_username(session, username)
            if existing:
                raise ValueError("用户名已存在")
            user.username = username
    if nickname is not None:
        nickname = nickname.strip()
        if len(nickname) > 64:
            raise ValueError("昵称最多 64 个字符")
        user.nickname = nickname or None
    if avatar is not None:
        avatar = avatar.strip()
        if not avatar:
            user.avatar = None
        else:
            if not avatar.startswith("data:image/"):
                raise ValueError("头像格式不正确")
            if len(avatar) > _AVATAR_MAX_CHARS:
                raise ValueError("头像图片过大，请换一张更小的图片")
            user.avatar = avatar
    if bio is not None:
        bio = bio.strip()
        if len(bio) > _BIO_MAX_LEN:
            raise ValueError(f"个人简介最多 {_BIO_MAX_LEN} 个字符")
        user.bio = bio or None
    await session.commit()
    await session.refresh(user)
    return user


async def change_password(
    session: AsyncSession,
    user: User,
    old_password: str,
    new_password: str,
) -> None:
    """修改密码：校验旧密码后写入新哈希。"""
    if not authenticate(user, old_password):
        raise ValueError("原密码不正确")
    user.password_hash = hash_password(new_password)
    await session.commit()


async def list_users(session: AsyncSession) -> list[User]:
    res = await session.execute(select(User).order_by(User.created_at.asc(), User.id.asc()))
    return list(res.scalars().all())


async def update_user(
    session: AsyncSession,
    user: User,
    *,
    nickname: str | None = None,
    role: str | None = None,
    status: int | None = None,
    quota_gb: int | None = None,
    set_quota: bool = False,
) -> User:
    if nickname is not None:
        user.nickname = nickname
    if role is not None:
        if role not in ("user", "admin"):
            raise ValueError("invalid role")
        user.role = role
    if status is not None:
        if status not in (0, 1):
            raise ValueError("invalid status")
        user.status = status
    if set_quota:
        user.quota_gb = quota_gb
    await session.commit()
    await session.refresh(user)
    return user


async def reset_password(session: AsyncSession, user: User, new_password: str) -> None:
    user.password_hash = hash_password(new_password)
    await session.commit()
