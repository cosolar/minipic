"""对外访问地址工具：统一按当前请求的站点/访问域名生成图片外链。

背景：站点可能通过多个域名访问（如 pic.minims.cn 及历史域名），而数据库里
历史 `url` 或存储配置的输出模板可能写死了某个旧域名（如 oss.towao.com）。对
`/proxy/plain/{bucket}/{key}` 这类本站代理外链，域名本身没有意义，统一替换为
当前请求的访问域名，保证「从哪个域名访问，就返回哪个域名的外链」。
"""
from contextvars import ContextVar, Token
from urllib.parse import quote, urlsplit

_PROXY_PREFIX = "/proxy/plain/"

# 当前请求的站点根地址（如 https://pic.minims.cn），由中间件为每个请求绑定
_request_origin: ContextVar[str] = ContextVar("minipic_request_origin", default="")


def request_origin(request) -> str:
    """解析当前请求对外可访问的站点根地址。

    反向代理会把原始协议与域名放在 X-Forwarded-Proto / X-Forwarded-Host 中，
    优先使用它们；没有代理头时回退到请求自身的 scheme + Host。
    """
    proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
    host = (request.headers.get("x-forwarded-host") or "").split(",")[0].strip()
    scheme = proto if proto in ("http", "https") else request.url.scheme
    if host:
        return f"{scheme}://{host}".rstrip("/")
    return str(request.base_url).rstrip("/")


def set_request_origin(origin: str) -> Token:
    return _request_origin.set((origin or "").rstrip("/"))


def reset_request_origin(token: Token) -> None:
    _request_origin.reset(token)


def get_request_origin() -> str:
    return _request_origin.get()


def build_proxy_url(bucket: str, object_key: str, origin: str | None = None) -> str:
    """生成 {域名}/proxy/plain/{bucket}/{path}；无可用域名时返回相对路径。"""
    base = (origin if origin is not None else get_request_origin()).rstrip("/")
    key = quote((object_key or "").lstrip("/"), safe="/")
    path = f"{_PROXY_PREFIX}{quote(bucket, safe='')}/{key}"
    return f"{base}{path}" if base else path


def normalize_public_url(url: str | None, origin: str | None = None) -> str | None:
    """把 `/proxy/plain/...` 外链的域名替换为当前访问域名。

    - 相对路径 `/proxy/plain/...` → 补当前域名；
    - 任意域名的 `/proxy/plain/...`（如历史 oss.towao.com）→ 替换为当前域名；
    - 其他自定义 CDN 模板外链（路径不是 /proxy/plain）→ 保持原样。
    """
    u = (url or "").strip()
    if not u:
        return u
    base = (origin if origin is not None else get_request_origin()).rstrip("/")
    if u.startswith(_PROXY_PREFIX):
        return f"{base}{u}" if base else u
    if u.startswith(("http://", "https://")):
        parts = urlsplit(u)
        if parts.path.startswith(_PROXY_PREFIX):
            suffix = parts.path + (f"?{parts.query}" if parts.query else "")
            return f"{base}{suffix}" if base else suffix
    return u
