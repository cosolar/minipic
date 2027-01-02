"""安全加固、外链域名跟随访问域名、开放 API 错误格式专项测试。"""
import copy

import pytest
from httpx import ASGITransport, AsyncClient
from test_api_gallery import FakeStorage, _login, _make_png


@pytest.fixture()
async def client(monkeypatch):
    fake = FakeStorage()
    from app.clients import rustfs

    for name in (
        "list_buckets", "create_bucket", "upload_bytes",
        "head_object", "iter_object", "delete_object", "copy_object",
    ):
        monkeypatch.setattr(rustfs, name, getattr(fake, name))

    import os

    if os.path.exists("./.pytest_test.db"):
        os.remove("./.pytest_test.db")
    from app.db.base import engine
    from app.main import app

    await engine.dispose()
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as c:
            yield c, fake
    await engine.dispose()


def _proxy_pattern(monkeypatch):
    """模拟线上：输出模板写死其它域名，但路径是本站 /proxy/plain 代理。"""
    from app.services import storage_config

    real_get = storage_config.get_storage_config

    def fake_get(owner_id=None):
        cfg = copy.copy(real_get(owner_id))
        cfg.output_url_pattern = (
            "https://oss.towao.com/proxy/plain/{RUSTFS_BUCKET_NAME}/{path}"
        )
        return cfg

    monkeypatch.setattr(storage_config, "get_storage_config", fake_get)


async def test_security_headers_and_hidden_docs(client):
    c, _fake = client
    r = await c.get("/healthz")
    assert r.status_code == 200
    assert r.headers["x-frame-options"] == "SAMEORIGIN"
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "frame-ancestors 'self'" in r.headers["content-security-policy"]
    assert r.headers["permissions-policy"].startswith("camera=()")

    # 接口文档与运维指标默认关闭，且不会回退成前端 HTML
    for path in ("/docs", "/redoc", "/openapi.json", "/metrics"):
        assert (await c.get(path)).status_code == 404, path


async def test_openapi_error_envelope_and_legacy_deprecation(client):
    c, _fake = client
    admin_h = await _login(c)

    # 缺少 Token：统一 {code, message, data}
    r = await c.get("/openapi/minipic/me")
    assert r.status_code == 401
    body = r.json()
    assert body["code"] == 401 and body["data"] is None
    assert "API Token" in body["message"]

    # 未知路径同样返回统一结构，而不是前端 HTML
    r2 = await c.get("/openapi/minipic/not-exist")
    assert r2.status_code == 404 and r2.json()["code"] == 404

    # 参数校验错误也为统一结构
    tok_resp = await c.post(
        "/api/tokens", headers=admin_h, json={"name": "harden", "scopes": ["upload", "read", "delete"]}
    )
    assert tok_resp.status_code == 200, tok_resp.text
    token = tok_resp.json()["token"]
    bh = {"Authorization": f"Bearer {token}"}
    r3 = await c.get("/openapi/minipic/files?page=abc", headers=bh)
    assert r3.status_code == 422
    assert r3.json()["code"] == 422 and r3.json()["data"] is None

    ok = await c.get("/openapi/minipic/me", headers=bh)
    assert ok.status_code == 200 and ok.json()["code"] == 0
    assert "deprecation" not in ok.headers

    # 旧路径兼容但带弃用提示头
    legacy = await c.get("/api/v1/me", headers=bh)
    assert legacy.status_code == 200
    assert legacy.headers["deprecation"] == "true"
    assert "2027" in legacy.headers["sunset"]
    assert "successor-version" in legacy.headers["link"]


async def test_upload_url_follows_request_domain(client, monkeypatch):
    c, _fake = client
    admin_h = await _login(c)
    _proxy_pattern(monkeypatch)

    # Web 上传：返回当前访问域名的外链（不是模板里写死的 oss.towao.com）
    r = await c.post(
        "/api/files/upload",
        headers={**admin_h, "X-Forwarded-Proto": "https", "X-Forwarded-Host": "pic.minims.cn"},
        files={"file": ("a.png", _make_png(seed=11), "image/png")},
        data={"bucket": "img"},
    )
    assert r.status_code == 200, r.text
    f1 = r.json()
    assert f1["url"] == f"https://pic.minims.cn/proxy/plain/img/{f1['object_key']}"

    # 列表接口换一个访问域名：同一张图返回新域名的外链
    listed = await c.get(
        "/api/files?page=1&page_size=10",
        headers={**admin_h, "X-Forwarded-Proto": "https", "X-Forwarded-Host": "pic.minims.cn"},
    )
    assert listed.status_code == 200
    item = next(i for i in listed.json()["items"] if i["id"] == f1["id"])
    assert item["url"] == f"https://pic.minims.cn/proxy/plain/img/{f1['object_key']}"

    # 开放 API 上传：url / markdown 均为当前访问域名
    tok_resp = await c.post(
        "/api/tokens", headers=admin_h, json={"name": "domain", "scopes": ["upload", "read"]}
    )
    token = tok_resp.json()["token"]
    up = await c.post(
        "/openapi/minipic/upload",
        headers={
            "Authorization": f"Bearer {token}",
            "X-Forwarded-Proto": "https",
            "X-Forwarded-Host": "pic.minims.cn",
        },
        files={"file": ("b.png", _make_png(seed=12), "image/png")},
    )
    assert up.status_code == 200, up.text
    data = up.json()["data"]
    assert data["url"] == f"https://pic.minims.cn/proxy/plain/img/{data['object_key']}"
    assert data["markdown"] == f"![b.png]({data['url']})"

    # 开放 API 错误：文件为空时返回统一中文错误
    empty = await c.post(
        "/openapi/minipic/upload",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("e.png", b"", "image/png")},
    )
    assert empty.status_code == 400
    eb = empty.json()
    assert eb["code"] == 400 and eb["message"] == "文件为空" and eb["data"] is None


def test_normalize_public_url_unit():
    from app.utils.public_url import normalize_public_url

    origin = "https://pic.minims.cn"
    assert (
        normalize_public_url("https://oss.towao.com/proxy/plain/img/a.png", origin)
        == "https://pic.minims.cn/proxy/plain/img/a.png"
    )
    assert (
        normalize_public_url("/proxy/plain/img/a.png", origin)
        == "https://pic.minims.cn/proxy/plain/img/a.png"
    )
    # 自定义 CDN 模板路径不是 /proxy/plain：保持原样
    assert (
        normalize_public_url("https://cdn.example.com/img/a.png", origin)
        == "https://cdn.example.com/img/a.png"
    )
    # 无请求上下文时保持相对路径
    assert normalize_public_url("/proxy/plain/img/a.png", "") == "/proxy/plain/img/a.png"
