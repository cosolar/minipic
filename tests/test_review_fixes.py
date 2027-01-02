"""本次审查修复的回归测试：安全头、上传白名单、同步归属、统计窗口、注册防护、S3 网关增强等。"""
import os
import xml.etree.ElementTree as ET
from datetime import timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from test_api_gallery import FakeStorage, _login, _make_png
from test_s3_gateway import _s3_put, _signed

from app.config import settings


@pytest.fixture()
async def client(monkeypatch):
    fake = FakeStorage()
    from app.clients import rustfs

    for name in (
        "list_buckets", "create_bucket", "upload_bytes", "copy_object",
        "head_object", "iter_object", "delete_object", "list_objects", "iter_objects",
    ):
        monkeypatch.setattr(rustfs, name, getattr(fake, name))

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


async def _upload(c, headers, name="pic.png", seed=0, content_type="image/png", body=None, bucket=None):
    data = {"bucket": bucket} if bucket else None
    return await c.post(
        "/api/files/upload",
        headers=headers,
        data=data,
        files={"file": (name, body if body is not None else _make_png(seed=seed), content_type)},
    )


async def test_upload_whitelist_and_safe_public_headers(client):
    c, _fake = client
    H = await _login(c)

    # 非图片类型（HTML）直接拒绝
    evil = await _upload(c, H, name="evil.html", content_type="text/html", body=b"<script>alert(1)</script>", bucket="img")
    assert evil.status_code == 415, evil.text

    # 客户端伪造的 Content-Type 不采信：扩展名决定入库 MIME
    renamed = await _upload(c, H, name="renamed.png", content_type="text/html", bucket="img")
    assert renamed.status_code == 200, renamed.text
    fid = renamed.json()["id"]
    assert renamed.json()["content_type"] == "image/png"

    pub = await c.get(f"/f/{fid}")
    assert pub.status_code == 200
    assert pub.headers["content-type"].startswith("image/png")
    assert pub.headers["x-content-type-options"] == "nosniff"
    assert pub.headers["content-disposition"] == "inline"

    # 历史脏数据（被标成 text/html 的 .html 记录）公开访问时强制附件下载
    from app.db.base import AsyncSessionLocal
    from app.db.models import RustfsMetaData

    async with AsyncSessionLocal() as s:
        rec = await s.get(RustfsMetaData, int(fid))
        rec.ext = "html"
        rec.content_type = "text/html"
        await s.commit()
    pub2 = await c.get(f"/f/{fid}")
    assert pub2.status_code == 200
    assert pub2.headers["content-type"].startswith("application/octet-stream")
    assert pub2.headers["content-disposition"] == "attachment"

    # SVG 允许上传，但公开访问带沙箱 CSP
    svg = b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><script>alert(1)</script></svg>'
    up = await _upload(c, H, name="x.svg", content_type="image/svg+xml", body=svg, bucket="img")
    assert up.status_code == 200, up.text
    r = await c.get(f"/f/{up.json()['id']}")
    assert r.headers["content-type"].startswith("image/svg+xml")
    assert "sandbox" in r.headers.get("content-security-policy", "")


async def test_sync_personal_bucket_keeps_user_ownership(client):
    c, fake = client
    H = await _login(c)
    reg = await c.post("/api/auth/register", json={"username": "alice", "password": "alice12345"})
    assert reg.status_code == 200, reg.text
    alice_id = reg.json()["id"]
    lr = await c.post("/api/auth/login", data={"username": "alice", "password": "alice12345"})
    HA = {"Authorization": "Bearer " + lr.json()["access_token"]}
    up = await _upload(c, HA, name="mine.png", seed=3)
    assert up.status_code == 200, up.text
    ub = up.json()["bucket"]
    assert ub == f"u{alice_id}"
    assert (ub, up.json()["object_key"]) in fake.objects

    # 管理员对该个人桶执行同步：应识别为用户记录并跳过，不能重复导入管理员名下
    sync = await c.post("/api/files/sync-from-rustfs", headers=H, json={"bucket": ub})
    assert sync.status_code == 200, sync.text
    data = sync.json()
    assert data["created"] == 0 and data["updated"] == 0 and data["skipped"] == 1

    admin_files = (await c.get("/api/files?page=1&page_size=50", headers=H)).json()
    assert admin_files["total"] == 1
    assert admin_files["items"][0]["owner_id"] == alice_id
    alice_files = (await c.get("/api/files?page=1&page_size=50", headers=HA)).json()
    assert alice_files["total"] == 1


