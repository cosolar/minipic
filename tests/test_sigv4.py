"""SigV4 签名校验测试：用 botocore 真实签名的请求验证与 S3 客户端兼容。"""
import hashlib
from urllib.parse import urlencode

import pytest
from botocore.auth import S3SigV4Auth
from botocore.awsrequest import AWSRequest
from botocore.credentials import Credentials

from app.auth import sigv4
from app.config import settings
from app.services import gateway_service

AK = "pytest-gateway-ak"
SK = "pytest-gateway-sk"


@pytest.fixture(autouse=True)
def _no_db_gateway_cache(monkeypatch):
    """单测不连库：清空网关密钥缓存，走环境变量回退路径。"""
    monkeypatch.setattr(gateway_service, "_by_ak", {})
    monkeypatch.setattr(gateway_service, "_loaded", False)


def _signed(method: str, url: str, body: bytes = b"", extra_headers: dict | None = None):
    """用 botocore 生成带 SigV4 签名的请求，返回 (headers, path, query)。"""
    from urllib.parse import urlsplit

    creds = Credentials(access_key=AK, secret_key=SK)
    headers = dict(extra_headers or {})
    if body:
        headers["x-amz-content-sha256"] = hashlib.sha256(body).hexdigest()
    req = AWSRequest(method=method, url=url, data=body, headers=headers)
    S3SigV4Auth(creds, "s3", "us-east-1").add_auth(req)
    prepared = req.prepare()
    parts = urlsplit(prepared.url)
    out_headers = dict(prepared.headers)
    # 真实 HTTP 请求一定带 Host，服务器按 SignedHeaders 里列出的 host 参与验签
    out_headers.setdefault("Host", parts.netloc)
    return out_headers, parts.path, parts.query


def _verify(headers: dict, path: str, query: str, body: bytes = b"", method: str = "GET") -> bool:
    lower = {k.lower(): v for k, v in headers.items()}
    return sigv4.verify_signature(method, path, query, lower, body, lower["authorization"])


def test_verify_put_without_query():
    body = b"hello gateway"
    headers, path, query = _signed(
        "PUT",
        "https://s3.test/s3/img/a/b.png",
        body=body,
        extra_headers={"content-type": "image/png"},
    )
    assert query == ""
    assert settings.GATEWAY_ACCESS_KEY_ID == AK
    assert _verify(headers, path, query, body=body, method="PUT") is True


def test_verify_list_objects_with_percent_encoded_prefix():
    # ListObjectsV2：prefix 含斜杠会被客户端编码成 %2F，排序后的规范化查询串要求 %2F 不被还原
    query = "list-type=2&prefix=tmp%2F&encoding-type=url"
    headers, path, query_out = _signed("GET", f"https://s3.test/s3/img?{query}")
    assert _verify(headers, path, query_out, method="GET") is True


def test_verify_multipart_part_query():
    body = b"x" * 128
    query = urlencode({"partNumber": "2", "uploadId": "abc+/def=="})
    headers, path, query_out = _signed(
        "PUT", f"https://s3.test/s3/img/big.bin?{query}", body=body
    )
    assert _verify(headers, path, query_out, body=body, method="PUT") is True


def test_verify_rejects_tampered_signature():
    headers, path, query = _signed("GET", "https://s3.test/s3/img?list-type=2")
    headers["Authorization"] = headers["Authorization"][:-4] + "0000"
    assert _verify(headers, path, query, method="GET") is False


def test_verify_rejects_wrong_key():
    creds = Credentials(access_key="another-key", secret_key="whatever")
    req = AWSRequest(method="GET", url="https://s3.test/s3/img")
    S3SigV4Auth(creds, "s3", "us-east-1").add_auth(req)
    prepared = req.prepare()
    from urllib.parse import urlsplit

    parts = urlsplit(prepared.url)
    headers = dict(prepared.headers)
    assert _verify(headers, parts.path, parts.query, method="GET") is False
