"""图片处理后端：优先 pyvips（libvips），不可用时回退 Pillow。

libvips 是流式、多线程、低内存的图像处理库：JPEG 缩放走 shrink-on-load（按目标尺寸
直接在解码阶段缩小），无需像 Pillow 那样先把整张图解码进内存再缩放。本模块把
「探针 / 缩放裁剪 / 转码」统一成一套接口，供图片派生（image_service）与实时压缩
代理（proxy_service）共用。

引擎选择（环境变量 IMAGE_ENGINE）：
    auto（默认）—— 能加载 pyvips + libvips 就用 libvips，否则回退 Pillow
    pillow       —— 强制使用 Pillow
    vips         —— 强制使用 libvips（不可用时所有处理返回 None，便于排查问题）

Windows 本地运行时，libvips 动态库目录可用 VIPS_DLL_PATH 指定（目录内含
libvips-42.dll）；未指定时会自动探测 %USERPROFILE%\\.local\\vips\\bin、C:\\vips\\bin
等常见位置。Linux / 容器部署安装系统包 libvips42 即可（Dockerfile 与 CI 已内置）。
"""
from __future__ import annotations

import io
import os
from dataclasses import dataclass
from pathlib import Path

from app.config import settings
from app.utils.log import get_logger

log = get_logger("imaging")

OUTPUT_FORMATS = ("webp", "jpeg", "png", "avif")
_KNOWN_SOURCE_FORMATS = ("jpeg", "png", "webp", "avif")

_vips = None
_vips_error = ""


@dataclass
class ImageInfo:
    """图片基础信息（宽度为 EXIF 旋转后的显示尺寸）。"""

    width: int
    height: int
    format: str
    animated: bool = False
    has_alpha: bool = False


@dataclass
class RenderResult:
    data: bytes
    fmt: str
    width: int
    height: int
    resized: bool
    source_format: str


def imagequant_version() -> str:
    """返回 imagequant 引擎版本描述；未安装时返回空串。"""
    try:
        import imagequant  # noqa: F401
    except Exception:
        return ""
    try:
        from importlib.metadata import version

        return f"imagequant {version('imagequant')}"
    except Exception:
        return "imagequant"


# 调色板量化需要把整张图展开为 RGBA 像素，超过该像素数直接跳过（回退无损 PNG），
# 避免超大图一次性占用数百 MB 内存。
_QUANTIZE_MAX_PIXELS = 40_000_000


def png_palette_colors(quality: int) -> int:
    """把 1-100 的质量映射为 PNG 调色板最大颜色数（16-256）。

    libimagequant 的 max_quality 只有在图像需要大量颜色才达标时才会减少颜色数，
    很多图片表现为「质量滑块怎么调体积都不变」。这里额外用质量约束调色板上限：
    100 → 256 色，82 → 约 190 色，60 → 约 119 色，20 → 约 23 色（最低 16 色），
    让质量滑块和目标体积搜索都能稳定生效。
    """
    q = max(1, min(100, int(quality or 82)))
    return max(16, min(256, round(256 * (q / 100) ** 1.5)))


def quantize_png(
    data: bytes, quality: int = 82, *, dithering: float = 1.0, max_colors: int | None = None
) -> bytes | None:
    """用 libimagequant（pngquant 同款引擎）将图片压缩为 8 位调色板 PNG。

    相比无损 PNG 可显著减小照片类图片体积；透明通道通过调色板 alpha 保留。
    quality（1-100）同时约束调色板颜色数（见 ``png_palette_colors``）与 libimagequant
    的目标质量，越低体积越小、色带越明显。
    引擎不可用、图片过大或处理失败时返回 None，由调用方回退无损 PNG。
    """
    try:
        import imagequant
        from PIL import Image
    except Exception:
        return None
    try:
        with Image.open(io.BytesIO(data)) as opened:
            rgba = opened.convert("RGBA")
        if rgba.width * rgba.height > _QUANTIZE_MAX_PIXELS:
            log.debug("图片像素数过大，跳过 imagequant 量化：%sx%s", rgba.width, rgba.height)
            return None
        q = max(1, min(100, int(quality or 82)))
        colors = png_palette_colors(q) if max_colors is None else int(max_colors)
        pixels, palette = imagequant.quantize_raw_rgba_bytes(
            rgba.tobytes(),
            rgba.width,
            rgba.height,
            dithering_level=max(0.0, min(1.0, float(dithering))),
            max_colors=max(2, min(256, colors)),
            min_quality=0,
            max_quality=q,
        )
        out = Image.frombytes("P", rgba.size, pixels)
        if rgba.getextrema()[3][0] == 255:
            # 完全不透明时不写 tRNS（imagequant 调色板会用 (0,0,0,0) 填充未使用槽位，
            # 不能按 alpha 值判断是否透明），避免部分查看器把调色板当作带透明处理
            out.putpalette([c for i, c in enumerate(palette) if i % 4 != 3])
        else:
            out.putpalette(palette, rawmode="RGBA")
        buf = io.BytesIO()
        buf.name = "imagequant.png"
        out.save(buf, "PNG", optimize=True)
        return buf.getvalue()
    except Exception as e:  # noqa: BLE001 - 量化失败由调用方回退无损 PNG
        log.debug("imagequant 量化失败，回退无损 PNG：%s", e)
        return None


