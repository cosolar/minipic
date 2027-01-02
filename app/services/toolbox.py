"""图片工坊：在线压缩、格式转换、尺寸调整（无状态处理，不落库、不访问存储）。

基于 ``imaging``（pyvips / Pillow）完成单张图片的重编码，供前端「图片工坊」
页面调用。设计要点：

- 与图床业务解耦：只接收字节、返回字节，不依赖数据库和 S3；
- 保持容器语义：动图（GIF / 动态 WebP / 动态 AVIF）与 SVG 原样返回，避免破坏动画；
- 保底策略：同格式且未缩放时，如果重编码反而更大，则返回原图（``reason=no_gain``）；
- 目标大小：对 JPEG / WebP / AVIF / PNG（imagequant）二分搜索质量，尽量贴近但不超过目标体积；
- PNG 输出使用 imagequant（pngquant 同款调色板量化引擎）压缩，保留透明通道，引擎不可用时回退无损 PNG。
"""
from __future__ import annotations

from dataclasses import dataclass

from app.config import settings
from app.services import imaging

# 可指定的输出格式；auto 表示保持源格式（非 jpeg/png/webp/avif 的源格式统一转 png）
TARGET_FORMATS = ("auto", "webp", "jpeg", "png", "avif")

FORMAT_META: dict[str, dict] = {
    "webp": {"label": "WebP", "mime": "image/webp", "ext": "webp", "lossy": True, "target_size": True},
    "jpeg": {"label": "JPEG", "mime": "image/jpeg", "ext": "jpg", "lossy": True, "target_size": True},
    "avif": {"label": "AVIF", "mime": "image/avif", "ext": "avif", "lossy": True, "target_size": True},
    "png": {"label": "PNG", "mime": "image/png", "ext": "png", "lossy": True, "target_size": True},
}

# 只读源格式的嗅探结果 → (扩展名, MIME)，用于原样返回时给出正确的文件名与类型
_SOURCE_META: dict[str, tuple[str, str]] = {
    "jpeg": ("jpg", "image/jpeg"),
    "png": ("png", "image/png"),
    "webp": ("webp", "image/webp"),
    "avif": ("avif", "image/avif"),
    "gif": ("gif", "image/gif"),
    "svg": ("svg", "image/svg+xml"),
    "bmp": ("bmp", "image/bmp"),
    "tiff": ("tiff", "image/tiff"),
    "heic": ("heic", "image/heic"),
}

RESIZE_MODES = ("fit", "fill", "force")
QUALITY_MIN, QUALITY_MAX = 1, 100
TARGET_KB_MIN, TARGET_KB_MAX = 1, 10240  # 目标体积上限 10MB
MAX_DIMENSION = 12000  # 单边像素上限，避免请求超大画布

# 目标大小二分搜索：低于该质量一般已不可用，作为搜索下界
_TARGET_QUALITY_FLOOR = 5


class ToolError(ValueError):
    """输入不合法（非图片、尺寸越界等），路由层转换为 400。"""


@dataclass
class ToolResult:
    data: bytes
    fmt: str
    mime: str
    ext: str
    width: int
    height: int
    original_format: str
    original_width: int
    original_height: int
    original_size: int
    quality: int
    passthrough: bool
    reason: str  # ok / no_gain / animated / vector / unsupported / target_missed


def max_file_bytes() -> tuple[int, int]:
    mb = max(1, int(settings.TOOL_MAX_FILE_MB or 50))
    return mb * 1024 * 1024, mb


def capabilities() -> dict:
    """前端初始化所需的引擎信息与能力边界。"""
    return {
        "engine": imaging.engine_info(),
        "engine_key": imaging.engine_name(),
        "png_quantizer": imaging.imagequant_version(),
        "formats": [
            {"key": "auto", "label": "保持原格式", "mime": "", "ext": "", "lossy": True, "target_size": True},
            *[{"key": k, **v} for k, v in FORMAT_META.items()],
        ],
        "resize_modes": list(RESIZE_MODES),
        "quality": {"min": QUALITY_MIN, "max": QUALITY_MAX, "default": 82},
        "target_kb": {"min": TARGET_KB_MIN, "max": TARGET_KB_MAX},
        "max_dimension": MAX_DIMENSION,
        "max_file_mb": max_file_bytes()[1],
        "passthrough": ["animated_gif", "animated_webp", "animated_avif", "svg"],
    }