async def test_daily_stats_covers_whole_window():
    from app.db.base import AsyncSessionLocal
    from app.db.models import AccessStatDaily
    from app.services import visit_service
    from app.utils.snowflake import gen_id
    from app.utils.time import now_shanghai

    today = now_shanghai().date()
    oldest = (today - timedelta(days=6)).strftime("%Y-%m-%d")
    from app.db.base import engine

    try:
        async with AsyncSessionLocal() as s:
            s.add(
                AccessStatDaily(
                    id=gen_id(), link_id=0, file_id=1, day=oldest,
                    views=7, unique_views=3, bytes_served=100, owner_id=0,
                )
            )
            await s.commit()
            rows = await visit_service.daily_stats(s, days=7)
    finally:
        # 释放连接池，避免 Windows 下后续用例删除临时 SQLite 文件失败
        await engine.dispose()
    assert len(rows) == 7
    assert rows[0]["day"] == oldest and rows[0]["views"] == 7


async def test_register_switch_rate_limit_and_captcha(client, monkeypatch):
    c, fake = client
    H = await _login(c)
    from app.auth import captcha, ratelimit

    # 管理员关闭注册开关 → 注册接口拒绝
    site = (await c.get("/api/settings/site", headers=H)).json()
    site["register_enabled"] = False
    put = await c.put("/api/settings/site", headers=H, json=site)
    assert put.status_code == 200, put.text
    off = await c.post("/api/auth/register", json={"username": "off1", "password": "pw123456"})
    assert off.status_code == 403
    site["register_enabled"] = True
    assert (await c.put("/api/settings/site", headers=H, json=site)).status_code == 200

    # 图形验证码开启时，无验证码/错验证码拒绝，正确验证码通过
    ratelimit.reset_register_hits()
    monkeypatch.setattr(settings, "CAPTCHA_ENABLED", True)
    no_code = await c.post("/api/auth/register", json={"username": "cap1", "password": "pw123456"})
    assert no_code.status_code == 400
    cid, code, _img = captcha.create_captcha()
    ok = await c.post(
        "/api/auth/register",
        json={"username": "cap1", "password": "pw123456", "captcha_id": cid, "captcha_code": code},
    )
    assert ok.status_code == 200, ok.text
    assert f"u{ok.json()['id']}" not in fake.buckets  # 注册不再真实建桶
    monkeypatch.setattr(settings, "CAPTCHA_ENABLED", False)

    # 注册 IP 限流：窗口内超过上限返回 429
    ratelimit.reset_register_hits()
    monkeypatch.setattr(settings, "REGISTER_MAX_PER_IP", 1)
    monkeypatch.setattr(settings, "REGISTER_WINDOW_SECONDS", 3600)
    first = await c.post("/api/auth/register", json={"username": "rl1", "password": "pw123456"})
    assert first.status_code == 200, first.text
    second = await c.post("/api/auth/register", json={"username": "rl2", "password": "pw123456"})
    assert second.status_code == 429
    ratelimit.reset_register_hits()


