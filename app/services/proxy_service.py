"""图片代理服务：/proxy/plain/{bucket}/{key} 按后台压缩策略实时处理图片并返回。

URL 采用 imgproxy 风格：
    /proxy/plain/{bucket}/{key}                     使用后台默认压缩策略
    /proxy/plain/w:480/q:75/f:webp/{bucket}/{key}   按指令覆盖尺寸/质量/格式
    /proxy/plain/rs:fill:400:300/g:sm/{bucket}/{key}
    /proxy/sig/{signature}/...                      配置签名密钥后的签名访问

处理指令段使用 `名称:参数:参数...` 形式，从左到右解析，遇到第一个未知指令即视为桶名开始。
支持的指令：w/width、h/height、q/quality、f/format、rs/resize(fit|fill|force)、s/size、g/gravity。

压缩后端（后台「系统设置 → 图片代理」配置）：
    builtin  —— 内置处理器（pyvips / libvips，无法加载时回退 Pillow），带内存 LRU 缓存
                （按 bucket+key+参数缓存处理结果）
    imgproxy —— 转发到外部 imgproxy 服务，原图通过带 HMAC 签名的 /proxy/src 端点提供
"""
import asyncio
import base64
import hashlib
import hmac
import mimetypes
import time
from collections import OrderedDict
from dataclasses import dataclass

from app.clients import rustfs
from app.config import settings
from app.services import imaging, site_config
from app.utils.log import get_logger
from app.utils.url import validate_bucket_name

log = get_logger("proxy")

PROCESSABLE_EXTS = ("jpg", "jpeg", "png", "webp", "bmp", "tif", "tiff")
MEDIA_TYPES = {"webp": "image/webp", "jpeg": "image/jpeg", "png": "image/png"}
_SOURCE_FORMATS = {"jpg": "jpeg", "jpeg": "jpeg", "png": "png", "webp": "webp"}
_FORMAT_ALIASES = {
    "jpg": "jpeg",
    "jpeg": "jpeg",
    "png": "png",
    "webp": "webp",
    "auto": "auto",
    "original": "original",
    "orig": "original",
}
_RESIZE_ALIASES = {"fit": "fit", "fill": "fill", "force": "force", "auto": "fit"}

_OPTION_NAMES = {
    "w", "width", "h", "height", "q", "quality", "f", "format",
    "rs", "resize", "s", "size", "g", "gravity", "raw",
}

# 内存 LRU 缓存：上限 64MB，单进程内有效；多实例部署时每个实例各自缓存
_CACHE_LIMIT_BYTES = 64 * 1024 * 1024
_cache: "OrderedDict[str, tuple[bytes, str, str]]" = OrderedDict()
_cache_size = 0


class ProxyParseError(ValueError):
    """代理 URL 解析失败（对应 400）。"""


@dataclass
class ProxyOptions:
    width: int | None = None
    height: int | None = None
    quality: int | None = None
    format: str | None = None
    resize: str = "fit"
    upscale: bool | None = None
    gravity: str = "ce"


@dataclass
class ProxyTarget:
    mode: str  # plain | sig
    signature: str | None
    options: ProxyOptions
    option_segments: list[str]
    bucket: str
    key: str
    rest_after_mode: str  # sig 模式下参与签名的路径（options/bucket/key）


@dataclass
class ProxyResult:
    data: bytes
    media_type: str
    fmt: str
    cache: str  # HIT | MISS


def guess_media_type(key: str) -> str:
    ext = key.rsplit(".", 1)[-1].lower() if "." in key else ""
    if ext in ("jpg", "jpeg"):
        return "image/jpeg"
    if ext in ("png", "webp", "gif", "svg", "bmp", "tif", "tiff", "avif"):
        return "image/svg+xml" if ext == "svg" else f"image/{'tiff' if ext == 'tif' else ext}"
    guessed, _ = mimetypes.guess_type("x." + ext) if ext else (None, None)
    return guessed or "application/octet-stream"


def _parse_int(raw: str, name: str, lo: int, hi: int) -> int:
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise ProxyParseError(f"invalid {name}: {raw}")
    if value < lo or value > hi:
        raise ProxyParseError(f"{name} out of range ({lo}-{hi}): {value}")
    return value


