from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, model_validator

from app.utils.public_url import normalize_public_url


# 雪花 ID 在 Python 中是 int，但 JS 的 Number 会丢失 >2^53 的精度，
# 故 API 一律以字符串返回；用 BeforeValidator 兼容 ORM 的 int 主键。
def _id_to_str(v):
    return str(v) if v is not None else None


class FileOut(BaseModel):
    id: Annotated[str, BeforeValidator(_id_to_str)]
    bucket: str
    object_key: str
    file_name: str | None = None
    original_name: str | None = None
    ext: str | None = None
    md5: str | None = None
    etag: str | None = None
    size: int = 0
    content_type: str | None = None
    width: int | None = None
    height: int | None = None
    url: str | None = None
    short_url: str | None = None
    short_token: str | None = None
    acl: str = "public-read"
    remark: str | None = None
    tags: str | None = ""
    owner_id: Annotated[str | None, BeforeValidator(_id_to_str)] = None
    # 上传人展示名（昵称优先，其次用户名；无归属或用户已不存在时为 SYSTEM）
    owner_name: str | None = None
    # 上传人头像访问地址（未设置头像时为 None）
    owner_avatar: str | None = None
    status: int = 1
    deleted_at: datetime | None = None
    deleted_by: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    duplicate: bool | None = None  # 仅上传接口返回：内容 md5 已存在、复用已有记录

    model_config = {"from_attributes": True}

    @model_validator(mode="after")
    def _normalize_url_domain(self):
        """本站代理外链按当前请求的访问域名返回，兼容历史写死域名的记录。"""
        if self.url:
            normalized = normalize_public_url(self.url)
            if normalized:
                self.url = normalized
        return self


class FileUpdate(BaseModel):
    original_name: str | None = None
    remark: str | None = None
    tags: str | None = None


class CheckIn(BaseModel):
    """秒传预检：客户端先传 md5+bucket，命中则无需再传文件字节。"""

    md5: str
    bucket: str


class BatchDeleteIn(BaseModel):
    ids: list[str]


class SyncRequest(BaseModel):
    bucket: str | None = None
    prefix: str = ""
    force: bool = False
    fill_image_size: bool = True


class FileQuery(BaseModel):
    page: int = 1
    page_size: int = 20
    keyword: str | None = None
    ext: str | None = None
    bucket: str | None = None
    md5: str | None = None
    min_size: int | None = None
    max_size: int | None = None
    start_date: str | None = None
    end_date: str | None = None
    tag: str | None = None
    sort_by: str = "created_at"
    order: str = "desc"


class PaginatedFiles(BaseModel):
    items: list[FileOut]
    total: int
    page: int
    page_size: int