def _find_vips_dirs() -> list[str]:
    """按优先级列出候选 libvips 动态库目录。"""
    dirs: list[str] = []
    configured = (
        getattr(settings, "VIPS_DLL_PATH", "") or os.environ.get("VIPS_DLL_PATH") or ""
    ).strip()
    if configured:
        p = Path(configured)
        dirs.extend([str(p), str(p / "bin")])
    if os.name == "nt":
        home = Path.home()
        dirs.extend(
            [
                str(home / ".local" / "vips" / "bin"),
                r"C:\vips\bin",
                r"C:\Program Files\vips\bin",
                r"C:\Program Files (x86)\vips\bin",
            ]
        )
    return dirs


def _prepare_vips() -> None:
    """尝试加载 pyvips + libvips；失败只记录原因，由调用方回退 Pillow。"""
    global _vips, _vips_error
    engine = (getattr(settings, "IMAGE_ENGINE", "auto") or "auto").strip().lower()
    if engine == "pillow":
        _vips_error = "IMAGE_ENGINE=pillow"
        return
    if os.name == "nt":
        for d in _find_vips_dirs():
            path = Path(d)
            if not path.is_dir() or not any(path.glob("libvips-*.dll")):
                continue
            # Windows 下 cffi 按 PATH 查找 libvips-42.dll；依赖库需要 add_dll_directory
            os.environ["PATH"] = d + os.pathsep + os.environ.get("PATH", "")
            try:
                os.add_dll_directory(d)
            except (AttributeError, OSError):
                pass
    try:
        import pyvips  # type: ignore

        pyvips.version(0)  # 触发确认 libvips 真正加载成功
        _vips = pyvips
    except Exception as e:  # noqa: BLE001 - 任何加载失败都回退，不影响主流程
        _vips = None
        _vips_error = str(e)
        if engine == "vips":
            log.error("IMAGE_ENGINE=vips 但 libvips 加载失败：%s", e)
        else:
            log.info("pyvips/libvips 未启用（%s），图片处理使用 Pillow", _short_error(e))


def _short_error(e: Exception) -> str:
    text = str(e).strip().splitlines()[-1] if str(e).strip() else type(e).__name__
    return text[:120]


_prepare_vips()


def is_vips() -> bool:
    return _vips is not None


def engine_name() -> str:
    return "pyvips" if is_vips() else "pillow"


def engine_info() -> str:
    """展示用引擎描述，写入设置接口与启动日志。"""
    if is_vips():
        try:
            return (
                f"pyvips {_vips.__version__} "
                f"(libvips {_vips.version(0)}.{_vips.version(1)}.{_vips.version(2)})"
            )
        except Exception:
            return "pyvips"
    return "pillow (fallback)"


