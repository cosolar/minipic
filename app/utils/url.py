import mimetypes
import os
import random
import re

from app.config import UPLOAD_PATH_PLACEHOLDERS
from app.services import storage_config
from app.utils.time import now_shanghai

__all__ = [
    "get_ext", "render_upload_path", "build_output_url",
    "UPLOAD_PATH_PLACEHOLDERS", "BUCKET_NAME_RE", "validate_bucket_name",
]

# S3 桶命名规则（长度 3..63，仅字母数字、点、连字符，且首尾必须是字母数字）
BUCKET_NAME_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9.\-]{1,61}[a-zA-Z0-9]$")


def validate_bucket_name(name: str | None) -> str:
    """校验并返回合法桶名；非法时抛 ValueError（含原因），供调用方转成 400。"""
    value = (name or "").strip()
    if not value:
        raise ValueError("bucket is required")
    if not (3 <= len(value) <= 63) or not BUCKET_NAME_RE.match(value):
        raise ValueError(f"invalid bucket name: {value}")
    return value


def get_ext(filename: str | None = None, content_type: str | None = None) -> str:
    ext = ""
    if filename:
        ext = os.path.splitext(filename)[1].lstrip(".").lower()
    if not ext and content_type:
        ext = (mimetypes.guess_extension(content_type) or "").lstrip(".").lower()
    return ext


def render_upload_path(
    md5_hex: str, ext: str, bucket: str, owner_id: int | None = None
) -> str:
    """按 RUSTFS_UPLOAD_PATH_PATTERN 生成对象 key（不含桶前缀）。

    对象 key 与桶解耦：桶只出现在输出 URL 模板的 {RUSTFS_BUCKET_NAME}，
    否则 URL 会拼成 proxy/plain/halo/halo/... 双桶前缀——与 RustFS 中实际
    对象 key 约定不符（同步、S3 网关上传的 key 均不带桶前缀）。

    - pattern 含 {bucket}：按 pattern 渲染后剥掉开头的 "{bucket}/" 前缀
    - pattern 不含 {bucket}：直接渲染，不再自动补桶前缀

    跨桶唯一性由 (bucket, object_key) 联合唯一约束保证（见 models.py），
    不再依赖 key 内嵌桶名。bucket 为必填：调用方必须先解析并校验目标桶。
    """
    if not bucket:
        raise ValueError("bucket is required")

    # 统一用上海时间取年份，与 created_at 时区保持一致，避免跨年时 UTC/本地不一致
    now = now_shanghai()
    values = {
        "bucket": bucket,
        "year": now.strftime("%Y"),
        "month": now.strftime("%m"),
        "day": now.strftime("%d"),
        "md5": md5_hex,
        # 时间戳文件名：yyyymmddhhmmss + 毫秒SSS + 6 位随机数字（如 20260831201234567123456）
        "stamp": now.strftime("%Y%m%d%H%M%S")
        + now.strftime("%f")[:3]
        + f"{random.randint(0, 999999):06d}",
        "extName": ext or "bin",
    }

    pattern = storage_config.get_storage_config(owner_id).upload_path_pattern
    if not pattern:
        raise ValueError("存储路径模板未配置，请前往「存储配置」完成配置")
    key = pattern.format(**values)
    # 兼容 pattern 含 {bucket}（或历史自动补前缀）产生的 "bucket/" 开头：剥掉，
    # 保证 object_key 不含桶前缀，桶由 URL 模板单独承担。
    prefix = f"{bucket}/"
    if key.startswith(prefix):
        key = key[len(prefix):]
    return key


def build_output_url(
    object_key: str,
    bucket: str | None = None,
    owner_id: int | None = None,
    *,
    base_url: str | None = None,
) -> str:
    """生成对外访问 URL。

    规则固定且可预期（优先级从高到低）：
    1. 管理员填写的 output_url_pattern（非空）→ 按模板渲染（含 {RUSTFS_BUCKET_NAME}/{path}）；
    2. 未配置 → 默认 /proxy/plain/{桶名}/{对象key}（传入 base_url 时补成绝对地址）。
    """
    if not bucket:
        raise ValueError("bucket is required")
    from urllib.parse import quote

    pattern = (storage_config.get_storage_config(owner_id).output_url_pattern or "").strip()
    if pattern:
        url = pattern.format(RUSTFS_BUCKET_NAME=bucket, path=object_key.lstrip("/"))
        # 输出模板若指向本站 /proxy/plain 代理路径，去掉写死的域名只保留相对路径：
        # 站点可能同时通过多个域名访问，响应时再按当前访问域名补全（见 public_url）。
        from urllib.parse import urlsplit

        parts = urlsplit(url)
        if parts.path.startswith("/proxy/plain/"):
            url = parts.path + (f"?{parts.query}" if parts.query else "")
    else:
        encoded_key = quote(object_key.lstrip("/"), safe="/")
        url = f"/proxy/plain/{quote(bucket, safe='')}/{encoded_key}"
    if base_url and url.startswith("/"):
        return base_url.rstrip("/") + url
    return url
