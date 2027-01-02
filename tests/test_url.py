"""URL 生成与对象 key 规则测试。"""
import pytest

from app.services import storage_config
from app.services.storage_config import StorageConfig
from app.utils import url as url_utils


@pytest.fixture(autouse=True)
def _clean_cache(monkeypatch):
    monkeypatch.setattr(storage_config, "_fallback", None)
    monkeypatch.setattr(storage_config, "_loaded", False)
    monkeypatch.setattr(storage_config, "_platform_owner_id", None)
    monkeypatch.setattr(storage_config, "_current", None)
    yield


def _set_pattern(pattern: str, upload_pattern: str = "{year}/{stamp}.{extName}"):
    cfg = StorageConfig(
        endpoint_url="http://127.0.0.1:9000",
        access_key_id="ak",
        secret_access_key="sk",
        output_url_pattern=pattern,
        upload_path_pattern=upload_pattern,
    )
    storage_config._fallback = cfg


def test_validate_bucket_name_ok():
    assert url_utils.validate_bucket_name("  my-bucket.1 ") == "my-bucket.1"


@pytest.mark.parametrize("name", ["", None, "ab", "Bad_Name", "-abc", "abc-", "a" * 64, "中文桶"])
def test_validate_bucket_name_rejects(name):
    with pytest.raises(ValueError):
        url_utils.validate_bucket_name(name)


def test_get_ext_prefers_filename_then_content_type():
    assert url_utils.get_ext("a.PNG") == "png"
    assert url_utils.get_ext(None, "image/jpeg") in ("jpg", "jpeg")
    assert url_utils.get_ext("noext", None) == ""


def test_render_upload_path_uses_pattern():
    _set_pattern("http://cdn.test/{RUSTFS_BUCKET_NAME}/{path}", "{year}/{md5}.{extName}")
    key = url_utils.render_upload_path("0" * 32, "png", "img")
    year, name = key.split("/")
    assert year.isdigit() and len(year) == 4
    assert name == "0" * 32 + ".png"


def test_render_upload_path_strips_bucket_prefix():
    _set_pattern("http://cdn.test/{RUSTFS_BUCKET_NAME}/{path}", "{bucket}/{year}/{md5}.{extName}")
    key = url_utils.render_upload_path("a" * 32, "jpg", "img")
    assert not key.startswith("img/")
    assert key.endswith("/" + "a" * 32 + ".jpg")


def test_render_upload_path_requires_bucket():
    _set_pattern("http://cdn.test/{RUSTFS_BUCKET_NAME}/{path}")
    with pytest.raises(ValueError):
        url_utils.render_upload_path("a" * 32, "jpg", "")


def test_build_output_url_falls_back_to_pattern():
    _set_pattern("https://cdn.test/{RUSTFS_BUCKET_NAME}/{path}")
    assert url_utils.build_output_url("2026/a.png", "img") == "https://cdn.test/img/2026/a.png"


def test_build_output_url_requires_bucket():
    _set_pattern("https://cdn.test/{RUSTFS_BUCKET_NAME}/{path}")
    with pytest.raises(ValueError):
        url_utils.build_output_url("2026/a.png", None)


def test_build_output_url_default_when_pattern_empty():
    # 留空模板 → 默认走 /proxy/plain/{桶}/{key}
    _set_pattern("")
    assert url_utils.build_output_url("2026/a b.png", "img") == "/proxy/plain/img/2026/a%20b.png"
    assert (
        url_utils.build_output_url("2026/a.png", "img", base_url="http://127.0.0.1:8000/")
        == "http://127.0.0.1:8000/proxy/plain/img/2026/a.png"
    )


def test_build_output_url_pattern_applies_per_bucket():
    _set_pattern("https://cdn.test/{RUSTFS_BUCKET_NAME}/{path}")
    assert url_utils.build_output_url("a.png", "img") == "https://cdn.test/img/a.png"
    assert url_utils.build_output_url("a.png", "other") == "https://cdn.test/other/a.png"
