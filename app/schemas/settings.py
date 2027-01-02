from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class StorageSettingsOut(BaseModel):
    """存储配置出参：Secret 永不回传明文，仅告知是否已配置。"""

    protocol: str = "s3"
    endpoint_url: str = ""
    access_key_id: str = ""
    secret_access_key_set: bool = False
    region_name: str = "us-east-1"
    acl: str = "public-read"
    addressing_style: str = "path"
    output_url_pattern: str = ""
    upload_path_pattern: str = "{year}/{stamp}.{extName}"
    quota_gb: int = 100
    max_upload_size_mb: int = 100
    configured: bool = False
    updated_by: str | None = None
    updated_at: datetime | None = None


class StorageSettingsIn(BaseModel):
    protocol: str = "s3"
    endpoint_url: str = Field(min_length=1, max_length=512)
    access_key_id: str = Field(min_length=1, max_length=256)
    # 留空表示保持原 Secret 不变（GET 不会回传明文）
    secret_access_key: str | None = Field(default=None, max_length=512)
    region_name: str = Field(default="us-east-1", max_length=64)
    acl: str = Field(default="public-read", max_length=32)
    addressing_style: str = Field(default="path", max_length=16)
    output_url_pattern: str = Field(default="", max_length=512)
    upload_path_pattern: str = Field(min_length=1, max_length=256)
    quota_gb: int = Field(default=100, ge=1, le=100000)
    max_upload_size_mb: int = Field(default=100, ge=1, le=102400)


class StorageTestIn(BaseModel):
    """连接测试入参：字段均可选，未提供时使用已保存配置，secret 留空同样回退已保存值。"""

    protocol: str | None = None
    endpoint_url: str | None = None
    access_key_id: str | None = None
    secret_access_key: str | None = None
    region_name: str | None = None
    acl: str | None = None
    addressing_style: str | None = None
    output_url_pattern: str | None = None
    upload_path_pattern: str | None = None
    quota_gb: int | None = None
    max_upload_size_mb: int | None = None


class StorageTestOut(BaseModel):
    ok: bool
    latency_ms: int = 0
    buckets: list[str] = []
    error: str | None = None


class SiteSettingsOut(BaseModel):
    """站点级图床策略（防盗链 + 图片处理）。"""

    register_enabled: bool = True
    hotlink_enabled: bool = False
    hotlink_allow_empty: bool = True
    hotlink_whitelist: list[str] = []
    image_process_enabled: bool = True
    thumb_max_width: int = 480
    medium_max_width: int = 1280
    compress_enabled: bool = True
    compress_max_width: int = 1920
    compress_quality: int = 82
    # 图片代理（/proxy/plain/...）
    proxy_enabled: bool = True
    proxy_engine: str = "builtin"
    proxy_preset: str = "balanced"
    proxy_format: str = "auto"
    proxy_quality: int = 82
    proxy_max_width: int = 1920
    proxy_upscale: bool = False
    proxy_cache_max_age: int = 86400
    proxy_public_base_url: str = ""
    proxy_sign_key: str = ""
    proxy_sign_salt: str = ""
    proxy_imgproxy_url: str = ""
    proxy_imgproxy_key: str = ""
    proxy_imgproxy_salt: str = ""
    # 站点品牌
    site_name: str = "MiniPic"
    site_subtitle: str = "MINIPIC"
    site_subtitle_align: str = "left"
    site_logo: str = ""
    site_footer_enabled: bool = True
    site_footer: str = ""
    # 邮件服务（SMTP）；smtp_password 永不回传明文，仅告知是否已配置
    smtp_enabled: bool = False
    smtp_host: str = ""
    smtp_port: int = 465
    smtp_username: str = ""
    smtp_password_set: bool = False
    smtp_encryption: str = "ssl"
    smtp_from_email: str = ""
    smtp_from_name: str = ""
    email_verify_enabled: bool = False
    # 告警通知
    alert_enabled: bool = False
    alert_webhook_url: str = ""
    alert_email: str = ""
    alert_quota_percent: int = 90
    alert_sync_fail_enabled: bool = True
    alert_min_interval_minutes: int = 30
    proxy_presets: dict = Field(default_factory=dict)
    # 当前图片处理后端（pyvips + libvips 版本，或 pillow fallback），只读
    image_engine: str = ""
    updated_by: str | None = None
    updated_at: datetime | None = None


class SiteSettingsIn(BaseModel):
    register_enabled: bool = True
    hotlink_enabled: bool = False
    hotlink_allow_empty: bool = True
    hotlink_whitelist: list[str] = Field(default_factory=list)
    image_process_enabled: bool = True
    thumb_max_width: int = Field(default=480, ge=64, le=2048)
    medium_max_width: int = Field(default=1280, ge=64, le=4096)
    compress_enabled: bool = True
    compress_max_width: int = Field(default=1920, ge=64, le=8192)
    compress_quality: int = Field(default=82, ge=1, le=100)
    # 图片代理（/proxy/plain/...）
    proxy_enabled: bool = True
    proxy_engine: Literal["builtin", "imgproxy"] = "builtin"
    proxy_preset: Literal["balanced", "quality", "traffic", "original", "custom"] = "balanced"
    proxy_format: Literal["auto", "webp", "jpeg", "png", "original"] = "auto"
    proxy_quality: int = Field(default=82, ge=1, le=100)
    proxy_max_width: int = Field(default=1920, ge=0, le=8192)
    proxy_upscale: bool = False
    proxy_cache_max_age: int = Field(default=86400, ge=0, le=31536000)
    proxy_public_base_url: str = Field(default="", max_length=256)
    proxy_sign_key: str = Field(default="", max_length=128)
    proxy_sign_salt: str = Field(default="", max_length=128)
    proxy_imgproxy_url: str = Field(default="", max_length=512)
    proxy_imgproxy_key: str = Field(default="", max_length=128)
    proxy_imgproxy_salt: str = Field(default="", max_length=128)
    # 站点品牌
    site_name: str = Field(default="MiniPic", max_length=64)
    site_subtitle: str = Field(default="MINIPIC", max_length=64)
    site_subtitle_align: Literal["left", "center", "right", "justify"] = "left"
    site_logo: str = Field(default="", max_length=1_500_000)
    site_footer_enabled: bool = True
    site_footer: str = Field(default="", max_length=5000)
    # 邮件服务（SMTP）；smtp_password 留空/None 表示保持原密码不变
    smtp_enabled: bool = False
    smtp_host: str = Field(default="", max_length=255)
    smtp_port: int = Field(default=465, ge=1, le=65535)
    smtp_username: str = Field(default="", max_length=255)
    smtp_password: str | None = Field(default=None, max_length=255)
    smtp_encryption: Literal["ssl", "starttls", "none"] = "ssl"
    smtp_from_email: str = Field(default="", max_length=255)
    smtp_from_name: str = Field(default="", max_length=128)
    # 告警通知
    alert_enabled: bool = False
    alert_webhook_url: str = Field(default="", max_length=512)
    alert_email: str = Field(default="", max_length=255)
    alert_quota_percent: int = Field(default=90, ge=1, le=100)
    alert_sync_fail_enabled: bool = True
    alert_min_interval_minutes: int = Field(default=30, ge=0, le=1440)


class EmailTestIn(BaseModel):
    to_email: str = Field(min_length=3, max_length=255)
