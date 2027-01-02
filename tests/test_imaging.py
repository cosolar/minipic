"""图片处理后端（imaging）测试：探针、格式识别、缩放/裁剪/转码与回退路径。"""
import io

import pytest
from PIL import Image

from app.services import imaging


def _png(width=400, height=200, mode="RGB", color=(30, 120, 200)) -> bytes:
    buf = io.BytesIO()
    Image.new(mode, (width, height), color).save(buf, "PNG")
    return buf.getvalue()


def _jpeg(width=400, height=200, color=(30, 120, 200), exif_orientation=None) -> bytes:
    buf = io.BytesIO()
    im = Image.new("RGB", (width, height), color)
    if exif_orientation:
        exif = im.getexif()
        exif[274] = exif_orientation
        im.save(buf, "JPEG", exif=exif)
    else:
        im.save(buf, "JPEG")
    return buf.getvalue()


def test_engine_info_reports_backend():
    info = imaging.engine_info()
    assert info
    assert imaging.engine_name() in ("pyvips", "pillow")
    if imaging.is_vips():
        assert info.startswith("pyvips")
    else:
        assert "pillow" in info


def test_sniff_format():
    assert imaging.sniff_format(_png()) == "png"
    assert imaging.sniff_format(_jpeg()) == "jpeg"
    gif_buf = io.BytesIO()
    Image.new("RGB", (10, 10)).save(gif_buf, "GIF")
    assert imaging.sniff_format(gif_buf.getvalue()) == "gif"
    webp_buf = io.BytesIO()
    Image.new("RGB", (10, 10)).save(webp_buf, "WEBP")
    assert imaging.sniff_format(webp_buf.getvalue()) == "webp"
    assert imaging.sniff_format(b"not an image") == ""


def test_probe_reports_dims_and_format():
    info = imaging.probe(_png(320, 180))
    assert info is not None
    assert (info.width, info.height, info.format) == (320, 180, "png")
    assert info.animated is False and info.has_alpha is False
    rgba = imaging.probe(_png(40, 30, mode="RGBA", color=(0, 0, 0, 0)))
    assert rgba is not None and rgba.has_alpha is True
    assert imaging.probe(b"\x00\x01broken") is None


def test_probe_exif_orientation_swaps_dims():
    info = imaging.probe(_jpeg(400, 200, exif_orientation=6))
    assert info is not None
    # 方向 6（旋转 90°）后显示尺寸应为 200x400
    assert (info.width, info.height) == (200, 400)


def test_probe_detects_animated_gif():
    frames = [Image.new("RGB", (40, 40), (i * 40 % 255, 0, 0)) for i in range(3)]
    buf = io.BytesIO()
    frames[0].save(buf, format="GIF", save_all=True, append_images=frames[1:], duration=100, loop=0)
    info = imaging.probe(buf.getvalue())
    assert info is not None and info.animated is True


def test_render_fit_downscale_and_webp():
    res = imaging.render(_png(400, 200), width=100, fmt="webp", quality=80)
    assert res is not None
    assert (res.fmt, res.width, res.height) == ("webp", 100, 50)
    assert res.resized is True and res.source_format == "png"
    assert res.data[:4] == b"RIFF" and res.data[8:12] == b"WEBP"


def test_render_fit_no_upscale_by_default():
    data = _png(100, 50)
    res = imaging.render(data, width=1000, fmt="webp")
    assert res is not None and (res.width, res.height) == (100, 50)
    assert res.resized is False
    up = imaging.render(data, width=1000, fmt="webp", allow_upscale=True)
    assert up is not None and (up.width, up.height) == (1000, 500)