def _source_filename_ext(fmt: str) -> tuple[str, str]:
    ext, mime = _SOURCE_META.get(fmt, ("bin", "application/octet-stream"))
    return ext, mime


def process(
    data: bytes,
    *,
    fmt: str = "auto",
    quality: int = 82,
    max_width: int = 0,
    max_height: int = 0,
    resize: str = "fit",
    allow_upscale: bool = False,
    target_kb: int = 0,
    gravity: str = "ce",
) -> ToolResult:
    """处理单张图片；输入非法时抛出 ToolError。"""
    if not data:
        raise ToolError("文件内容为空")

    source_fmt = imaging.sniff_format(data)
    orig_size = len(data)

    # SVG 为矢量图，不参与像素压缩；直接原样返回
    if source_fmt == "svg":
        ext, mime = _source_filename_ext("svg")
        return ToolResult(
            data=data, fmt="svg", mime=mime, ext=ext,
            width=0, height=0, original_format="svg", original_width=0, original_height=0,
            original_size=orig_size, quality=0, passthrough=True, reason="vector",
        )

    info = imaging.probe(data)
    if info is None:
        raise ToolError("无法解析该图片，可能已损坏或格式不受支持")

    # 动图：保留原始帧与动画，原样返回
    if info.animated:
        ext, mime = _source_filename_ext(source_fmt)
        return ToolResult(
            data=data, fmt=source_fmt or "gif", mime=mime, ext=ext,
            width=info.width, height=info.height,
            original_format=source_fmt, original_width=info.width, original_height=info.height,
            original_size=orig_size, quality=0, passthrough=True, reason="animated",
        )

    fmt_key = (fmt or "auto").strip().lower()
    if fmt_key == "jpg":
        fmt_key = "jpeg"
    if fmt_key not in TARGET_FORMATS:
        raise ToolError(f"不支持的输出格式：{fmt}")
    target = (
        (source_fmt if source_fmt in FORMAT_META else "png")
        if fmt_key == "auto"
        else fmt_key
    )
    meta = FORMAT_META[target]

    width = _clamp_dim(max_width)
    height = _clamp_dim(max_height)
    mode = (resize or "fit").strip().lower()
    if mode not in RESIZE_MODES:
        mode = "fit"
    if mode == "fill" and (width <= 0 or height <= 0):
        mode = "fit"  # 缺少一边尺寸时裁剪无意义，退化为等比缩放

    q = max(QUALITY_MIN, min(QUALITY_MAX, int(quality or 82)))
    target_bytes = 0
    if target_kb and target_kb > 0 and meta["target_size"]:
        kb = max(TARGET_KB_MIN, min(TARGET_KB_MAX, int(target_kb)))
        target_bytes = kb * 1024

    def encode(quality_value: int):
        rendered = imaging.render(
            data,
            width=width,
            height=height,
            resize=mode,
            allow_upscale=allow_upscale,
            gravity=gravity,
            fmt=target,
            quality=quality_value,
            info=info,
        )
        if rendered is not None and target == "png":
            # PNG 输出走 imagequant（pngquant 同款引擎）调色板压缩：
            # 先由 libvips/Pillow 完成缩放裁剪（保持透明与 EXIF 方向），再量化为 8 位索引色。
            quantized = imaging.quantize_png(rendered.data, quality=quality_value)
            if quantized is not None:
                rendered.data = quantized
        return rendered

    reason = "ok"
    chosen = None
    chosen_q = q

    if target_bytes:
        chosen, chosen_q, hit = _search_quality(encode, target_bytes)
        if not hit:
            reason = "target_missed"
    else:
        chosen = encode(q)

    if chosen is None:
        # 引擎明确无法处理（例如动态图漏判 / 特殊色彩空间失败）：原样返回
        ext, mime = _source_filename_ext(source_fmt)
        return ToolResult(
            data=data, fmt=source_fmt or "bin", mime=mime, ext=ext,
            width=info.width, height=info.height,
            original_format=source_fmt, original_width=info.width, original_height=info.height,
            original_size=orig_size, quality=0, passthrough=True, reason="unsupported",
        )

    # 同格式、未缩放、无目标体积要求（或原图已满足目标）时，重编码更大则保留原图
    same_format = target == source_fmt
    resized = (chosen.width, chosen.height) != (info.width, info.height)
    original_satisfies_target = not target_bytes or orig_size <= target_bytes
    if (
        same_format
        and not resized
        and reason == "ok"
        and len(chosen.data) >= orig_size
        and original_satisfies_target
    ):
        ext, mime = _source_filename_ext(source_fmt)
        return ToolResult(
            data=data, fmt=source_fmt, mime=mime, ext=ext,
            width=info.width, height=info.height,
            original_format=source_fmt, original_width=info.width, original_height=info.height,
            original_size=orig_size, quality=0, passthrough=True, reason="no_gain",
        )

    return ToolResult(
        data=chosen.data,
        fmt=target,
        mime=meta["mime"],
        ext=meta["ext"],
        width=chosen.width,
        height=chosen.height,
        original_format=source_fmt,
        original_width=info.width,
        original_height=info.height,
        original_size=orig_size,
        quality=chosen_q if meta["lossy"] and not (target == "png" and not imaging.imagequant_version()) else 0,
        passthrough=False,
        reason=reason,
    )


