from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, Field


def _id_to_str(v):
    return str(v) if v is not None else None


class TokenOut(BaseModel):
    id: Annotated[str, BeforeValidator(_id_to_str)]
    name: str
    prefix: str = ""
    scopes: list[str] = []
    expires_at: datetime | None = None
    last_used_at: datetime | None = None
    last_used_ip: str | None = None
    revoked_at: datetime | None = None
    status: str = "active"  # active / revoked / expired
    created_by: str | None = None
    created_at: datetime | None = None


class TokenCreatedOut(TokenOut):
    """创建时额外返回一次明文 Token，之后任何接口都不再回传。"""

    token: str


class TokenCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    scopes: list[str] = Field(default_factory=lambda: ["upload"])
    expires_in_days: int | None = Field(default=None, ge=1, le=3650)


class TokenUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=64)
    scopes: list[str] | None = None
    expires_in_days: int | None = Field(default=None, ge=1, le=3650)
    # 置为 true 时清除过期时间（永久有效）
    clear_expires: bool = False
