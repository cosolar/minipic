"""S3 协议网关管理接口的出入参模型。"""
from datetime import datetime

from pydantic import BaseModel, Field


class S3CredentialOut(BaseModel):
    id: str
    name: str | None = None
    access_key_id: str
    secret_access_key: str
    updated_by: str | None = None
    updated_at: datetime | None = None


class S3BucketOption(BaseModel):
    name: str
    label: str | None = None
    is_default: bool = False


class S3ConfigOut(BaseModel):
    endpoint: str
    region: str = "us-east-1"
    addressing_style: str = "path"
    # Virtual Hosted Style 后缀（未启用为空字符串），如 s3.towao.com
    virtual_host_suffix: str = ""
    # 兼容字段：默认取当前用户最早的一对密钥；多密钥请使用 credentials 列表
    access_key_id: str = ""
    secret_access_key: str = ""
    credentials: list[S3CredentialOut] = []
    default_bucket: str | None = None
    is_admin: bool = False
    buckets: list[str] = []
    bucket_options: list[S3BucketOption] = []
    max_upload_mb: int = 100
    storage_configured: bool = False
    updated_by: str | None = None
    updated_at: datetime | None = None


class S3KeyIn(BaseModel):
    name: str | None = Field(default=None, max_length=64)


class S3RotateOut(BaseModel):
    id: str
    name: str | None = None
    access_key_id: str
    secret_access_key: str
    updated_by: str | None = None
    updated_at: datetime | None = None
