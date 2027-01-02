from datetime import datetime

from pydantic import BaseModel


class VariantOut(BaseModel):
    variant: str
    url: str | None = None
    proxy_url: str
    format: str | None = None
    width: int | None = None
    height: int | None = None
    size: int = 0
    status: str = "ready"
    error: str | None = None
    updated_at: datetime | None = None
