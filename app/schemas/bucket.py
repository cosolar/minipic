from datetime import datetime

from pydantic import BaseModel, Field


class BucketOut(BaseModel):
    name: str
    label: str | None = None
    purpose: str | None = None
    is_default: bool = False
    enabled: bool = True
    has_config: bool = False
    exists: bool = True
    file_count: int = 0
    total_size: int = 0
    created_at: datetime | None = None
    updated_at: datetime | None = None


class BucketCreateIn(BaseModel):
    name: str = Field(min_length=3, max_length=63)
    label: str | None = Field(default=None, max_length=128)
    purpose: str | None = Field(default=None, max_length=255)
    is_default: bool = False


class BucketUpdateIn(BaseModel):
    label: str | None = Field(default=None, max_length=128)
    purpose: str | None = Field(default=None, max_length=255)
    is_default: bool | None = None
    enabled: bool | None = None
