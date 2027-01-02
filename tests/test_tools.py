"""图片工坊测试：压缩 / 转格式 / 缩放 / 目标体积 / 原样透传。"""
import io
import random

import pytest
from httpx import ASGITransport, AsyncClient
from PIL import Image

from app.services import toolbox


def _png(width=400, height=200, mode="RGB", color=(30, 120, 200)) -> bytes:
    buf = io.BytesIO()
    Image.new(mode, (width, height), color).save(buf, "PNG")
    return buf.getvalue()


def _noisy_jpeg(width=1200, height=800, quality=95) -> bytes:
    im = Image.new("RGB", (width, height))
    px = im.load()
    for y in range(height):
        for x in range(width):
            px[x, y] = ((x * 7 + y * 3) % 256, (x * 5 + y * 11) % 256, (x + y * 13) % 256)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=quality)
    return buf.getvalue()


def _animated_gif() -> bytes:
    frames = [Image.new("RGB", (40, 40), (i * 60, 20, 20)) for i in range(3)]
    buf = io.BytesIO()
    frames[0].save(buf, format="GIF", save_all=True, append_images=frames[1:], duration=100, loop=0)
    return buf.getvalue()


@pytest.fixture()
async def client():
    import os

    if os.path.exists("./.pytest_test.db"):
        os.remove("./.pytest_test.db")

    from app.db.base import engine
    from app.main import app

    await engine.dispose()
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as c:
            yield c
    await engine.dispose()


