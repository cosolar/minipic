from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, Field


def _id_to_str(v):
    return str(v) if v is not None else None


Id = Annotated[str, BeforeValidator(_id_to_str)]


class UserAdminOut(BaseModel):
    id: Id
    username: str
    nickname: str | None = None
    avatar: str | None = None
    bio: str | None = None
    role: str = "user"
    status: int = 1
    quota_gb: int | None = None
    created_at: datetime | None = None
    last_login_at: datetime | None = None
    file_count: int = 0
    used_bytes: int = 0

    model_config = {"from_attributes": True}


class UserCreateIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=6, max_length=128)
    nickname: str | None = Field(default=None, max_length=128)
    role: str = "user"
    quota_gb: int | None = Field(default=None, ge=0)


class UserUpdateIn(BaseModel):
    nickname: str | None = Field(default=None, max_length=128)
    role: str | None = None
    status: int | None = None
    quota_gb: int | None = Field(default=None, ge=0)


class ResetPasswordIn(BaseModel):
    new_password: str = Field(min_length=6, max_length=128)
