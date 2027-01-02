"""防盗链 Referer 判定与白名单规范化测试。"""
from app.services import site_config
from app.services.site_config import SiteConfig, is_referer_allowed, normalize_whitelist


def test_normalize_whitelist_handles_text_urls_and_dedup():
    raw = "Example.com\nhttps://img.example.com/path, example.com\n\n*.foo.com"
    assert normalize_whitelist(raw) == ["example.com", "img.example.com", "*.foo.com"]


def test_hotlink_disabled_allows_everything():
    cfg = SiteConfig(hotlink_enabled=False)
    assert is_referer_allowed("https://evil.com/x", "img.test", cfg) is True
    assert is_referer_allowed(None, "img.test", cfg) is True


def test_hotlink_enabled_empty_referer_follows_allow_empty():
    cfg = SiteConfig(hotlink_enabled=True, hotlink_allow_empty=False, hotlink_whitelist=["good.com"])
    assert is_referer_allowed(None, "img.test", cfg) is False
    cfg.hotlink_allow_empty = True
    assert is_referer_allowed(None, "img.test", cfg) is True


def test_hotlink_same_host_always_allowed():
    cfg = SiteConfig(hotlink_enabled=True, hotlink_allow_empty=False, hotlink_whitelist=[])
    assert is_referer_allowed("https://img.test/album", "img.test", cfg) is True


def test_hotlink_whitelist_domain_and_wildcard():
    cfg = SiteConfig(
        hotlink_enabled=True,
        hotlink_allow_empty=False,
        hotlink_whitelist=["example.com", "*.cdn.org"],
    )
    assert is_referer_allowed("https://example.com/a", "img.test", cfg) is True
    assert is_referer_allowed("https://blog.example.com/a", "img.test", cfg) is True
    assert is_referer_allowed("https://a.cdn.org/x.png", "img.test", cfg) is True
    # 通配符也放行裸域名，避免用户配置 *.example.com 后主站被误拦截
    assert is_referer_allowed("https://cdn.org/x.png", "img.test", cfg) is True
    assert is_referer_allowed("https://evil.com/example.com", "img.test", cfg) is False


def test_is_referer_allowed_defaults_to_cached_config(monkeypatch):
    monkeypatch.setattr(
        site_config,
        "_current",
        SiteConfig(hotlink_enabled=True, hotlink_allow_empty=False, hotlink_whitelist=["ok.com"]),
    )
    assert is_referer_allowed("https://bad.com", "img.test") is False
    assert is_referer_allowed("https://ok.com", "img.test") is True
