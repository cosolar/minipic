"""存储配置校验测试。"""
from app.services.storage_config import StorageConfig, validate_storage_config


def _valid_cfg(**overrides):
    data = dict(
        endpoint_url="http://127.0.0.1:9000",
        access_key_id="ak",
        secret_access_key="sk",
        region_name="us-east-1",
        addressing_style="path",
        output_url_pattern="http://cdn.test/{RUSTFS_BUCKET_NAME}/{path}",
        upload_path_pattern="{year}/{stamp}.{extName}",
        quota_gb=100,
        max_upload_size_mb=100,
    )
    data.update(overrides)
    return StorageConfig(**data)


def test_valid_config_has_no_errors():
    assert validate_storage_config(_valid_cfg()) == []


def test_empty_output_url_pattern_is_allowed():
    # 输出 URL 模板为选填：留空时合法（走默认 /proxy/plain 规则），非空才校验 {path}
    assert validate_storage_config(_valid_cfg(output_url_pattern="")) == []


def test_missing_endpoint_and_credentials():
    errors = validate_storage_config(
        _valid_cfg(endpoint_url="", access_key_id="", secret_access_key="")
    )
    joined = "|".join(errors)
    assert "Endpoint" in joined
    assert "Access Key ID" in joined
    assert "Secret Access Key" in joined


def test_endpoint_scheme_must_be_http():
    errors = validate_storage_config(_valid_cfg(endpoint_url="ftp://example.com"))
    assert any("Endpoint" in e for e in errors)


def test_output_pattern_requires_path_placeholder():
    errors = validate_storage_config(_valid_cfg(output_url_pattern="http://cdn.test/bucket"))
    assert any("{path}" in e for e in errors)


def test_output_pattern_unknown_placeholder_is_invalid():
    errors = validate_storage_config(
        _valid_cfg(output_url_pattern="http://cdn.test/{bucket}/{path}")
    )
    assert any("输出 URL 模板" in e for e in errors)


def test_upload_pattern_unknown_placeholder():
    errors = validate_storage_config(_valid_cfg(upload_path_pattern="{year}/{unknown}.png"))
    assert any("unknown" in e for e in errors)


def test_quota_and_upload_limit_must_be_positive():
    errors = validate_storage_config(_valid_cfg(quota_gb=0, max_upload_size_mb=-1))
    assert any("配额" in e for e in errors)
    assert any("上传上限" in e for e in errors)


def test_addressing_style_restricted():
    errors = validate_storage_config(_valid_cfg(addressing_style="weird"))
    assert any("寻址方式" in e for e in errors)
