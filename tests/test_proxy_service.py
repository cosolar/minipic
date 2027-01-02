"""图片代理服务单元测试：URL 解析、签名、渲染、imgproxy URL 构造。"""
import io
import time

import pytest
from PIL import Image

from app.services import proxy_service
from app.services.site_config import SiteConfig


def _png(width=400, height=200, mode="RGB", color=(30, 120, 200)):
    im = Image.new(mode, (width, height), color)
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


# ---------- URL 解析 ----------


def test_parse_plain_basic():
    t = proxy_service.parse_target("plain/img/2024/demo.png")
    assert t.mode == "plain"
    assert t.signature is None
    assert t.bucket == "img"
    assert t.key == "2024/demo.png"
    assert t.options.width is None
    assert t.option_segments == []


def test_parse_plain_with_options():
    t = proxy_service.parse_target("plain/w:480/q:75/f:webp/rs:fill:300:200:1/img/a/b.jpg")
    assert t.bucket == "img"
    assert t.key == "a/b.jpg"
    assert t.options.width == 300
    assert t.options.height == 200
    assert t.options.quality == 75
    assert t.options.format == "webp"
    assert t.options.resize == "fill"
    assert t.options.upscale is True
    assert t.option_segments == ["w:480", "q:75", "f:webp", "rs:fill:300:200:1"]


def test_parse_equals_syntax_and_size_alias():
    t = proxy_service.parse_target("plain/s=320:240/f=png/img/x.png")
    assert t.options.width == 320 and t.options.height == 240
    assert t.options.format == "png"


def test_parse_sig_mode():
    t = proxy_service.parse_target("sig/abc123/w:100/img/x.png")
    assert t.mode == "sig"
    assert t.signature == "abc123"
    assert t.rest_after_mode == "w:100/img/x.png"


@pytest.mark.parametrize(
    "rest",
    [
        "",
        "nope/img/x.png",
        "plain/onlybucket",
        "plain/w:abc/img/x.png",
        "plain/f:avif/img/x.png",
        "plain/rs:unknown/img/x.png",
        "plain/img/../../etc",
        "sig/missing",
    ],
)
def test_parse_invalid(rest):
    with pytest.raises(proxy_service.ProxyParseError):
        proxy_service.parse_target(rest)


# ---------- 签名 ----------


def test_local_signature_roundtrip():
    cfg = SiteConfig(proxy_sign_key="secret-key", proxy_sign_salt="salt")
    target = proxy_service.parse_target("plain/w:100/img/x.png")
    sig = proxy_service.sign_local_path(target.rest_after_mode, cfg)
    assert sig and len(sig) == 40
    signed = proxy_service.parse_target(f"sig/{sig}/w:100/img/x.png")
    assert proxy_service.verify_local_signature(signed, cfg) is True
    assert proxy_service.verify_local_signature(signed, SiteConfig()) is False
    bad = proxy_service.parse_target(f"sig/{'0' * 40}/w:100/img/x.png")
    assert proxy_service.verify_local_signature(bad, cfg) is False


def test_source_signature_roundtrip_and_expiry():
    cfg = SiteConfig(proxy_sign_key="secret-key")
    exp = int(time.time()) + 100
    sig = proxy_service.build_source_signature("img", "a.png", exp, cfg)
    assert proxy_service.verify_source_signature("img", "a.png", exp, sig, cfg) is True
    assert proxy_service.verify_source_signature("img", "b.png", exp, sig, cfg) is False
    old = exp - 1000
    old_sig = proxy_service.build_source_signature("img", "a.png", old, cfg)
    assert proxy_service.verify_source_signature("img", "a.png", old, old_sig, cfg) is False


# ---------- 图片处理 ----------


def test_render_resize_fit_default_strategy():
    data = _png(400, 200)
    cfg = SiteConfig(proxy_format="webp", proxy_quality=80, proxy_max_width=1920)
    out, media, fmt = proxy_service._render(data, proxy_service.ProxyOptions(), cfg, "")
    assert fmt == "webp" and media == "image/webp"
    with Image.open(io.BytesIO(out)) as im:
        assert im.size == (400, 200) and im.format == "WEBP"