def _parse_option(segment: str, opts: ProxyOptions) -> bool:
    """尝试把一段解析为处理指令；不是已知指令时返回 False（视为桶名）。"""
    if ":" in segment:
        name, _, rest = segment.partition(":")
        if name.lower() not in _OPTION_NAMES and "=" in name:
            name, _, rest = segment.partition("=")
    elif "=" in segment:
        name, _, rest = segment.partition("=")
    else:
        return False
    key = name.lower()
    if key not in _OPTION_NAMES:
        return False
    args = rest.split(":")

    def arg(i: int) -> str:
        return args[i] if i < len(args) else ""

    if key in ("w", "width"):
        opts.width = _parse_int(arg(0), "width", 0, 8192) or None
    elif key in ("h", "height"):
        opts.height = _parse_int(arg(0), "height", 0, 8192) or None
    elif key in ("q", "quality"):
        opts.quality = _parse_int(arg(0), "quality", 1, 100)
    elif key in ("f", "format"):
        fmt = arg(0).lower()
        if fmt not in _FORMAT_ALIASES:
            raise ProxyParseError(f"unsupported format: {arg(0)}")
        opts.format = _FORMAT_ALIASES[fmt]
    elif key in ("rs", "resize"):
        rtype = arg(0).lower()
        if rtype not in _RESIZE_ALIASES:
            raise ProxyParseError(f"unsupported resize type: {arg(0)}")
        opts.resize = _RESIZE_ALIASES[rtype]
        if arg(1):
            opts.width = _parse_int(arg(1), "width", 0, 8192) or None
        if arg(2):
            opts.height = _parse_int(arg(2), "height", 0, 8192) or None
        if len(args) > 3 and arg(3) != "":
            opts.upscale = arg(3) == "1"
    elif key in ("s", "size"):
        if arg(0):
            opts.width = _parse_int(arg(0), "width", 0, 8192) or None
        if arg(1):
            opts.height = _parse_int(arg(1), "height", 0, 8192) or None
        if len(args) > 2 and arg(2) != "":
            opts.upscale = arg(2) == "1"
    elif key in ("g", "gravity"):
        opts.gravity = (arg(0) or "ce").lower()
    elif key == "raw":
        # 兼容 imgproxy 的 raw 指令：占位忽略
        pass
    return True


def parse_target(rest: str) -> ProxyTarget:
    """解析 /proxy 之后的路径：{mode}/{options...}/{bucket}/{key}。"""
    parts = [p for p in (rest or "").split("/") if p != ""]
    if not parts:
        raise ProxyParseError("empty proxy path")
    mode = parts[0].lower()
    signature: str | None = None
    if mode in ("plain", "insecure"):
        mode = "plain"
        parts = parts[1:]
    elif mode == "sig":
        if len(parts) < 3:
            raise ProxyParseError("signed proxy url requires signature")
        signature = parts[1]
        parts = parts[2:]
    else:
        raise ProxyParseError("unsupported proxy mode (expected plain or sig)")

    opts = ProxyOptions()
    option_segments: list[str] = []
    idx = 0
    while idx < len(parts) and _parse_option(parts[idx], opts):
        option_segments.append(parts[idx])
        idx += 1

    remaining = parts[idx:]
    if len(remaining) < 2:
        raise ProxyParseError("proxy url requires bucket and object key")
    try:
        bucket = validate_bucket_name(remaining[0])
    except ValueError as e:
        raise ProxyParseError(str(e))
    key_parts = remaining[1:]
    if any(p in (".", "..") for p in key_parts):
        raise ProxyParseError("invalid object key")
    key = "/".join(key_parts).strip("/")
    if not key:
        raise ProxyParseError("object key is required")
    return ProxyTarget(
        mode=mode,
        signature=signature,
        options=opts,
        option_segments=option_segments,
        bucket=bucket,
        key=key,
        rest_after_mode="/".join(parts),
    )


def sign_local_path(rest_after_mode: str, cfg: site_config.SiteConfig) -> str | None:
    """本地签名模式 /proxy/sig/{signature}/{options}/{bucket}/{key} 的签名值。"""
    key = (cfg.proxy_sign_key or "").strip()
    if not key:
        return None
    salt = (cfg.proxy_sign_salt or "").strip()
    msg = f"{salt}/{rest_after_mode}".encode()
    return hmac.new(key.encode(), msg, hashlib.sha256).hexdigest()[:40]


def verify_local_signature(target: ProxyTarget, cfg: site_config.SiteConfig) -> bool:
    expected = sign_local_path(target.rest_after_mode, cfg)
    if not expected or not target.signature:
        return False
    return hmac.compare_digest(expected, target.signature)


def _source_secret(cfg: site_config.SiteConfig) -> bytes:
    return ((cfg.proxy_sign_key or "").strip() or settings.JWT_SECRET).encode()


def build_source_signature(bucket: str, key: str, exp: int, cfg: site_config.SiteConfig) -> str:
    """外部 imgproxy 回源到 /proxy/src 时使用的短期签名。"""
    msg = f"{bucket}/{key}/{exp}".encode()
    return hmac.new(_source_secret(cfg), msg, hashlib.sha256).hexdigest()[:40]