async def _login(client: AsyncClient) -> dict:
    resp = await client.post(
        "/api/auth/login", data={"username": "admin", "password": "pytest-admin-pw"}
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


# ---------- 服务层 ----------


def test_engine_and_capabilities():
    caps = toolbox.capabilities()
    assert caps["engine"]
    keys = [f["key"] for f in caps["formats"]]
    assert keys == ["auto", "webp", "jpeg", "avif", "png"]
    assert caps["max_file_mb"] >= 1
    assert caps["quality"]["default"] == 82


def test_process_to_webp_with_width_limit():
    res = toolbox.process(_png(400, 200), fmt="webp", quality=70, max_width=200)
    assert (res.fmt, res.ext, res.mime) == ("webp", "webp", "image/webp")
    assert (res.width, res.height) == (200, 100)
    assert res.original_width == 400 and res.original_height == 200
    assert res.data[:4] == b"RIFF" and res.data[8:12] == b"WEBP"
    assert res.passthrough is False and res.reason == "ok"


def test_process_avif_and_png_keep_alpha():
    res = toolbox.process(_png(120, 80, mode="RGBA", color=(0, 0, 0, 0)), fmt="avif", quality=60)
    assert res.fmt == "avif" and res.data and res.passthrough is False
    # PNG 目标经 imagequant 量化为调色板 PNG，透明通道仍保留
    png = toolbox.process(_png(60, 60, mode="RGBA", color=(10, 20, 30, 0)), fmt="png")
    assert png.fmt == "png"
    with Image.open(io.BytesIO(png.data)) as im:
        assert im.mode in ("P", "RGBA")
        assert im.convert("RGBA").getextrema()[3] == (0, 0)


def _noisy_png(width=500, height=320, seed=7) -> bytes:
    """随机噪声图：PNG 无损体积很大，适合验证 PNG 有损量化后的体积变化。"""
    rnd = random.Random(seed)
    im = Image.new("RGB", (width, height))
    px = im.load()
    for y in range(height):
        for x in range(width):
            px[x, y] = (rnd.randrange(256), rnd.randrange(256), rnd.randrange(256))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def test_process_png_uses_imagequant_palette():
    from app.services import imaging

    if not imaging.imagequant_version():
        pytest.skip("imagequant 未安装")
    src = _noisy_png()
    hi = toolbox.process(src, fmt="png", quality=90)
    lo = toolbox.process(src, fmt="png", quality=30)
    for res in (hi, lo):
        assert res.fmt == "png" and res.passthrough is False and res.reason == "ok"
        assert len(res.data) < len(src)
        with Image.open(io.BytesIO(res.data)) as out:
            assert out.mode == "P"
            assert out.size == (500, 320)
    # 质量同时约束调色板颜色数：低质量体积应明显更小
    assert hi.quality == 90 and lo.quality == 30
    assert len(lo.data) < len(hi.data)
    assert "imagequant" in toolbox.capabilities()["png_quantizer"]


def test_process_png_target_size():
    from app.services import imaging

    if not imaging.imagequant_version():
        pytest.skip("imagequant 未安装")
    src = _noisy_png()
    res = toolbox.process(src, fmt="png", target_kb=150)
    assert res.fmt == "png" and res.reason == "ok"
    assert len(res.data) <= 150 * 1024
    assert res.quality < 95


def test_process_rgba_to_jpeg_flattens_white():
    res = toolbox.process(_png(80, 80, mode="RGBA", color=(0, 0, 0, 0)), fmt="jpeg", quality=90)
    assert res.fmt == "jpeg" and res.data[:3] == b"\xff\xd8\xff"
    with Image.open(io.BytesIO(res.data)) as im:
        px = im.convert("RGB").getpixel((40, 40))
    assert min(px) > 240


def test_process_auto_keeps_source_format():
    res = toolbox.process(_png(300, 150), fmt="auto", quality=80)
    # 同格式且未缩放，PNG 重编码体积更大时保留原图
    assert res.fmt == "png"
    assert res.reason in ("no_gain", "ok")
    if res.reason == "no_gain":
        assert res.passthrough is True


def test_process_box_fit_and_force():
    fit = toolbox.process(_png(400, 200), fmt="jpeg", max_width=100, max_height=100, resize="fit")
    assert (fit.width, fit.height) == (100, 50)
    force = toolbox.process(_png(400, 200), fmt="jpeg", max_width=100, max_height=100, resize="force")
    assert (force.width, force.height) == (100, 100)
    # fill 缺少一边尺寸时退化为 fit，不报错
    fill = toolbox.process(_png(400, 200), fmt="jpeg", max_width=100, resize="fill")
    assert (fill.width, fill.height) == (100, 50)


def test_process_fill_crop_respects_gravity():
    im = Image.new("RGB", (400, 200), (220, 30, 30))
    im.paste(Image.new("RGB", (200, 200), (30, 30, 220)), (200, 0))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    data = buf.getvalue()
    res_l = toolbox.process(data, fmt="png", max_width=100, max_height=100, resize="fill", gravity="we")
    res_r = toolbox.process(data, fmt="png", max_width=100, max_height=100, resize="fill", gravity="ea")
    with Image.open(io.BytesIO(res_l.data)) as il, Image.open(io.BytesIO(res_r.data)) as ir:
        assert il.size == (100, 100) and ir.size == (100, 100)
        pl = il.convert("RGB").getpixel((50, 50))
        pr = ir.convert("RGB").getpixel((50, 50))
    assert pl[0] > pl[2] and pr[2] > pr[0]


def test_target_size_reduces_under_limit():
    data = _noisy_jpeg()
    res = toolbox.process(data, fmt="webp", target_kb=150)
    assert res.fmt == "webp" and res.reason == "ok"
    assert len(res.data) <= 150 * 1024
    assert res.quality <= 95


def test_target_size_unreachable_reports_missed():
    data = _noisy_jpeg(900, 600)
    res = toolbox.process(data, fmt="jpeg", target_kb=1)
    assert res.reason == "target_missed"
    assert res.quality == toolbox._TARGET_QUALITY_FLOOR
    assert res.passthrough is False


def test_animated_gif_passthrough():
    data = _animated_gif()
    res = toolbox.process(data, fmt="webp", quality=60)
    assert res.passthrough is True and res.reason == "animated"
    assert res.mime == "image/gif" and res.ext == "gif"
    assert res.data == data


def test_svg_passthrough():
    svg = b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"></svg>'
    res = toolbox.process(svg, fmt="jpeg")
    assert res.passthrough is True and res.reason == "vector"
    assert res.mime == "image/svg+xml" and res.data == svg


def test_invalid_input_raises_tool_error():
    with pytest.raises(toolbox.ToolError):
        toolbox.process(b"not an image at all")
    with pytest.raises(toolbox.ToolError):
        toolbox.process(b"")


def test_unknown_target_format_raises():
    with pytest.raises(toolbox.ToolError):
        toolbox.process(_png(), fmt="bmp2")


# ---------- 接口层 ----------


async def test_info_and_process_endpoint(client):
    c = client
    assert (await c.get("/api/tools/image/info")).status_code == 401

    H = await _login(c)
    info = await c.get("/api/tools/image/info", headers=H)
    assert info.status_code == 200
    body = info.json()
    assert "pyvips" in body["engine"] or "pillow" in body["engine"]
    assert body["max_file_mb"] >= 1

    resp = await c.post(
        "/api/tools/image/process",
        headers=H,
        files={"file": ("demo.png", _png(400, 200), "image/png")},
        data={
            "fmt": "webp",
            "quality": "70",
            "max_width": "200",
            "max_height": "200",
            "resize": "fit",
            "allow_upscale": "false",
            "target_kb": "0",
        },
    )
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"] == "image/webp"
    assert resp.headers["x-tool-width"] == "200"
    assert resp.headers["x-tool-height"] == "100"
    assert resp.headers["x-tool-original-width"] == "400"
    assert resp.headers["x-tool-original-size"] == str(len(_png(400, 200)))
    assert resp.headers["x-tool-passthrough"] == "0"
    assert resp.headers["x-tool-ext"] == "webp"
    assert resp.headers["x-tool-engine"]
    assert resp.content[:4] == b"RIFF"

    # 动图原样返回，前端可据 passthrough/reason 提示
    gif = _animated_gif()
    resp_gif = await c.post(
        "/api/tools/image/process",
        headers=H,
        files={"file": ("anim.gif", gif, "image/gif")},
        data={"fmt": "webp"},
    )
    assert resp_gif.status_code == 200
    assert resp_gif.headers["content-type"] == "image/gif"
    assert resp_gif.headers["x-tool-passthrough"] == "1"
    assert resp_gif.headers["x-tool-reason"] == "animated"
    assert resp_gif.content == gif


async def test_process_endpoint_rejects_bad_input(client):
    c = client
    H = await _login(c)
    resp = await c.post(
        "/api/tools/image/process",
        headers=H,
        files={"file": ("broken.png", b"not an image", "image/png")},
    )
    assert resp.status_code == 400
    assert "无法解析" in resp.json()["detail"]

    empty = await c.post(
        "/api/tools/image/process",
        headers=H,
        files={"file": ("empty.png", b"", "image/png")},
    )
    assert empty.status_code == 400


async def test_process_endpoint_enforces_size_limit(client, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "TOOL_MAX_FILE_MB", 1)
    c = client
    H = await _login(c)
    resp = await c.post(
        "/api/tools/image/process",
        headers=H,
        files={"file": ("big.png", b"0" * (1024 * 1024 + 10), "image/png")},
    )
    assert resp.status_code == 413
