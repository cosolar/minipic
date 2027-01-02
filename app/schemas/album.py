from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, Field

from app.schemas.file import FileOut


def _id_to_str(v):
    return str(v) if v is not None else None


def _coerce_id(v):
    """入参 ID 兼容字符串与整数（雪花 ID 超出 JS 安全整数，统一转字符串）。"""
    if v is None or isinstance(v, str):
        return v
    if isinstance(v, bool):
        return v
    return str(v)


IdIn = Annotated[str, BeforeValidator(_coerce_id)]


class AlbumCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    description: str | None = Field(default=None, max_length=512)


class AlbumUpdateIn(BaseModel):
    name: str | None = Field(default=None, max_length=128)
    description: str | None = Field(default=None, max_length=512)
    cover_file_id: IdIn | None = None
    clear_cover: bool = False


class AlbumOut(BaseModel):
    id: Annotated[str, BeforeValidator(_id_to_str)]
    name: str
    description: str | None = None
    cover_file_id: Annotated[str | None, BeforeValidator(_id_to_str)] = None
    cover_url: str | None = None
    item_count: int = 0
    owner_id: Annotated[str | None, BeforeValidator(_id_to_str)] = None
    created_by: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class AlbumDetailOut(AlbumOut):
    items: list[FileOut] = []


class AlbumItemsIn(BaseModel):
    file_ids: list[IdIn] = Field(default_factory=list)


class AlbumItemsOut(BaseModel):
    added: list[str] = []
    item_count: int = 0


class FavoriteIn(BaseModel):
    file_id: IdIn