def test_render_width_option_and_format():
    data = _png(400, 200)
    cfg = SiteConfig()
    opts = proxy_service.parse_target("plain/w:100/f:jpeg/img/a.png").options
    out, media, fmt = proxy_service._render(data, opts, cfg, "")
    assert fmt == "jpeg" and media == "image/jpeg"
    with Image.open(io.BytesIO(out)) as im:
        assert im.size == (100, 50) and im.format == "JPEG"


def test_render_fill_crops_to_box():
    data = _png(400, 200)
    cfg = SiteConfig()
    opts = proxy_service.parse_target("plain/rs:fill:100:100/f:png/img/a.png").options
    out, media, fmt = proxy_service._render(data, opts, cfg, "")
    assert fmt == "png"
    with Image.open(io.BytesIO(out)) as im:
        assert im.size == (100, 100)


def test_render_no_upscale_by_default():
    data = _png(100, 50)
    cfg = SiteConfig(proxy_format="webp", proxy_max_width=1000)
    out, _, _ = proxy_service._render(data, proxy_service.ProxyOptions(), cfg, "")
    with Image.open(io.BytesIO(out)) as im:
        assert im.size == (100, 50)
    cfg2 = SiteConfig(proxy_format="webp", proxy_max_width=1000, proxy_upscale=True)
    out2, _, _ = proxy_service._render(data, proxy_service.ProxyOptions(), cfg2, "")
    with Image.open(io.BytesIO(out2)) as im:
        assert im.size == (1000, 500)


def test_render_auto_webp_respects_accept():
    data = _png(300, 150)
    cfg = SiteConfig(proxy_format="auto")
    _, media_webp, fmt_webp = proxy_service._render(
        data, proxy_service.ProxyOptions(), cfg, "image/avif,image/webp,*/*"
    )
    assert fmt_webp == "webp" and media_webp == "image/webp"
    _, media_jpg, fmt_png = proxy_service._render(
        data, proxy_service.ProxyOptions(), cfg, "image/png,*/*"
    )
    # 不支持 webp 时保持源格式 PNG
    assert fmt_png == "png" and media_jpg == "image/png"


def test_render_rgba_to_jpeg_flattens_white():
    data = _png(60, 60, mode="RGBA", color=(0, 0, 0, 0))
    cfg = SiteConfig()
    opts = proxy_service.parse_target("plain/f:jpeg/img/a.png").options
    out, _, fmt = proxy_service._render(data, opts, cfg, "")
    assert fmt == "jpeg"
    with Image.open(io.BytesIO(out)) as im:
        assert im.mode == "RGB"
        px = im.getpixel((10, 10))
        assert px[0] > 240 and px[1] > 240 and px[2] > 240


def test_render_animated_gif_returns_none():
    frames = [Image.new("RGB", (20, 20), (i * 40, 0, 0)) for i in range(3)]
    buf = io.BytesIO()
    frames[0].save(buf, format="GIF", save_all=True, append_images=frames[1:], duration=100)
    assert proxy_service._render(buf.getvalue(), proxy_service.ProxyOptions(), SiteConfig(), "") is None


def test_should_passthrough():
    cfg = SiteConfig(proxy_format="auto", proxy_max_width=1920)
    t = proxy_service.parse_target("plain/img/a.png")
    assert proxy_service.should_passthrough(t, cfg) is False
    # 非图片 / 动图 / SVG 直接透传
    assert proxy_service.should_passthrough(proxy_service.parse_target("plain/img/a.svg"), cfg)
    assert proxy_service.should_passthrough(proxy_service.parse_target("plain/img/a.gif"), cfg)
    # 原图直出策略且无指令：透传
    cfg_orig = SiteConfig(proxy_format="original", proxy_max_width=0)
    assert proxy_service.should_passthrough(t, cfg_orig) is True
    # 原图直出但带处理指令：仍然处理
    t2 = proxy_service.parse_target("plain/w:100/img/a.png")
    assert proxy_service.should_passthrough(t2, cfg_orig) is False