def sniff_format(data: bytes) -> str:
    """按文件头识别图片格式，返回 jpeg / png / webp / gif / bmp / tiff / svg 或空串。"""
    head = data[:16]
    if head.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    # AVIF：ISO BMFF 容器，[4:8] 为 ftyp，[8:12] 为 avif / avis（动态 AVIF）
    if head[4:8] == b"ftyp" and head[8:12] in (b"avif", b"avis"):
        return "avif"
    # HEIC / HEIF（iPhone 默认格式）：ISO BMFF 容器，品牌位 heic/heix/hevc/hevx/mif1/msf1
    if head[4:8] == b"ftyp" and head[8:12] in (b"heic", b"heix", b"hevc", b"hevx", b"mif1", b"msf1"):
        return "heic"
    if head[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if head[:2] == b"BM":
        return "bmp"
    if head[:4] in (b"II*\x00", b"MM\x00*"):
        return "tiff"
    if head[:1] == b"<":
        return "svg"
    return ""


def probe(data: bytes) -> ImageInfo | None:
    """读取图片基础信息；无法解析时返回 None。"""
    if is_vips():
        return _probe_vips(data)
    return _probe_pillow(data)


def _probe_vips(data: bytes) -> ImageInfo | None:
    try:
        img = _vips.Image.new_from_buffer(data, "")
    except Exception:
        return None
    try:
        img = img.autorot()
    except Exception:
        pass
    return ImageInfo(
        width=int(img.width),
        height=int(img.height),
        format=sniff_format(data),
        animated=_vips_pages(img) > 1,
        has_alpha=bool(img.hasalpha()),
    )


def _probe_pillow(data: bytes) -> ImageInfo | None:
    from PIL import Image

    try:
        with Image.open(io.BytesIO(data)) as im:
            w, h = im.size
            try:
                orientation = im.getexif().get(274)
            except Exception:
                orientation = None
            if orientation in (5, 6, 7, 8):
                w, h = h, w
            has_alpha = im.mode in ("RGBA", "LA", "PA") or (
                im.mode == "P" and "transparency" in im.info
            )
            return ImageInfo(
                width=w,
                height=h,
                format=sniff_format(data) or (im.format or "").lower(),
                animated=bool(getattr(im, "is_animated", False)),
                has_alpha=has_alpha,
            )
    except Exception:
        return None


def _vips_pages(img) -> int:
    try:
        if img.get_typeof("n-pages"):
            return int(img.get("n-pages") or 1)
    except Exception:
        pass
    return 1


def _normalize_format(fmt: str | None, source_fmt: str) -> str:
    f = (fmt or "").strip().lower()
    if f in ("", "auto", "original", "orig"):
        return source_fmt if source_fmt in _KNOWN_SOURCE_FORMATS else "png"
    if f == "jpg":
        return "jpeg"
    if f in OUTPUT_FORMATS:
        return f
    raise ValueError(f"unsupported output format: {fmt}")


def _vips_crop_mode(gravity: str) -> str | None:
    """libvips thumbnail 的 crop 只支持 centre / attention / entropy；具体方位返回 None 走手工裁剪。"""
    g = (gravity or "ce").strip().lower()
    if g in ("", "ce", "c", "centre", "center"):
        return "centre"
    if g in ("smart", "sm", "fp", "attention"):
        return "attention"
    if g in ("entropy", "ent"):
        return "entropy"
    return None


def _crop_offsets(nw: int, nh: int, cw: int, ch: int, gravity: str) -> tuple[int, int]:
    """fill 裁剪时按 gravity（imgproxy 风格：ce/no/so/ea/we 及四角）计算左上角偏移。"""
    g = (gravity or "ce").strip().lower()
    gx, gy = {
        "no": (1, 0),
        "north": (1, 0),
        "so": (1, 2),
        "south": (1, 2),
        "ea": (2, 1),
        "east": (2, 1),
        "we": (0, 1),
        "west": (0, 1),
        "nowe": (0, 0),
        "noea": (2, 0),
        "sowe": (0, 2),
        "soea": (2, 2),
    }.get(g, (1, 1))
    left = 0 if gx == 0 else ((nw - cw) // 2 if gx == 1 else nw - cw)
    top = 0 if gy == 0 else ((nh - ch) // 2 if gy == 1 else nh - ch)
    return max(0, left), max(0, top)


def render(
    data: bytes,
    *,
    width: int = 0,
    height: int = 0,
    resize: str = "fit",
    allow_upscale: bool = False,
    gravity: str = "ce",
    fmt: str | None = None,
    quality: int = 82,
    info: ImageInfo | None = None,
    first_frame: bool = False,
) -> RenderResult | None:
    """缩放 / 裁剪 / 转码一张图片。

    width / height 为目标框（0 表示该方向不限制）；resize 支持：

    - fit：等比缩放到框内（默认）
    - fill：铺满目标框后按 gravity 裁剪（宽高都需给出，否则退化为 fit）
    - force：拉伸到精确尺寸

    fmt 为 None 时保持源格式（jpeg / png / webp 之外统一输出 png）；动图
    （GIF / 动态 WebP）默认返回 None，传入 ``first_frame=True`` 时仅解码第一帧
    生成静态派生图；无法解析的数据返回 None。
    """
    source_fmt = sniff_format(data)
    out_fmt = _normalize_format(fmt, source_fmt)
    params = dict(
        width=max(0, int(width or 0)),
        height=max(0, int(height or 0)),
        resize=resize or "fit",
        allow_upscale=bool(allow_upscale),
        gravity=(gravity or "ce").strip().lower(),
        fmt=out_fmt,
        quality=max(1, min(100, int(quality or 82))),
        info=info,
        source_fmt=source_fmt,
        first_frame=bool(first_frame),
    )
    if is_vips():
        return _render_vips(data, **params)
    return _render_pillow(data, **params)


def _render_vips(
    data: bytes,
    *,
    width: int,
    height: int,
    resize: str,
    allow_upscale: bool,
    gravity: str,
    fmt: str,
    quality: int,
    info: ImageInfo | None,
    source_fmt: str,
    first_frame: bool = False,
) -> RenderResult | None:
    vips = _vips
    if info is None:
        info = _probe_vips(data)
    if info is None or (info.animated and not first_frame):
        return None
    # 动图取首帧：加载时只解码第一页（n=1），避免把全部帧纵向拼接后一起缩放
    first = bool(info.animated and first_frame)

    w, h = width, height
    if resize not in ("fit", "fill", "force"):
        resize = "fit"
    if resize == "fill" and (w <= 0 or h <= 0):
        resize = "fit"

    crop_mode = _vips_crop_mode(gravity)
    use_thumb = (resize == "fit" or (resize == "fill" and crop_mode is not None)) and not first

    try:
        if use_thumb and (w > 0 or h > 0):
            # thumbnail_buffer 走 shrink-on-load，并在内部按 EXIF 自动旋转
            if resize == "fill":
                img = vips.Image.thumbnail_buffer(
                    data,
                    w,
                    height=h,
                    size="both" if allow_upscale else "down",
                    crop=crop_mode,
                )
            else:
                kwargs: dict = {"size": "both" if allow_upscale else "down"}
                if h > 0:
                    kwargs["height"] = h
                img = vips.Image.thumbnail_buffer(data, w if w > 0 else 10_000_000, **kwargs)
        else:
            img = vips.Image.new_from_buffer(data, "n=1" if first else "")
            img = img.autorot()
            sw, sh = int(img.width), int(img.height)
            if resize == "force" and (w > 0 or h > 0):
                tw = w if w > 0 else sw
                th = h if h > 0 else sh
                if not allow_upscale:
                    tw, th = min(tw, sw), min(th, sh)
                tw, th = max(1, tw), max(1, th)
                if (tw, th) != (sw, sh):
                    img = img.resize(tw / sw, vscale=th / sh)
            elif resize == "fill" and w > 0 and h > 0:
                scale = max(w / sw, h / sh)
                if not allow_upscale:
                    scale = min(scale, 1.0)
                if scale != 1.0:
                    img = img.resize(scale)
                nw, nh = int(img.width), int(img.height)
                cw, ch = min(w, nw), min(h, nh)
                left, top = _crop_offsets(nw, nh, cw, ch, gravity)
                if (cw, ch) != (nw, nh) or left or top:
                    img = img.crop(left, top, cw, ch)
            elif w > 0 or h > 0:
                scales = []
                if w > 0:
                    scales.append(w / sw)
                if h > 0:
                    scales.append(h / sh)
                scale = min(scales)
                if not allow_upscale:
                    scale = min(scale, 1.0)
                if scale != 1.0:
                    img = img.resize(scale)

        if fmt == "jpeg" and img.hasalpha():
            img = img.flatten(background=[255.0, 255.0, 255.0])
        if img.format == "ushort":
            img = (img / 257.0).cast("uchar")
        elif img.format != "uchar":
            img = img.cast("uchar")
        if img.interpretation != "srgb":
            img = img.colourspace("srgb")

        if fmt == "webp":
            out = img.write_to_buffer(f".webp[Q={quality},strip,effort=4]")
        elif fmt == "jpeg":
            out = img.write_to_buffer(f".jpg[Q={quality},optimize_coding,strip,interlace]")
        elif fmt == "avif":
            out = img.write_to_buffer(f".avif[Q={quality},strip,effort=4]")
        else:
            out = img.write_to_buffer(".png[compression=6,strip]")
    except Exception as e:  # noqa: BLE001 - 处理失败交由调用方回退原图
        log.debug("pyvips 处理失败：%s", e)
        return None

    ow, oh = int(img.width), int(img.height)
    return RenderResult(
        data=out,
        fmt=fmt,
        width=ow,
        height=oh,
        resized=(ow, oh) != (info.width, info.height),
        source_format=source_fmt,
    )


def _render_pillow(
    data: bytes,
    *,
    width: int,
    height: int,
    resize: str,
    allow_upscale: bool,
    gravity: str,
    fmt: str,
    quality: int,
    info: ImageInfo | None,
    source_fmt: str,
    first_frame: bool = False,
) -> RenderResult | None:
    from PIL import Image, ImageOps

    try:
        opened = Image.open(io.BytesIO(data))
    except Exception:
        return None
    with opened as raw_im:
        if getattr(raw_im, "is_animated", False) and not first_frame:
            return None
        im = ImageOps.exif_transpose(raw_im)
        if im.mode in ("P", "LA"):
            im = im.convert("RGBA")
        elif im.mode not in ("RGB", "RGBA"):
            im = im.convert("RGB")
        sw, sh = im.size

        w, h = width, height
        if resize not in ("fit", "fill", "force"):
            resize = "fit"
        if resize == "fill" and (w <= 0 or h <= 0):
            resize = "fit"

        out = im
        if resize == "force" and (w > 0 or h > 0):
            tw = w if w > 0 else sw
            th = h if h > 0 else sh
            if not allow_upscale:
                tw, th = min(tw, sw), min(th, sh)
            tw, th = max(1, tw), max(1, th)
            if (tw, th) != (sw, sh):
                out = im.resize((tw, th), Image.LANCZOS)
        elif resize == "fill" and w > 0 and h > 0:
            scale = max(w / sw, h / sh)
            if not allow_upscale:
                scale = min(scale, 1.0)
            nw, nh = max(1, round(sw * scale)), max(1, round(sh * scale))
            scaled = im.resize((nw, nh), Image.LANCZOS) if (nw, nh) != (sw, sh) else im
            cw, ch = min(w, nw), min(h, nh)
            left, top = _crop_offsets(nw, nh, cw, ch, gravity)
            out = scaled.crop((left, top, left + cw, top + ch))
        elif w > 0 or h > 0:
            scales = []
            if w > 0:
                scales.append(w / sw)
            if h > 0:
                scales.append(h / sh)
            scale = min(scales)
            if not allow_upscale:
                scale = min(scale, 1.0)
            tw, th = max(1, round(sw * scale)), max(1, round(sh * scale))
            if (tw, th) != (sw, sh):
                out = im.resize((tw, th), Image.LANCZOS)

        if fmt == "jpeg" and out.mode == "RGBA":
            bg = Image.new("RGB", out.size, (255, 255, 255))
            bg.paste(out, mask=out.split()[-1])
            out = bg
        elif out.mode not in ("RGB", "RGBA"):
            out = out.convert("RGB")

        buf = io.BytesIO()
        if fmt == "webp":
            out.save(buf, "WEBP", quality=quality, method=4)
        elif fmt == "jpeg":
            out.save(buf, "JPEG", quality=quality, optimize=True, progressive=True)
        elif fmt == "avif":
            out.save(buf, "AVIF", quality=quality)
        else:
            out.save(buf, "PNG", optimize=True)
        payload = buf.getvalue()

    ow, oh = out.size
    return RenderResult(
        data=payload,
        fmt=fmt,
        width=ow,
        height=oh,
        resized=(ow, oh) != (info.width, info.height) if info is not None else (ow, oh) != (sw, sh),
        source_format=source_fmt,
    )
