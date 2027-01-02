"""收藏夹服务：按用户记录常用图片。"""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Favorite, RustfsMetaData
from app.utils.log import get_logger
from app.utils.snowflake import gen_id

log = get_logger("favorite")


async def is_favorite(session: AsyncSession, user_id: int, file_id: int) -> bool:
    res = await session.execute(
        select(Favorite.id).where(
            Favorite.user_id == user_id, Favorite.file_id == file_id
        )
    )
    return res.first() is not None


async def add(session: AsyncSession, user_id: int, file_id: int) -> bool:
    """收藏图片（幂等）；图片不存在或已删除返回 False。"""
    rec = await session.get(RustfsMetaData, file_id)
    if not rec or rec.status != 1:
        return False
    if await is_favorite(session, user_id, file_id):
        return True
    session.add(Favorite(id=gen_id(), user_id=user_id, file_id=file_id))
    await session.commit()
    log.info("收藏图片 user_id=%s file_id=%s", user_id, file_id)
    return True


async def remove(session: AsyncSession, user_id: int, file_id: int) -> bool:
    res = await session.execute(
        select(Favorite).where(
            Favorite.user_id == user_id, Favorite.file_id == file_id
        )
    )
    row = res.scalars().first()
    if not row:
        return False
    await session.delete(row)
    await session.commit()
    log.info("取消收藏 user_id=%s file_id=%s", user_id, file_id)
    return True


async def list_ids(session: AsyncSession, user_id: int) -> list[int]:
    res = await session.execute(
        select(Favorite.file_id).where(Favorite.user_id == user_id)
    )
    return [int(x) for x in res.scalars().all()]


async def list_files(
    session: AsyncSession, user_id: int, page: int = 1, page_size: int = 24
) -> tuple[list[RustfsMetaData], int]:
    base = (
        select(RustfsMetaData)
        .join(Favorite, Favorite.file_id == RustfsMetaData.id)
        .where(Favorite.user_id == user_id, RustfsMetaData.status == 1)
    )
    total = int(
        (
            await session.execute(
                select(func.count()).select_from(base.subquery())
            )
        ).scalar_one()
        or 0
    )
    rows = (
        await session.execute(
            base.order_by(Favorite.created_at.desc(), Favorite.id.desc())
            .limit(page_size)
            .offset((page - 1) * page_size)
        )
    ).scalars().all()
    return list(rows), total


async def count(session: AsyncSession, user_id: int) -> int:
    res = await session.execute(
        select(func.count())
        .select_from(Favorite)
        .join(RustfsMetaData, RustfsMetaData.id == Favorite.file_id)
        .where(Favorite.user_id == user_id, RustfsMetaData.status == 1)
    )
    return int(res.scalar_one() or 0)