# ---------- 外部 imgproxy URL ----------


def test_build_imgproxy_url_unsigned_and_signed():
    cfg = SiteConfig(
        proxy_imgproxy_url="http://img.test",
        proxy_format="webp",
        proxy_quality=80,
        proxy_max_width=800,
    )
    target = proxy_service.parse_target("plain/img/a.png")
    url = proxy_service.build_imgproxy_url(target, cfg, "http://site.test/", "image/webp")
    assert url.startswith("http://img.test/insecure/")
    assert "/plain/http://site.test/proxy/src/img/a.png" in url
    assert "rs:fit:800:0:0" in url and "q:80" in url and "f:webp" in url

    cfg2 = SiteConfig(
        proxy_imgproxy_url="https://img.test",
        proxy_public_base_url="https://cdn.test",
        proxy_format="jpeg",
        proxy_quality=70,
        proxy_max_width=0,
        proxy_imgproxy_key="736563726574",
        proxy_imgproxy_salt="68656c6c6f",
    )
    url2 = proxy_service.build_imgproxy_url(target, cfg2, "http://site.test/", "")
    assert url2.startswith("https://img.test/")
    assert "/plain/https://cdn.test/proxy/src/img/a.png" in url2
    assert "f:jpg" in url2 and "q:70" in url2 and "rs:" not in url2
    # 首段是签名（不是 insecure）
    seg = url2[len("https://img.test/"):].split("/", 1)[0]
    assert seg != "insecure" and len(seg) > 20


def test_imgproxy_signature_matches_official_example():
    # 官方文档示例：key=secret(hex 736563726574)、salt=hello(hex 68656c6c6f)
    path = "/rs:fill:300:400:0/g:sm/aHR0cDovL2V4YW1w/bGUuY29tL2ltYWdl/cy9jdXJpb3NpdHku/anBn.png"
    sig = proxy_service.imgproxy_signature("736563726574", "68656c6c6f", path)
    assert sig == "oKfUtW34Dvo2BGQehJFR4Nr0_rIjOtdtzJ3QFsUcXH8"


# ---------- 内存缓存 ----------


def test_cache_put_get_evict():
    proxy_service.clear_cache()
    for i in range(3):
        key = proxy_service._cache_key(
            proxy_service.parse_target(f"plain/w:{100 + i}/img/a.png"),
            SiteConfig(),
            "image/webp",
        )
        proxy_service._cache_put(key, (b"x" * 10, "image/webp", "webp"))
    stats = proxy_service.cache_stats()
    assert stats["entries"] == 3 and stats["bytes"] == 30
    proxy_service.clear_cache()
    assert proxy_service.cache_stats() == {"entries": 0, "bytes": 0}


def test_cache_key_differs_by_gravity_and_fill_respects_gravity():
    cfg = SiteConfig()
    center = proxy_service._cache_key(proxy_service.parse_target("plain/rs:fill:100:100/img/a.png"), cfg, "")
    left = proxy_service._cache_key(proxy_service.parse_target("plain/rs:fill:100:100/g:we/img/a.png"), cfg, "")
    assert center != left and "gwe" in left

    im = Image.new("RGB", (400, 200), (220, 30, 30))
    im.paste(Image.new("RGB", (200, 200), (30, 30, 220)), (200, 0))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    data = buf.getvalue()
    opts_l = proxy_service.parse_target("plain/rs:fill:100:100/g:we/f:png/img/a.png").options
    opts_r = proxy_service.parse_target("plain/rs:fill:100:100/g:ea/f:png/img/a.png").options
    out_l, _, _ = proxy_service._render(data, opts_l, cfg, "")
    out_r, _, _ = proxy_service._render(data, opts_r, cfg, "")
    with Image.open(io.BytesIO(out_l)) as il, Image.open(io.BytesIO(out_r)) as ir:
        assert il.size == (100, 100) and ir.size == (100, 100)
        pl = il.convert("RGB").getpixel((50, 50))
        pr = ir.convert("RGB").getpixel((50, 50))
        assert pl[0] > pl[2] and pr[2] > pr[0]
