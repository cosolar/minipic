"""短链接口出入参模型。"""
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, Field


def _id_to_str(v):
    return str(v) if v is not None else None


class ShortLinkCreate(BaseModel):
    file_id: str
    # 可选自定义短链 token（4-32 位字母数字_-）；留空自动生成 12 位随机 token
    token: str | None = None
    # True 时额外再生成一条新短链（默认复用该文件已有短链，幂等返回）
    renew: bool = False
    # 有效期天数（None / 0 表示永久）
    expires_in_days: int | None = Field(default=None, ge=0, le=3650)
    # 访问密码（可选，4-64 位）
    password: str | None = Field(default=None, max_length=64)


class ShortLinkUpdate(BaseModel):
    expires_in_days: int | None = Field(default=None, ge=0, le=3650)
    clear_expiry: bool = False
    password: str | None = Field(default=None, max_length=64)
    clear_password: bool = False


class ShortLinkOut(BaseModel):
    id: Annotated[str, BeforeValidator(_id_to_str)]
    token: str
    url: str
    file_id: Annotated[str, BeforeValidator(_id_to_str)]
    owner_id: Annotated[str | None, BeforeValidator(_id_to_str)] = None
    file_name: str | None = None
    expires_at: datetime | None = None
    has_password: bool = False
    hits: int = 0
    last_accessed_at: datetime | None = None
    expired: bool = False
    created_at: datetime | None = None