def _clamp_dim(value: int) -> int:
    try:
        v = int(value or 0)
    except (TypeError, ValueError):
        return 0
    if v <= 0:
        return 0
    return min(v, MAX_DIMENSION)


def _search_quality(encode, target_bytes: int):
    """二分搜索能落入目标体积的最高质量（尽量高质量且不超目标）。"""
    high_q = 95  # 目标体积模式下只看体积上限，从高质量起搜
    res = encode(high_q)
    if res is None:
        return None, high_q, False
    if len(res.data) <= target_bytes:
        return res, high_q, True

    best = None
    best_q = 0
    low, high = _TARGET_QUALITY_FLOOR, high_q - 1
    while low <= high:
        mid = (low + high) // 2
        candidate = encode(mid)
        if candidate is None:
            break
        if len(candidate.data) <= target_bytes:
            best, best_q = candidate, mid
            low = mid + 1
        else:
            high = mid - 1

    if best is not None:
        return best, best_q, True

    # 最低质量仍超过目标：返回最低质量结果，由前端提示“未达到目标体积”
    lowest = encode(_TARGET_QUALITY_FLOOR)
    if lowest is not None:
        return lowest, _TARGET_QUALITY_FLOOR, False
    return res, high_q, False


def result_headers(result: ToolResult) -> dict[str, str]:
    """把处理结果元信息编码为响应头（值全部为 ASCII）。"""
    headers = {
        "X-Tool-Engine": imaging.engine_info(),
        "X-Tool-Format": result.fmt,
        "X-Tool-Ext": result.ext,
        "X-Tool-Width": str(result.width),
        "X-Tool-Height": str(result.height),
        "X-Tool-Original-Format": result.original_format or "unknown",
        "X-Tool-Original-Width": str(result.original_width),
        "X-Tool-Original-Height": str(result.original_height),
        "X-Tool-Original-Size": str(result.original_size),
        "X-Tool-Size": str(len(result.data)),
        "X-Tool-Quality": str(result.quality),
        "X-Tool-Passthrough": "1" if result.passthrough else "0",
        "X-Tool-Reason": result.reason,
    }
    return headers


__all__ = [
    "FORMAT_META",
    "MAX_DIMENSION",
    "TARGET_FORMATS",
    "ToolError",
    "ToolResult",
    "capabilities",
    "max_file_bytes",
    "process",
    "result_headers",
]
