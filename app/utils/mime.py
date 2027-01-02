"""文件类型（MIME）与安全响应头：所有对外文件出口统一在此收口。

安全约定：
- 不信任客户端上传时声明的 Content-Type，入库类型以扩展名为准，未知类型回落 octet-stream；
- HTML / JS / XML 等可执行类型绝不按可执行 MIME 回放；
- 公开访问入口只对安全图片类型内联展示，SVG 附加 CSP 沙箱，其余一律按附件下载；
- S3 网关响应同样附加 nosniff 与 CSP 沙箱，避免同源存储型 XSS。
"""
from pathlib import PurePath

# 可识别的扩展名 → 权威 Content-Type
EXT_CONTENT_TYPES: dict[str, str] = {
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "jfif": "image/jpeg",
    "png": "image/png",
    "gif": "image/gif",
    "webp": "image/webp",
    "bmp": "image/bmp",
    "tif": "image/tiff",
    "tiff": "image/tiff",
    "avif": "image/avif",
    "heic": "image/heic",
    "heif": "image/heif",
    "svg": "image/svg+xml",
    "ico": "image/x-icon",
    "txt": "text/plain; charset=utf-8",
    "json": "application/json",
    "pdf": "application/pdf",
}

# Web / 开放 API 上传允许的图片扩展名白名单
ALLOWED_IMAGE_EXTS: frozenset[str] = frozenset(
    {
        "jpg", "jpeg", "jfif", "png", "gif", "webp", "bmp",
        "tif", "tiff", "avif", "heic", "heif", "svg", "ico",
    }
)

# 安全内联展示的图片 MIME（不含 SVG，SVG 单独处理）
SAFE_INLINE_IMAGES: frozenset[str] = frozenset(
    {
        "image/jpeg", "image/png", "image/gif", "image/webp", "image/bmp",
        "image/tiff", "image/avif", "image/heic", "image/heif", "image/x-icon",
    }
)

# 可能被浏览器当作脚本/文档执行、绝不能按声明类型回放的扩展名
ACTIVE_EXTS: frozenset[str] = frozenset(
    {"html", "htm", "xhtml", "shtml", "mht", "mhtml", "js", "mjs", "xml", "xsl", "xslt", "swf", "svgz"}
)

_SVG_SANDBOX_CSP = "default-src 'none'; style-src 'unsafe-inline'; sandbox"
_LOCKDOWN_CSP = "default-src 'none'; style-src 'none'; img-src 'none'; sandbox"


def ext_of(name: str | None) -> str:
    """提取小写扩展名（不含点）。"""
    return PurePath(name or "").suffix.lstrip(".").lower()


def is_allowed_image_ext(ext: str | None) -> bool:
    return (ext or "").lower().lstrip(".") in ALLOWED_IMAGE_EXTS


def normalize_content_type(
    ext: str | None, declared: str | None = None, data: bytes | None = None
) -> str:
    """根据扩展名得到可安全入库/下发的 Content-Type。

    - 已知且非可执行扩展名 → 按扩展名映射的权威类型（不采信客户端声明）；
    - 可执行类型（html/js/xml 等）→ application/octet-stream；
    - 未知扩展名 → 仅接受安全的图片/文本/PDF 声明，否则回落 octet-stream；
      若给了字节且能嗅探出常见图片魔数，则按嗅探结果。
    """
    e = (ext or "").lower().lstrip(".")
    if e in EXT_CONTENT_TYPES and e not in ACTIVE_EXTS:
        return EXT_CONTENT_TYPES[e]
    if e in ACTIVE_EXTS:
        return "application/octet-stream"

    if data:
        sniffed = sniff_image_ext(data)
        if sniffed:
            return EXT_CONTENT_TYPES[sniffed]

    ct = (declared or "").split(";")[0].strip().lower()
    if ct in SAFE_INLINE_IMAGES or ct in ("image/svg+xml", "application/pdf", "text/plain", "application/json"):
        return ct
    return "application/octet-stream"


def sniff_image_ext(data: bytes | None) -> str | None:
    """按文件头魔数识别常见图片格式，识别不出返回 None。"""
    if not data:
        return None
    head = bytes(data[:32])
    if head.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head.startswith((b"GIF87a", b"GIF89a")):
        return "gif"
    if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    if head.startswith(b"BM"):
        return "bmp"
    if head.startswith((b"II*\x00", b"MM\x00*")):
        return "tiff"
    if len(head) >= 12 and head[4:8] == b"ftyp":
        brand = head[8:12]
        if brand in (b"avif", b"avis"):
            return "avif"
        if brand in (b"heic", b"heix", b"hevc", b"hevx", b"mif1", b"msf1"):
            return "heic"
    if head.startswith(b"\x00\x00\x01\x00"):
        return "ico"
    # SVG 文本：前几 KB 内出现 <svg 标签
    if b"<svg" in head.lower():
        return "svg"
    return None


def public_image_headers(content_type: str | None, ext: str | None = None) -> dict[str, str]:
    """公开读出口（/f、/v、/proxy 透传）的响应头：只允许安全图片内联，其余强制下载。"""
    e = (ext or "").lower().lstrip(".")
    ct = (content_type or "").split(";")[0].strip().lower()

    if e in ALLOWED_IMAGE_EXTS:
        media = EXT_CONTENT_TYPES[e]
    elif ct in SAFE_INLINE_IMAGES or ct == "image/svg+xml":
        media = ct
    else:
        return {
            "Content-Type": "application/octet-stream",
            "Content-Disposition": "attachment",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": _LOCKDOWN_CSP,
        }

    headers = {
        "Content-Type": media,
        "Content-Disposition": "inline",
        "X-Content-Type-Options": "nosniff",
    }
    if media == "image/svg+xml":
        # SVG 可内嵌脚本：CSP 沙箱 + 禁止外部资源，直接打开也不执行脚本
        headers["Content-Security-Policy"] = _SVG_SANDBOX_CSP
    return headers


def s3_object_headers(content_type: str | None, ext: str | None = None) -> dict[str, str]:
    """S3 网关 GET/HEAD 响应头：保留客户端可读性，但阻断脚本执行与活动内容内联。"""
    e = (ext or "").lower().lstrip(".")
    media = normalize_content_type(e, content_type) if e or content_type else "application/octet-stream"
    headers = {
        "Content-Type": media,
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": _LOCKDOWN_CSP,
    }
    if media in ("image/svg+xml", "text/html", "application/xhtml+xml", "text/xml", "application/xml"):
        headers["Content-Disposition"] = "attachment"
    return headers
