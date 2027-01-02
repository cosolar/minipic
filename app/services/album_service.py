"""相册服务：相册 CRUD 与相册内图片管理。"""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Album, AlbumItem, RustfsMetaData
from app.utils.log import get_logger
from app.utils.snowflake import gen_id
from app.utils.time import now_shanghai

log = get_logger("album")


async def list_albums(
    session: AsyncSession, owner_id: int | None = None
) -> list[tuple[Album, int, RustfsMetaData | None]]:
    """返回 [(相册, 图片数, 封面文件或 None)]，按最近更新排序。

    图片数只统计正常状态（status=1）的文件：移入回收站/缺失的文件不计入，
    与相册详情实际返回的列表保持一致。owner_id 非空时仅返回该用户的相册。
    """
    stmt = select(Album).order_by(Album.updated_at.desc(), Album.id.desc())
    if owner_id is not None:
        stmt = stmt.where(Album.owner_id == owner_id)
    albums = (await session.execute(stmt)).scalars().all()
    result: list[tuple[Album, int, RustfsMetaData | None]] = []
    for album in albums:
        count = int(
            (
                await session.execute(
                    select(func.count())
                    .select_from(AlbumItem)
                    .join(RustfsMetaData, RustfsMetaData.id == AlbumItem.file_id)
                    .where(
                        AlbumItem.album_id == album.id,
                        RustfsMetaData.status == 1,
                        ~RustfsMetaData.object_key.like("derived/%"),
                    )
                )
            ).scalar_one()
            or 0
        )
        cover_id = album.cover_file_id
        cover = await session.get(RustfsMetaData, cover_id) if cover_id else None
        if cover is not None and cover.status != 1:
            cover = None
        if cover is None:
            cover = (
                await session.execute(
                    select(RustfsMetaData)
                    .join(AlbumItem, AlbumItem.file_id == RustfsMetaData.id)
                    .where(AlbumItem.album_id == album.id, RustfsMetaData.status == 1)
                    .order_by(AlbumItem.created_at.desc(), AlbumItem.id.desc())
                    .limit(1)
                )
            ).scalars().first()
        result.append((album, count, cover))
    return result


async def get_album(session: AsyncSession, album_id: int) -> Album | None:
    return await session.get(Album, album_id)


async def get_album_detail(session: AsyncSession, album_id: int) -> tuple[Album, list[RustfsMetaData]] | None:
    album = await session.get(Album, album_id)
    if not album:
        return None
    rows = (
        await session.execute(
            select(RustfsMetaData)
            .join(AlbumItem, AlbumItem.file_id == RustfsMetaData.id)
            .where(
                AlbumItem.album_id == album_id,
                RustfsMetaData.status == 1,
                ~RustfsMetaData.object_key.like("derived/%"),
            )
            .order_by(AlbumItem.created_at.desc(), AlbumItem.id.desc())
        )
    ).scalars().all()
    return album, list(rows)


async def create_album(
    session: AsyncSession,
    *,
    name: str,
    description: str | None = None,
    cover_file_id: int | None = None,
    created_by: str | None = None,
    owner_id: int | None = None,
) -> Album:
    album = Album(
        id=gen_id(),
        name=name.strip(),
        description=(description or "").strip() or None,
        cover_file_id=cover_file_id,
        created_by=created_by,
        owner_id=owner_id,
    )
    session.add(album)
    await session.commit()
    await session.refresh(album)
    log.info("创建相册 album_id=%s name=%s operator=%s", album.id, album.name, created_by)
    return album


async def update_album(
    session: AsyncSession,
    album: Album,
    *,
    name: str | None = None,
    description: str | None = None,
    cover_file_id: int | None = None,
    clear_cover: bool = False,
) -> Album:
    if name is not None:
        album.name = name.strip()
    if description is not None:
        album.description = description.strip() or None
    if clear_cover:
        album.cover_file_id = None
    elif cover_file_id is not None:
        album.cover_file_id = cover_file_id
    album.updated_at = now_shanghai()
    await session.commit()
    await session.refresh(album)
    return album


async def delete_album(session: AsyncSession, album: Album) -> None:
    items = (
        await session.execute(select(AlbumItem).where(AlbumItem.album_id == album.id))
    ).scalars().all()
    for item in items:
        await session.delete(item)
    await session.delete(album)
    await session.commit()
    log.info("删除相册 album_id=%s name=%s", album.id, album.name)


async def add_items(
    session: AsyncSession, album: Album, file_ids: list[int], owner_id: int | None = None
) -> list[int]:
    """把图片加入相册，忽略不存在、无权限与已存在的项；返回实际新增的 file_id。

    owner_id 非空时只接受该归属用户的文件（相册不跨用户混放）。
    """
    if not file_ids:
        return []
    existing_ids = set(
        (
            await session.execute(
                select(AlbumItem.file_id).where(AlbumItem.album_id == album.id)
            )
        ).scalars().all()
    )
    valid_stmt = select(RustfsMetaData.id).where(
        RustfsMetaData.id.in_(file_ids),
        RustfsMetaData.status == 1,
        ~RustfsMetaData.object_key.like("derived/%"),
    )
    if owner_id is not None:
        valid_stmt = valid_stmt.where(RustfsMetaData.owner_id == owner_id)
    valid_rows = (await session.execute(valid_stmt)).scalars().all()
    valid = [fid for fid in valid_rows if fid not in existing_ids]
    # 去重但保持入参顺序
    seen: set[int] = set()
    added: list[int] = []
    for fid in file_ids:
        if fid in valid and fid not in seen:
            seen.add(fid)
            added.append(fid)
    now = now_shanghai()
    for fid in added:
        session.add(AlbumItem(id=gen_id(), album_id=album.id, file_id=fid, created_at=now))
    if added and not album.cover_file_id:
        album.cover_file_id = added[0]
    album.updated_at = now
    await session.commit()
    log.info("相册添加图片 album_id=%s added=%d", album.id, len(added))
    return added


async def remove_item(session: AsyncSession, album: Album, file_id: int) -> bool:
    row = (
        await session.execute(
            select(AlbumItem).where(
                AlbumItem.album_id == album.id, AlbumItem.file_id == file_id
            )
        )
    ).scalars().first()
    if not row:
        return False
    await session.delete(row)
    if album.cover_file_id == file_id:
        album.cover_file_id = (
            await session.execute(
                select(AlbumItem.file_id)
                .where(AlbumItem.album_id == album.id, AlbumItem.file_id != file_id)
                .order_by(AlbumItem.created_at.desc())
                .limit(1)
            )
        ).scalars().first()
    album.updated_at = now_shanghai()
    await session.commit()
    return True


async def count_albums(session: AsyncSession, owner_id: int | None = None) -> int:
    stmt = select(func.count()).select_from(Album)
    if owner_id is not None:
        stmt = stmt.where(Album.owner_id == owner_id)
    res = await session.execute(stmt)
    return int(res.scalar_one() or 0)
