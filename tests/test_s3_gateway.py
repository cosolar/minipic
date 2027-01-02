"""S3 协议网关测试：中间层协议密钥按 Access Key 识别用户，多密钥全局唯一、归属隔离。"""
import hashlib
import os
from urllib.parse import urlsplit

import pytest
from botocore.auth import S3SigV4Auth
from botocore.awsrequest import AWSRequest
from botocore.credentials import Credentials
from httpx import ASGITransport, AsyncClient
from test_api_gallery import FakeStorage, _login, _make_png


@pytest.fixture()
async def s3_client(monkeypatch):
    fake = FakeStorage()
    from app.clients import rustfs

    for name in (
        "list_buckets", "create_bucket", "upload_bytes",
        "head_object", "iter_object", "delete_object", "copy_object",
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


def _signed(
    method: str,
    url: str,
    ak: str,
    sk: str,
    body: bytes = b"",
    extra_headers: dict | None = None,
) -> tuple[dict, str]:
    """用 botocore 生成带 SigV4 签名的请求，返回 (headers, path?query)。"""
    headers = dict(extra_headers or {})
    if body:
        headers["x-amz-content-sha256"] = hashlib.sha256(body).hexdigest()
    req = AWSRequest(method=method, url=url, data=body, headers=headers)
    S3SigV4Auth(Credentials(access_key=ak, secret_key=sk), "s3", "us-east-1").add_auth(req)
    prepared = req.prepare()
    parts = urlsplit(prepared.url)
    out = {k: v for k, v in prepared.headers.items() if k.lower() != "host"}
    target = parts.path + (("?" + parts.query) if parts.query else "")
    return out, target


async def _s3_put(c, ak, sk, key, body, bucket: str = "img"):
    h, target = _signed("PUT", f"http://test/s3/{bucket}/{key}", ak, sk, body, {"content-type": "image/png"})
    return await c.put(target, headers=h, content=body)


async def test_s3_gateway_per_user_protocol_keys(s3_client):
    c, fake = s3_client
    admin_h = await _login(c)
    admin_id = int((await c.get("/api/auth/me", headers=admin_h)).json()["id"])

    cfg = (await c.get("/api/s3/config", headers=admin_h)).json()
    assert cfg["access_key_id"] == "pytest-gateway-ak"
    assert cfg["secret_access_key"] == "pytest-gateway-sk"
    assert cfg["storage_configured"] is True

    # 用管理员协议密钥 PUT：对象写入桶内纯路径 key，元数据归属管理员，外链用平台域名
    body = _make_png(seed=7)
    resp = await _s3_put(c, cfg["access_key_id"], cfg["secret_access_key"], "gateway.png", body)
    assert resp.status_code == 200, resp.text
    assert resp.headers["x-object-url"].startswith("http://cdn.test/")

    admin_phys = "gateway.png"
    assert ("img", admin_phys) in fake.objects
    files = (await c.get("/api/files?page=1&page_size=10", headers=admin_h)).json()
    assert files["total"] == 1
    assert files["items"][0]["object_key"] == admin_phys
    assert files["items"][0]["owner_id"] == str(admin_id)

    # GET 同一路径返回原内容
    h_get, p_get = _signed("GET", "http://test/s3/img/gateway.png", cfg["access_key_id"], cfg["secret_access_key"])
    got = await c.get(p_get, headers=h_get)
    assert got.status_code == 200 and got.content == body

    # 后端真实对象存储密钥绝不能作为网关协议密钥使用（中间层代理，非直连后端）
    real_h, real_p = _signed("PUT", "http://test/s3/img/real.png", "pytest-rustfs-ak", "pytest-rustfs-sk", body)
    assert (await c.put(real_p, headers=real_h, content=body)).status_code == 403

    # 注册新用户自动获得一对默认密钥；普通用户也可管理自己的 S3 密钥
    reg = await c.post("/api/auth/register", json={"username": "alice", "password": "alice12345"})
    assert reg.status_code == 200, reg.text
    alice_id = reg.json()["id"]
    lr = await c.post("/api/auth/login", data={"username": "alice", "password": "alice12345"})
    HA = {"Authorization": "Bearer " + lr.json()["access_token"]}

    acfg = (await c.get("/api/s3/config", headers=HA)).json()
    assert len(acfg["credentials"]) == 1
    k1 = acfg["credentials"][0]
    assert k1["access_key_id"] != cfg["access_key_id"]

    # 支持申请配置多对密钥，全局 AK/SK 均不重复
    r2 = await c.post("/api/s3/keys", headers=HA, json={"name": "第二对密钥"})
    assert r2.status_code == 200, r2.text
    k2 = r2.json()
    r3 = await c.post("/api/s3/keys", headers=HA, json={"name": "PicGo专用"})
    k3 = r3.json()
    aks = {k1["access_key_id"], k2["access_key_id"], k3["access_key_id"], cfg["access_key_id"]}
    sks = {k1["secret_access_key"], k2["secret_access_key"], k3["secret_access_key"], cfg["secret_access_key"]}
    assert len(aks) == 4 and len(sks) == 4
    assert k1["access_key_id"] not in {k["secret_access_key"] for k in (k1, k2, k3)}

    body2 = _make_png(seed=99)
    # 普通用户专属桶：config 只下发本人专属桶；写其他桶（img）403
    alice_b = f"u{alice_id}"
    assert acfg["default_bucket"] == alice_b and acfg["buckets"] == [alice_b]
    assert acfg["is_admin"] is False
    assert (await _s3_put(c, k2["access_key_id"], k2["secret_access_key"], "hack.png", body2, bucket="img")).status_code == 403

    # 同名 key 上传：Alice 写入自己的专属桶 u{alice_id}，不覆盖管理员在 img 桶里的同名对象
    r_alice = await _s3_put(c, k2["access_key_id"], k2["secret_access_key"], "gateway.png", body2, bucket=alice_b)
    assert r_alice.status_code == 200, r_alice.text
    assert fake.objects[(alice_b, "gateway.png")][0] == body2
    assert fake.objects[("img", admin_phys)][0] == body  # 管理员对象未被覆盖
    assert (alice_b, "u/" + alice_id + "/gateway.png") not in fake.objects

    # 大写 U{雪花ID} 别名兼容：用 U 开头路径 HEAD 同样 200
    hh, ph = _signed("HEAD", f"http://test/s3/U{alice_id}/gateway.png", k1["access_key_id"], k1["secret_access_key"])
    assert (await c.head(ph, headers=hh)).status_code == 200

    # 不同用户之间 S3 读/写隔离：Alice 访问平台桶/他人桶一律 403，本桶内不存在他人 key 返回 404
    admin_only = _make_png(seed=123)
    assert (await _s3_put(c, cfg["access_key_id"], cfg["secret_access_key"], "only-admin.png", admin_only)).status_code == 200
    for m in ("GET", "HEAD"):
        hh, pp = _signed(m, "http://test/s3/img/only-admin.png", k1["access_key_id"], k1["secret_access_key"])
        assert (await c.request(m, pp, headers=hh)).status_code == 403
        hh2, pp2 = _signed(m, f"http://test/s3/{alice_b}/only-admin.png", k1["access_key_id"], k1["secret_access_key"])
        assert (await c.request(m, pp2, headers=hh2)).status_code == 404
    dh, dp = _signed("DELETE", "http://test/s3/img/only-admin.png", k1["access_key_id"], k1["secret_access_key"])
    assert (await c.delete(dp, headers=dh)).status_code == 403
    assert ("img", "only-admin.png") in fake.objects  # 未被越权删除

    # public-read：不带签名的外链直接 GET/HEAD 可公开访问；但匿名不能列桶
    anon_get = await c.get("/s3/img/only-admin.png")
    assert anon_get.status_code == 200 and anon_get.content == admin_only
    assert (await c.head("/s3/img/only-admin.png")).status_code == 200
    assert (await c.get(f"/s3/{alice_b}/gateway.png")).content == body2
    assert (await c.get(f"/s3/{alice_b}?list-type=2")).status_code in (401, 403)

    # S3 冲突与去重规则：同 key 不同 MD5 → 409 且不覆盖；同 key 同 MD5 → 覆盖 200；不同 key 同 MD5 → 409 去重
    kc_body1 = _make_png(seed=301)
    kc_body2 = _make_png(seed=302)
    kc_ak, kc_sk = cfg["access_key_id"], cfg["secret_access_key"]
    assert (await _s3_put(c, kc_ak, kc_sk, "conflict/key.png", kc_body1)).status_code == 200
    r_kc = await _s3_put(c, kc_ak, kc_sk, "conflict/key.png", kc_body2)
    assert r_kc.status_code == 409
    assert r_kc.headers.get("x-minipic-key-conflict") == "true"
    gkc_h, gkc_p = _signed("GET", "http://test/s3/img/conflict/key.png", kc_ak, kc_sk)
    assert (await c.get(gkc_p, headers=gkc_h)).content == kc_body1  # 旧图未被覆盖
    assert (await _s3_put(c, kc_ak, kc_sk, "conflict/key.png", kc_body1)).status_code == 200
    r_md5 = await _s3_put(c, kc_ak, kc_sk, "conflict/other-name.png", kc_body1)
    assert r_md5.status_code == 409
    assert r_md5.headers.get("x-minipic-duplicate") == "true"

    # ListBuckets 普通用户只看到自己的专属桶
    lbh, lbp = _signed("GET", "http://test/s3", k1["access_key_id"], k1["secret_access_key"])
    alb = await c.get(lbp, headers=lbh)
    assert alb.status_code == 200 and f"<Name>{alice_b}</Name>" in alb.text and "<Name>img</Name>" not in alb.text

    # ListObjectsV2 只列本人专属桶内对象，key 即纯文件路径
    lh, lp = _signed("GET", f"http://test/s3/{alice_b}?list-type=2", k1["access_key_id"], k1["secret_access_key"])
    lr_list = await c.get(lp, headers=lh)
    assert lr_list.status_code == 200
    assert "gateway.png" in lr_list.text and f"u/{alice_id}/" not in lr_list.text
    assert "only-admin.png" not in lr_list.text

    # 轮换指定密钥：旧密钥立即 403，新密钥可用
    rotated = await c.post(f"/api/s3/keys/{k2['id']}/rotate", headers=HA)
    assert rotated.status_code == 200
    rk = rotated.json()
    assert rk["access_key_id"] != k2["access_key_id"]
    assert (await _s3_put(c, k2["access_key_id"], k2["secret_access_key"], "after-rotate.png", _make_png(seed=5), bucket=alice_b)).status_code == 403
    assert (await _s3_put(c, rk["access_key_id"], rk["secret_access_key"], "after-rotate.png", _make_png(seed=5), bucket=alice_b)).status_code == 200

    # 删除指定密钥后该密钥立即 403，同用户其他密钥不受影响
    assert (await c.delete(f"/api/s3/keys/{k3['id']}", headers=HA)).status_code == 200
    assert (await _s3_put(c, k3["access_key_id"], k3["secret_access_key"], "k3.png", _make_png(seed=6), bucket=alice_b)).status_code == 403
    assert (await _s3_put(c, k1["access_key_id"], k1["secret_access_key"], "k1.png", _make_png(seed=61), bucket=alice_b)).status_code == 200

    # 禁用用户后其所有网关密钥立即不可用（即使用有效签名也 403）
    assert (await c.put(f"/api/users/{alice_id}", headers=admin_h, json={"status": 0})).status_code == 200
    assert (await _s3_put(c, k1["access_key_id"], k1["secret_access_key"], "disabled.png", _make_png(seed=7), bucket=alice_b)).status_code == 403


async def test_s3_bucket_name_resolution_and_list_buckets(s3_client):
    """bucket 无需用户知道后端物理桶名：默认桶直接填、未知桶名容错落默认桶、可 ListBuckets。"""
    c, fake = s3_client
    admin_h = await _login(c)

    cfg = (await c.get("/api/s3/config", headers=admin_h)).json()
    default_bucket = cfg["default_bucket"]
    assert default_bucket == "img"
    assert "img" in [b["name"] for b in cfg["bucket_options"]]

    ak, sk = cfg["access_key_id"], cfg["secret_access_key"]

    # ListBuckets（GET /s3）可直接发现可用桶（未登记桶配置时列出存储端真实桶）
    h, p = _signed("GET", "http://test/s3", ak, sk)
    lb = await c.get(p, headers=h)
    assert lb.status_code == 200 and "ListAllMyBucketsResult" in lb.text
    assert "<Name>img</Name>" in lb.text and "<Name>backups</Name>" in lb.text

    # 存储端真实存在的桶（即使未在平台「存储桶」页登记）按填写的桶名原样写入，
    # 不能被当成未知桶名映射到默认桶（回归：填 img 却传到默认桶 cover）
    exist_body = _make_png(seed=43)
    h, p = _signed("PUT", "http://test/s3/backups/bak/pic.png", ak, sk, exist_body, {"content-type": "image/png"})
    r_exist = await c.put(p, headers=h, content=exist_body)
    assert r_exist.status_code == 200, r_exist.text
    assert ("backups", "bak/pic.png") in fake.objects
    assert ("img", "bak/pic.png") not in fake.objects

    # 客户端随便填一个未知桶名 my-custom-pic，自动落入平台默认桶 img
    body = _make_png(seed=42)
    h, p = _signed("PUT", "http://test/s3/my-custom-pic/any/pic.png", ak, sk, body, {"content-type": "image/png"})
    r = await c.put(p, headers=h, content=body)
    assert r.status_code == 200, r.text
    phys = "any/pic.png"
    assert ("img", phys) in fake.objects
    assert ("my-custom-pic", phys) not in fake.objects

    # 用别名桶读回同一张图；HeadBucket 也 200
    h, p = _signed("GET", "http://test/s3/my-custom-pic/any/pic.png", ak, sk)
    got = await c.get(p, headers=h)
    assert got.status_code == 200 and got.content == body
    hh, ph = _signed("HEAD", "http://test/s3/my-custom-pic", ak, sk)
    assert (await c.head(ph, headers=hh)).status_code == 200

    # 管理员显式停用的桶拒绝上传（403）
    # 直接落库停用桶验证开关语义
    from app.db.base import AsyncSessionLocal
    from app.db.models import StorageBucket
    from app.utils.snowflake import gen_id
    async with AsyncSessionLocal() as s:
        s.add(StorageBucket(id=gen_id(), name="disabled-bucket", is_default=0, enabled=0))
        await s.commit()
    h, p = _signed("PUT", "http://test/s3/disabled-bucket/x.png", ak, sk, body)
    assert (await c.put(p, headers=h, content=body)).status_code == 403


def _signed_virtual(
    method: str,
    host: str,
    path: str,
    ak: str,
    sk: str,
    body: bytes = b"",
    extra_headers: dict | None = None,
) -> tuple[dict, str]:
    """按 Virtual Hosted Style 签名：URL 为 http://{bucket}.{suffix}{path}，Host 头即桶子域名。"""
    headers = dict(extra_headers or {})
    if body:
        headers["x-amz-content-sha256"] = hashlib.sha256(body).hexdigest()
    req = AWSRequest(method=method, url=f"http://{host}{path}", data=body, headers=headers)
    S3SigV4Auth(Credentials(access_key=ak, secret_key=sk), "s3", "us-east-1").add_auth(req)
    prepared = req.prepare()
    parts = urlsplit(prepared.url)
    out = {k: v for k, v in prepared.headers.items()}
    out["Host"] = host
    target = parts.path + (("?" + parts.query) if parts.query else "")
    return out, target


async def test_s3_virtual_hosted_style(s3_client, monkeypatch):
    """Virtual Hosted Style：{bucket}.s3.test/{key} 自动改写为 /s3/{bucket}/{key} 并正常验签。"""
    from app.config import settings

    monkeypatch.setattr(settings, "S3_VIRTUAL_HOST_SUFFIX", "s3.test")
    c, fake = s3_client
    admin_h = await _login(c)
    cfg = (await c.get("/api/s3/config", headers=admin_h)).json()
    assert cfg["virtual_host_suffix"] == "s3.test"
    ak, sk = cfg["access_key_id"], cfg["secret_access_key"]

    # PUT：签名路径是 /2026/vh.png，Host 为 img.s3.test
    body = _make_png(seed=21)
    h, target = _signed_virtual("PUT", "img.s3.test", "/2026/vh.png", ak, sk, body, {"content-type": "image/png"})
    resp = await c.put(target, headers=h, content=body)
    assert resp.status_code == 200, resp.text
    assert ("img", "2026/vh.png") in fake.objects

    # 匿名公开读：虚拟主机路径同样免登录可访问
    anon = await c.get("/2026/vh.png", headers={"Host": "img.s3.test"})
    assert anon.status_code == 200 and anon.content == body

    # 签名 GET 也通过（原始路径 /2026/vh.png 参与验签）
    h2, target2 = _signed_virtual("GET", "img.s3.test", "/2026/vh.png", ak, sk)
    got = await c.get(target2, headers=h2)
    assert got.status_code == 200 and got.content == body

    # 桶级操作：HEAD / → HeadBucket，GET /?list-type=2 → ListObjectsV2
    h3, target3 = _signed_virtual("HEAD", "img.s3.test", "/", ak, sk)
    assert (await c.head(target3, headers=h3)).status_code == 200
    h4, target4 = _signed_virtual("GET", "img.s3.test", "/?list-type=2&prefix=2026", ak, sk)
    listed = await c.get(target4, headers=h4)
    assert listed.status_code == 200 and "2026/vh.png" in listed.text

    # Nginx 已改写为 /s3/... 时不再重复加桶前缀，X-Original-URI 照常用于验签
    h5, _ = _signed_virtual("GET", "img.s3.test", "/2026/vh.png", ak, sk)
    r5 = await c.get("/s3/img/2026/vh.png", headers={**h5, "X-Original-URI": "/2026/vh.png"})
    assert r5.status_code == 200 and r5.content == body

    # 非虚拟主机域名与多级子域名不受影响
    assert (await c.get("/healthz", headers={"Host": "www.example.com"})).status_code == 200
    assert (await c.get("/healthz", headers={"Host": "a.b.s3.test"})).status_code == 200