def verify_source_signature(
    bucket: str, key: str, exp: int, sig: str, cfg: site_config.SiteConfig
) -> bool:
    if not exp or int(exp) < int(time.time()) - 60:
        return False
    expected = build_source_signature(bucket, key, int(exp), cfg)
    return hmac.compare_digest(expected, sig or "")


def should_passthrough(target: ProxyTarget, cfg: site_config.SiteConfig) -> bool:
    """无需处理的请求直接流式透传原图：非可处理图片格式，或「原图直出」且无处理指令。"""
    ext = target.key.rsplit(".", 1)[-1].lower() if "." in target.key else ""
    if ext not in PROCESSABLE_EXTS:
        return True
    o = target.options
    if any((o.width, o.height, o.quality, o.format, o.resize != "fit", o.upscale is not None)):
        return False
    return (cfg.proxy_format or "auto") == "original" and int(cfg.proxy_max_width or 0) <= 0


def cache_control(cfg: site_config.SiteConfig) -> str:
    max_age = int(cfg.proxy_cache_max_age or 0)
    return f"public, max-age={max_age}" if max_age > 0 else "no-store"


def clear_cache() -> None:
    global _cache_size
    _cache.clear()
    _cache_size = 0


def cache_stats() -> dict:
    return {"entries": len(_cache), "bytes": _cache_size}


def _cache_key(
    target: ProxyTarget, cfg: site_config.SiteConfig, accept: str, owner_id: int | None = None
) -> str:
    o = target.options
    fmt = o.format or cfg.proxy_format or "auto"
    if fmt == "auto":
        fmt = "webp" if "image/webp" in (accept or "").lower() else "orig"
    return "|".join(
        [
            f"o{owner_id}",
            target.bucket,
            target.key,
            f"w{o.width}",
            f"h{o.height}",
            f"q{o.quality}",
            f"f{fmt}",
            f"rs{o.resize}",
            f"g{o.gravity}",
            f"up{o.upscale}",
            f"cf{cfg.proxy_format}",
            f"cq{cfg.proxy_quality}",
            f"cw{cfg.proxy_max_width}",
            f"cu{int(bool(cfg.proxy_upscale))}",
        ]
    )


def _cache_get(key: str) -> tuple[bytes, str, str] | None:
    value = _cache.get(key)
    if value is None:
        return None
    _cache.move_to_end(key)
    return value


def _cache_put(key: str, value: tuple[bytes, str, str]) -> None:
    global _cache_size
    old = _cache.pop(key, None)
    if old is not None:
        _cache_size -= len(old[0])
    _cache[key] = value
    _cache_size += len(value[0])
    while _cache_size > _CACHE_LIMIT_BYTES and _cache:
        _, evicted = _cache.popitem(last=False)
        _cache_size -= len(evicted[0])


def resolve_format(opts: ProxyOptions, cfg: site_config.SiteConfig, base_fmt: str, accept: str) -> str:
    """确定输出格式：指令 > 后台策略；auto 按 Accept 协商 webp，否则保持源格式。"""
    fmt = opts.format or cfg.proxy_format or "auto"
    if fmt == "original":
        return base_fmt
    if fmt == "auto":
        if "image/webp" in (accept or "").lower():
            return "webp"
        return base_fmt
    return fmt


def _target_box(opts: ProxyOptions, cfg: site_config.SiteConfig) -> tuple[int, int]:
    width = int(opts.width or 0)
    height = int(opts.height or 0)
    if width <= 0 and height <= 0:
        width = int(cfg.proxy_max_width or 0)
    return width, height


def _render(
    data: bytes, opts: ProxyOptions, cfg: site_config.SiteConfig, accept: str
) -> tuple[bytes, str, str] | None:
    """纯 CPU 图片处理（在线程池执行）。返回 (bytes, media_type, format)；动图/无法解析返回 None。"""
    info = imaging.probe(data)
    if info is None or info.animated:
        return None
    base_fmt = info.format if info.format in _SOURCE_FORMATS.values() else "png"
    out_fmt = resolve_format(opts, cfg, base_fmt, accept)
    width, height = _target_box(opts, cfg)
    allow_up = bool(opts.upscale if opts.upscale is not None else cfg.proxy_upscale)
    quality = max(1, min(100, int(opts.quality or cfg.proxy_quality or 82)))

    rendered = imaging.render(
        data,
        width=width,
        height=height,
        resize=opts.resize or "fit",
        allow_upscale=allow_up,
        gravity=opts.gravity or "ce",
        fmt=out_fmt,
        quality=quality,
        info=info,
    )
    if rendered is None:
        return None
    # 未缩小且编码后体积反而变大时回退原图（如源图已是高压缩比 WebP/PNG）
    if out_fmt == base_fmt and not rendered.resized and len(rendered.data) >= len(data):
        media = MEDIA_TYPES.get(base_fmt, guess_media_type("x." + base_fmt))
        return data, media, base_fmt
    return rendered.data, MEDIA_TYPES[out_fmt], out_fmt


