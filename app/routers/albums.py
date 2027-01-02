"""相册管理与收藏夹接口（多租户：相册与收藏均按归属用户隔离）。"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import get_session
from app.db.models import AlbumItem, RustfsMetaData, User
from app.routers.auth import get_current_user
from app.schemas.album import (
    AlbumCreateIn,
    AlbumDetailOut,
    AlbumItemsIn,
    AlbumItemsOut,
    AlbumOut,
    AlbumUpdateIn,
    FavoriteIn,
)
from app.schemas.file import FileOut
from app.services import album_service, favorite_service, file_service
from app.utils.log import get_logger

log = get_logger("albums")

albums_router = APIRouter(prefix="/api/albums", tags=["albums"])
favorites_router = APIRouter(prefix="/api/favorites", tags=["favorites"])


def _album_out(album, count: int, cover: RustfsMetaData | None) -> AlbumOut:
    return AlbumOut(
        id=str(album.id),
        name=album.name,
        description=album.description,
        cover_file_id=str(album.cover_file_id) if album.cover_file_id else None,
        cover_url=cover.url if cover else None,
        item_count=count,
        owner_id=str(album.owner_id) if album.owner_id is not None else None,
        created_by=album.created_by,
        created_at=album.created_at,
        updated_at=album.updated_at,
    )


def _parse_id(raw: str, label: str = "id") -> int:
    try:
        return int(raw)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail=f"无效的 ID：{label}")


def _owner_scope(user: User) -> int:
    """相册与收藏属于个人资产：管理员也只列出自己的相册，普通用户仅自己的。"""
    return user.id


def _can_access(user: User, album) -> bool:
    return album.owner_id == user.id


async def _get_accessible_album(session: AsyncSession, album_id: str, user: User):
    album = await album_service.get_album(session, _parse_id(album_id))
    # 无权访问与不存在统一 404，避免枚举他人相册
    if not album or not _can_access(user, album):
        raise HTTPException(status_code=404, detail="相册不存在")
    return album


async def _active_count(session: AsyncSession, album_id: int) -> int:
    """相册内有效图片数（与详情列表口径一致：仅 status=1）。"""
    return int(
        (
            await session.execute(
                select(func.count())
                .select_from(AlbumItem)
                .join(RustfsMetaData, RustfsMetaData.id == AlbumItem.file_id)
                .where(AlbumItem.album_id == album_id, RustfsMetaData.status == 1)
            )
        ).scalar_one()
        or 0
    )


# ----------------------------- 相册 ----------------------------- #


@albums_router.get("", response_model=list[AlbumOut], summary="列出当前用户可见的相册")
async def list_albums(
    current: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    rows = await album_service.list_albums(session, owner_id=_owner_scope(current))
    return [_album_out(a, c, cover) for a, c, cover in rows]


@albums_router.post("", response_model=AlbumOut, summary="创建相册")
async def create_album(
    payload: AlbumCreateIn,
    current: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    if not payload.name.strip():
        raise HTTPException(status_code=400, detail="相册名称不能为空")
    album = await album_service.create_album(
        session,
        name=payload.name,
        description=payload.description,
        created_by=current.username,
        owner_id=current.id,
    )
    return _album_out(album, 0, None)


@albums_router.get("/{album_id}", response_model=AlbumDetailOut, summary="相册详情与图片列表")
async def get_album(
    album_id: str,
    current: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    album = await _get_accessible_album(session, album_id, current)
    detail = await album_service.get_album_detail(session, album.id)
    if not detail:
        raise HTTPException(status_code=404, detail="相册不存在")
    album, files = detail
    cover = next((f for f in files if f.id == album.cover_file_id), files[0] if files else None)
    base = _album_out(album, len(files), cover)
    outs = await file_service.attach_owner_names(session, [FileOut.model_validate(f) for f in files])
    return AlbumDetailOut(
        **base.model_dump(),
        items=outs,
    )


@albums_router.put("/{album_id}", response_model=AlbumOut, summary="修改相册名称/描述/封面")
async def update_album(
    album_id: str,
    payload: AlbumUpdateIn,
    current: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    album = await _get_accessible_album(session, album_id, current)
    cover_id = None
    if payload.cover_file_id:
        cover_id = _parse_id(payload.cover_file_id, "cover_file_id")
        rec = await file_service.get(session, cover_id)
        # 封面必须是有效文件；普通用户只能选自己的图片，管理员可选全平台图片
        if not rec or rec.status != 1 or (current.role != "admin" and rec.owner_id != current.id):
            raise HTTPException(status_code=404, detail="封面图片不存在")
    if payload.name is not None and not payload.name.strip():
        raise HTTPException(status_code=400, detail="相册名称不能为空")
    album = await album_service.update_album(
        session,
        album,
        name=payload.name,
        description=payload.description,
        cover_file_id=cover_id,
        clear_cover=payload.clear_cover,
    )
    count = await _active_count(session, album.id)
    cover = await session.get(RustfsMetaData, album.cover_file_id) if album.cover_file_id else None
    return _album_out(album, count, cover)


@albums_router.delete("/{album_id}", summary="删除相册（不删除图片）")
async def delete_album(
    album_id: str,
    current: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    album = await _get_accessible_album(session, album_id, current)
    await album_service.delete_album(session, album)
    return {"code": 0, "message": "deleted"}


@albums_router.post("/{album_id}/items", response_model=AlbumItemsOut, summary="添加图片到相册")
async def add_album_items(
    album_id: str,
    payload: AlbumItemsIn,
    current: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    album = await _get_accessible_album(session, album_id, current)
    ids = [_parse_id(x, "file_ids") for x in payload.file_ids]
    added = await album_service.add_items(
        session, album, ids, owner_id=None if current.role == "admin" else album.owner_id
    )
    count = await _active_count(session, album.id)
    return AlbumItemsOut(added=[str(x) for x in added], item_count=count)


@albums_router.delete("/{album_id}/items/{file_id}", summary="从相册移除图片")
async def remove_album_item(
    album_id: str,
    file_id: str,
    current: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    album = await _get_accessible_album(session, album_id, current)
    removed = await album_service.remove_item(session, album, _parse_id(file_id, "file_id"))
    if not removed:
        raise HTTPException(status_code=404, detail="图片不在相册中")
    count = await _active_count(session, album.id)
    return {"code": 0, "message": "removed", "item_count": count}


# ----------------------------- 收藏夹 ----------------------------- #


@favorites_router.get("", summary="分页列出当前用户收藏的图片")
async def list_favorites(
    page: int = 1,
    page_size: int = 24,
    current: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    page = max(1, page)
    page_size = max(1, min(page_size, 100))
    items, total = await favorite_service.list_files(
        session, current.id, page=page, page_size=page_size
    )
    outs = await file_service.attach_owner_names(session, [FileOut.model_validate(i) for i in items])
    return {
        "items": [o.model_dump(mode="json") for o in outs],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@favorites_router.get("/ids", summary="当前用户收藏的全部图片 ID")
async def favorite_ids(
    current: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    ids = await favorite_service.list_ids(session, current.id)
    return {"file_ids": [str(i) for i in ids]}


@favorites_router.post("", summary="收藏图片")
async def add_favorite(
    payload: FavoriteIn,
    current: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    fid = _parse_id(payload.file_id, "file_id")
    rec = await file_service.get(session, fid)
    # 普通用户只能收藏自己的图片；管理员可收藏全平台图片
    if not rec or rec.status != 1 or (current.role != "admin" and rec.owner_id != current.id):
        raise HTTPException(status_code=404, detail="图片不存在")
    ok = await favorite_service.add(session, current.id, fid)
    if not ok:
        raise HTTPException(status_code=404, detail="图片不存在")
    return {"favorited": True, "file_id": str(fid)}


@favorites_router.delete("/{file_id}", summary="取消收藏")
async def remove_favorite(
    file_id: str,
    current: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    fid = _parse_id(file_id)
    await favorite_service.remove(session, current.id, fid)
    return {"favorited": False, "file_id": str(fid)}
