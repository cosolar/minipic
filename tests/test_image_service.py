"""图片派生版本渲染逻辑测试（纯 CPU，不依赖存储）。"""
import io
from types import SimpleNamespace

from PIL import Image

from app.services import image_service
from app.services.site_config import SiteConfig


def _png(w=200, h=100, seed=0):
    im = Image.new("RGB", (w, h), (10 + seed, 120, 200 - seed))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def test_render_variants_resizes_and_encodes_webp():
    cfg = SiteConfig(
        thumb_max_width=64,
        medium_max_width=128,
        compress_enabled=False,
    )
    out = image_service._render_variants(_png(200, 100), cfg)
    by_kind = {item["variant"]: item for item in out}
    assert set(by_kind) == {"thumb", "medium"}
    assert by_kind["thumb"]["width"] == 64 and by_kind["thumb"]["height"] == 32
    assert by_kind["medium"]["width"] == 128 and by_kind["medium"]["height"] == 64
    for item in out:
        assert item["format"] == "webp"
        assert item["size"] == len(item["data"])
        assert item["data"][:4] == b"RIFF" and item["data"][8:12] == b"WEBP"


def test_render_variants_skips_medium_when_source_not_wider_than_thumb():
    cfg = SiteConfig(thumb_max_width=480, medium_max_width=1280, compress_enabled=False)
    out = image_service._render_variants(_png(300, 200), cfg)
    assert [item["variant"] for item in out] == ["thumb"]
    assert out[0]["width"] == 300


def test_render_variants_uses_first_frame_for_animated_image():
    frames = [Image.new("RGB", (40, 40), (i * 40 % 255, 0, 0)) for i in range(3)]
    buf = io.BytesIO()
    frames[0].save(buf, format="GIF", save_all=True, append_images=frames[1:], duration=100, loop=0)
    cfg = SiteConfig(thumb_max_width=20, medium_max_width=40, compress_enabled=True)
    out = image_service._render_variants(buf.getvalue(), cfg)
    by_kind = {item["variant"]: item for item in out}
    # 动图仅生成首帧静态缩略图与中图，不生成会丢失动画的压缩版
    assert set(by_kind) == {"thumb", "medium"}
    assert by_kind["thumb"]["width"] == 20 and by_kind["thumb"]["height"] == 20
    assert by_kind["medium"]["width"] == 40 and by_kind["medium"]["height"] == 40
    for item in out:
        assert item["data"][:4] == b"RIFF" and item["data"][8:12] == b"WEBP"


def test_is_processable_uses_ext_or_content_type():
    ok_ext = SimpleNamespace(status=1, ext="PNG", content_type=None)
    ok_ct = SimpleNamespace(status=1, ext="", content_type="image/webp")
    bad_ext = SimpleNamespace(status=1, ext="txt", content_type="text/plain")
    deleted = SimpleNamespace(status=0, ext="png", content_type="image/png")
    assert image_service.is_processable(ok_ext) is True
    assert image_service.is_processable(ok_ct) is True
    assert image_service.is_processable(bad_ext) is False
    assert image_service.is_processable(deleted) is False
    assert image_service.is_processable(None) is False