async def _download(bucket: str, key: str, owner_id: int | None = None) -> bytes:
    chunks: list[bytes] = []
    async for chunk in rustfs.iter_object(key, bucket=bucket, owner_id=owner_id):
        chunks.append(chunk)
    return b"".join(chunks)


async def serve_builtin(
    target: ProxyTarget,
    cfg: site_config.SiteConfig,
    accept: str,
    owner_id: int | None = None,
) -> ProxyResult:
    """内置处理器：命中内存缓存直接返回，否则下载原图处理后缓存。"""
    ckey = _cache_key(target, cfg, accept, owner_id)
    hit = _cache_get(ckey)
    if hit is not None:
        return ProxyResult(hit[0], hit[1], hit[2], "HIT")

    head = await rustfs.head_object(target.key, bucket=target.bucket, owner_id=owner_id)
    data = await _download(target.bucket, target.key, owner_id=owner_id)
    try:
        rendered = await asyncio.to_thread(_render, data, target.options, cfg, accept)
    except Exception as e:
        log.warning("图片代理处理失败，回退原图 bucket=%s key=%s error=%s", target.bucket, target.key, e)
        rendered = None
    if rendered is None:
        media = head.get("ContentType") or guess_media_type(target.key)
        return ProxyResult(data, media, "original", "MISS")
    out, media_type, fmt = rendered
    _cache_put(ckey, (out, media_type, fmt))
    return ProxyResult(out, media_type, fmt, "MISS")


def _decode_key_bytes(value: str) -> bytes:
    """imgproxy 的 key/salt 为 hex 字符串；无法按 hex 解析时回退 UTF-8 字节。"""
    try:
        return bytes.fromhex(value)
    except ValueError:
        return value.encode()


def imgproxy_signature(key: str, salt: str, path: str) -> str:
    """按 imgproxy 官方算法生成 URL 签名：base64url(HMAC-SHA256(key, salt + path))。"""
    digest = hmac.new(
        _decode_key_bytes(key), _decode_key_bytes(salt) + path.encode(), hashlib.sha256
    ).digest()
    return base64.urlsafe_b64encode(digest).decode().rstrip("=")


def build_imgproxy_url(
    target: ProxyTarget,
    cfg: site_config.SiteConfig,
    base_url: str,
    accept: str,
) -> str:
    """构造外部 imgproxy 完整请求 URL。

    原图通过本站签名的 /proxy/src 端点提供（imgproxy 无需直接访问 S3 凭据），
    处理参数按后台策略 + URL 指令转换；配置了 key/salt 时自动按 imgproxy 算法签名。
    """
    base = (cfg.proxy_imgproxy_url or "").strip().rstrip("/")
    public = (cfg.proxy_public_base_url or "").strip().rstrip("/") or base_url.rstrip("/")
    exp = int(time.time()) + 300
    sig = build_source_signature(target.bucket, target.key, exp, cfg)
    src = f"{public}/proxy/src/{target.bucket}/{target.key}?exp={exp}&sig={sig}"

    o = target.options
    width, height = _target_box(o, cfg)
    upscale = bool(o.upscale if o.upscale is not None else cfg.proxy_upscale)
    resize = o.resize if o.resize in ("fill", "force") else "fit"
    fmt = o.format or cfg.proxy_format or "auto"
    if fmt == "auto":
        out_fmt = "webp" if "image/webp" in (accept or "").lower() else None
    elif fmt == "original":
        out_fmt = None
    else:
        out_fmt = fmt

    parts: list[str] = []
    if width > 0 or height > 0:
        parts.append(f"rs:{resize}:{width}:{height}:{1 if upscale else 0}")
    if o.quality or (cfg.proxy_quality and out_fmt != "png"):
        q = max(1, min(100, int(o.quality or cfg.proxy_quality or 82)))
        parts.append(f"q:{q}")
    if out_fmt:
        parts.append("f:" + ("jpg" if out_fmt == "jpeg" else out_fmt))
    if not parts:
        parts.append("q:100")

    from urllib.parse import quote

    # imgproxy 的 plain 源地址要求百分号编码；保留 scheme 的 ":/" 便于阅读
    encoded_source = quote(src, safe=":/")
    path = "/" + "/".join(parts) + "/plain/" + encoded_source
    key = (cfg.proxy_imgproxy_key or "").strip()
    salt = (cfg.proxy_imgproxy_salt or "").strip()
    signature = imgproxy_signature(key, salt, path) if (key and salt) else "insecure"
    return f"{base}/{signature}{path}"