async def test_s3_gateway_pagination_copy_and_batch_delete(client):
    c, fake = client
    H = await _login(c)
    cfg = (await c.get("/api/s3/config", headers=H)).json()
    ak, sk = cfg["access_key_id"], cfg["secret_access_key"]
    for i, name in enumerate(("a.png", "b.png", "c.png"), start=1):
        r = await _s3_put(c, ak, sk, name, _make_png(seed=i))
        assert r.status_code == 200, r.text

    # ListObjectsV2 分页：max-keys=2 → 2 条 + IsTruncated + NextContinuationToken
    h, p = _signed("GET", "http://test/s3/img?list-type=2&max-keys=2", ak, sk)
    r1 = await c.get(p, headers=h)
    assert r1.status_code == 200, r1.text
    root = ET.fromstring(r1.content)
    ns = {"s3": "http://s3.amazonaws.com/doc/2006-03-01/"}
    keys = [k.text for k in root.findall("s3:Contents/s3:Key", ns)]
    assert keys == ["a.png", "b.png"]
    assert root.findtext("s3:IsTruncated", namespaces=ns) == "true"
    token = root.findtext("s3:NextContinuationToken", namespaces=ns)
    assert token

    h2, p2 = _signed(
        "GET", f"http://test/s3/img?list-type=2&max-keys=2&continuation-token={token}", ak, sk
    )
    r2 = await c.get(p2, headers=h2)
    root2 = ET.fromstring(r2.content)
    assert [k.text for k in root2.findall("s3:Contents/s3:Key", ns)] == ["c.png"]
    assert root2.findtext("s3:IsTruncated", namespaces=ns) == "false"

    # 前缀过滤
    h3, p3 = _signed("GET", "http://test/s3/img?list-type=2&prefix=b", ak, sk)
    r3 = await c.get(p3, headers=h3)
    root3 = ET.fromstring(r3.content)
    assert [k.text for k in root3.findall("s3:Contents/s3:Key", ns)] == ["b.png"]

    # CopyObject：同桶拷贝生成新 key；目标已存在不同内容时 409
    hc, pc = _signed("PUT", "http://test/s3/img/copy.png", ak, sk, extra_headers={"x-amz-copy-source": "/img/a.png"})
    rc = await c.put(pc, headers=hc)
    assert rc.status_code == 200, rc.text
    assert "CopyObjectResult" in rc.text
    assert ("img", "copy.png") in fake.objects
    hc2, pc2 = _signed("PUT", "http://test/s3/img/copy.png", ak, sk, extra_headers={"x-amz-copy-source": "/img/b.png"})
    assert (await c.put(pc2, headers=hc2)).status_code == 409

    # DeleteObjects 批量删除
    xml_body = (
        b'<Delete><Object><Key>b.png</Key></Object><Object><Key>copy.png</Key></Object></Delete>'
    )
    hd, pd = _signed("POST", "http://test/s3/img?delete", ak, sk, body=xml_body, extra_headers={"content-type": "application/xml"})
    rd = await c.post(pd, headers=hd, content=xml_body)
    assert rd.status_code == 200, rd.text
    assert rd.text.count("<Deleted>") == 2
    assert ("img", "b.png") not in fake.objects and ("img", "copy.png") not in fake.objects

    # 批量删除后列表只剩 a.png / c.png
    h4, p4 = _signed("GET", "http://test/s3/img?list-type=2", ak, sk)
    root4 = ET.fromstring((await c.get(p4, headers=h4)).content)
    assert [k.text for k in root4.findall("s3:Contents/s3:Key", ns)] == ["a.png", "c.png"]


async def test_admin_bucket_management_hides_personal_buckets(client):
    c, _fake = client
    H = await _login(c)
    reg = await c.post("/api/auth/register", json={"username": "bob", "password": "bob123456"})
    bob_id = reg.json()["id"]
    ub = f"u{bob_id}"

    buckets = (await c.get("/api/buckets", headers=H)).json()
    assert ub not in {b["name"] for b in buckets}

    assert (await c.put(f"/api/buckets/{ub}", headers=H, json={"enabled": False})).status_code == 403
    assert (await c.delete(f"/api/buckets/{ub}", headers=H)).status_code == 403
    assert (await c.post("/api/buckets", headers=H, json={"name": "u123456789012345678"})).status_code == 400


async def test_metrics_and_refcounted_lock(client, monkeypatch):
    c, _fake = client
    from app.config import settings

    # 运维指标默认关闭，避免公网泄露数据
    assert (await c.get("/metrics")).status_code == 404
    monkeypatch.setattr(settings, "METRICS_ENABLED", True)
    monkeypatch.setattr(settings, "METRICS_TOKEN", "ops-token")
    assert (await c.get("/metrics")).status_code == 401
    assert (await c.get("/metrics?token=wrong")).status_code == 401
    m = await c.get("/metrics", headers={"Authorization": "Bearer ops-token"})
    assert m.status_code == 200
    assert "minipic_files_total" in m.text
    assert "minipic_users_total" in m.text

    from app.utils.locks import get_refcounted_lock

    store = {}
    async with get_refcounted_lock(store, "k"):
        assert "k" in store
    assert store == {}
