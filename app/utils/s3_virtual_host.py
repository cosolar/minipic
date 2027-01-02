"""S3 网关 Virtual Hosted Style 支持（{bucket}.s3.example.com/{key}）。

AWS SDK 在 Virtual Hosted Style 下把桶名放进 Host 子域名、路径只剩对象 key；
这里在路由前把请求重写为网关内部的 Path-style 路径 /s3/{bucket}{path}，
并把原始路径放进 X-Original-URI，供 SigV4 按客户端签名时的路径验签。
"""
import re

from app.config import settings

_BUCKET_LABEL_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
_S3_PREFIX = "/s3"


def _virtual_host_suffixes() -> list[str]:
    raw = (settings.S3_VIRTUAL_HOST_SUFFIX or "").strip().lower()
    return [s.strip().lstrip(".") for s in raw.split(",") if s.strip()]


def _host_without_port(host: str) -> str:
    h = (host or "").strip().lower()
    if h.startswith("["):
        return h
    return h.split(":", 1)[0]


def extract_virtual_host_bucket(host: str) -> str | None:
    """从 Host 头提取虚拟主机桶名；不匹配配置的后缀时返回 None。"""
    hostname = _host_without_port(host)
    for suffix in _virtual_host_suffixes():
        tail = "." + suffix
        if hostname.endswith(tail):
            bucket = hostname[: -len(tail)]
            # TLS 通配证书只覆盖一级子域名，桶名不允许带点
            if "." not in bucket and _BUCKET_LABEL_RE.match(bucket):
                return bucket
    return None


def _header(scope, name: bytes) -> str:
    for k, v in scope.get("headers") or []:
        if k.lower() == name:
            return v.decode("latin-1")
    return ""


class S3VirtualHostMiddleware:
    """纯 ASGI 中间件：把虚拟主机 S3 请求改写成 /s3/{bucket}/... 交给现有路由。"""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get("type") == "http":
            rewritten = self._rewrite(scope)
            if rewritten is not None:
                scope = rewritten
        await self.app(scope, receive, send)

    @staticmethod
    def _rewrite(scope):
        bucket = extract_virtual_host_bucket(_header(scope, b"host"))
        if not bucket:
            return None
        path = scope.get("path") or "/"
        # Nginx 已改写为 /s3/... 时不再重复加前缀，X-Original-URI 保持反代传入值
        if path == _S3_PREFIX or path.startswith(_S3_PREFIX + "/"):
            return None
        raw = scope.get("raw_path") or path.encode("utf-8")
        if not raw.startswith(b"/"):
            raw = b"/" + raw
        if path in ("", "/"):
            new_path = f"{_S3_PREFIX}/{bucket}"
            new_raw = new_path.encode("utf-8")
        else:
            new_path = f"{_S3_PREFIX}/{bucket}{path}"
            new_raw = f"{_S3_PREFIX}/{bucket}".encode("utf-8") + raw

        headers = [
            (k, v) for k, v in (scope.get("headers") or [])
            if k.lower() != b"x-original-uri"
        ]
        headers.append((b"x-original-uri", raw))
        new_scope = dict(scope)
        new_scope["path"] = new_path
        new_scope["raw_path"] = new_raw
        new_scope["headers"] = headers
        state = dict(scope.get("state") or {})
        state["s3_virtual_host"] = bucket
        new_scope["state"] = state
        return new_scope