def test_render_fill_crop_center_and_gravity():
    # 左半红、右半蓝，fill 裁剪到 100x100 后按 gravity 保留不同侧
    im = Image.new("RGB", (400, 200), (220, 30, 30))
    im.paste(Image.new("RGB", (200, 200), (30, 30, 220)), (200, 0))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    data = buf.getvalue()

    center = imaging.render(data, width=100, height=100, resize="fill", fmt="png")
    assert center is not None and (center.width, center.height) == (100, 100)

    left = imaging.render(data, width=100, height=100, resize="fill", gravity="we", fmt="png")
    right = imaging.render(data, width=100, height=100, resize="fill", gravity="ea", fmt="png")
    assert left is not None and right is not None
    with Image.open(io.BytesIO(left.data)) as im_l, Image.open(io.BytesIO(right.data)) as im_r:
        px_l = im_l.convert("RGB").getpixel((50, 50))
        px_r = im_r.convert("RGB").getpixel((50, 50))
    assert px_l[0] > px_l[2]  # 左侧保留红色区域
    assert px_r[2] > px_r[0]  # 右侧保留蓝色区域


def test_render_force_exact_size():
    res = imaging.render(_png(400, 200), width=100, height=100, resize="force", fmt="jpeg")
    assert res is not None and (res.width, res.height, res.fmt) == (100, 100, "jpeg")
    assert res.data[:3] == b"\xff\xd8\xff"


def test_render_rgba_to_jpeg_flattens_white():
    res = imaging.render(_png(60, 60, mode="RGBA", color=(0, 0, 0, 0)), fmt="jpeg")
    assert res is not None and res.fmt == "jpeg"
    with Image.open(io.BytesIO(res.data)) as im:
        assert im.mode == "RGB"
        assert all(c > 240 for c in im.getpixel((10, 10))[:3])


def test_render_keeps_source_format_when_fmt_none():
    png = imaging.render(_png(120, 80), width=60)
    assert png is not None and png.fmt == "png" and png.data[:8] == b"\x89PNG\r\n\x1a\n"
    jpg = imaging.render(_jpeg(120, 80), width=60)
    assert jpg is not None and jpg.fmt == "jpeg" and jpg.data[:3] == b"\xff\xd8\xff"


def test_render_animated_gif_and_invalid_data_return_none():
    frames = [Image.new("RGB", (20, 20), (i * 40, 0, 0)) for i in range(3)]
    buf = io.BytesIO()
    frames[0].save(buf, format="GIF", save_all=True, append_images=frames[1:], duration=100)
    assert imaging.render(buf.getvalue(), width=10, fmt="webp") is None
    assert imaging.render(b"not-image", width=10, fmt="webp") is None


def test_render_rejects_unknown_output_format():
    with pytest.raises(ValueError):
        imaging.render(_png(40, 40), fmt="bmp")


def test_render_avif_output():
    res = imaging.render(_png(120, 80), fmt="avif", quality=60)
    assert res is not None and res.fmt == "avif"
    assert res.data[4:8] == b"ftyp" and res.data[8:12] in (b"avif", b"avis")
    assert imaging.sniff_format(res.data) == "avif"


# ---------- Pillow 回退路径（直接调用内部实现，覆盖 libvips 不可用场景） ----------


def test_pillow_fallback_probe_and_render():
    data = _png(400, 200)
    info = imaging._probe_pillow(data)
    assert info is not None and (info.width, info.height, info.format) == (400, 200, "png")
    res = imaging._render_pillow(
        data,
        width=100,
        height=0,
        resize="fit",
        allow_upscale=False,
        gravity="ce",
        fmt="webp",
        quality=80,
        info=info,
        source_fmt="png",
    )
    assert res is not None and (res.fmt, res.width, res.height) == ("webp", 100, 50)
    assert res.data[:4] == b"RIFF"

    gif_buf = io.BytesIO()
    frames = [Image.new("RGB", (20, 20), (i * 40, 0, 0)) for i in range(3)]
    frames[0].save(gif_buf, format="GIF", save_all=True, append_images=frames[1:], duration=100)
    assert imaging._probe_pillow(gif_buf.getvalue()).animated is True
    assert (
        imaging._render_pillow(
            gif_buf.getvalue(),
            width=10,
            height=0,
            resize="fit",
            allow_upscale=False,
            gravity="ce",
            fmt="webp",
            quality=80,
            info=None,
            source_fmt="gif",
        )
        is None
    )
