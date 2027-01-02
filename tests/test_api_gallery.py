"""端到端接口冒烟测试（ASGI 内存调用，存储端使用内存 mock）。

覆盖核心业务闭环：登录 → 上传图片并生成派生版本 → 派生版本访问 →
存储桶管理 → 相册 / 收藏 → 删除清理。
"""
import io

import pytest
from httpx import ASGITransport, AsyncClient
from PIL import Image


class FakeStorage:
    """内存 S3：配合 monkeypatch 替换 rustfs 模块的网络调用。"""

    def __init__(self):
        self.objects: dict[tuple[str | None, str], tuple[bytes, str | None]] = {}
        self.metadata: dict[tuple[str | None, str], dict[str, str]] = {}
        self.body_reads: list[tuple[str | None, str, tuple | None]] = []
        self.buckets = ["img", "backups"]

    async def list_buckets(self, owner_id=None):
        return [{"name": name, "creation_date": None} for name in self.buckets]

    async def create_bucket(self, name, owner_id=None):
        from fastapi import HTTPException

        if name in self.buckets:
            raise HTTPException(status_code=409, detail="bucket exists")
        self.buckets.append(name)
        return True

    async def upload_bytes(self, data, object_key, content_type=None, acl=None, bucket=None, owner_id=None, metadata=None):
        self.objects[(bucket, object_key)] = (data, content_type)
        self.metadata[(bucket, object_key)] = {str(k).lower(): str(v) for k, v in (metadata or {}).items()}
        return "d41d8cd98f00b204e9800998ecf8427e"

    async def copy_object(self, src_key, dst_key, bucket=None, content_type=None, acl=None, owner_id=None, metadata=None):
        from fastapi import HTTPException

        if (bucket, src_key) not in self.objects:
            raise HTTPException(status_code=404, detail="Not Found")
        data, ctype = self.objects[(bucket, src_key)]
        self.objects[(bucket, dst_key)] = (data, content_type or ctype)
        merged = dict(self.metadata.get((bucket, src_key), {}))
        merged.update({str(k).lower(): str(v) for k, v in (metadata or {}).items()})
        self.metadata[(bucket, dst_key)] = merged
        return "d41d8cd98f00b204e9800998ecf8427e"

    async def head_object(self, object_key, bucket=None, owner_id=None):
        from fastapi import HTTPException

        if (bucket, object_key) not in self.objects:
            raise HTTPException(status_code=404, detail="Not Found")
        data, ctype = self.objects[(bucket, object_key)]
        return {
            "ContentLength": len(data),
            "ContentType": ctype,
            "ETag": '"d41d8cd98f00b204e9800998ecf8427e"',
            "Metadata": dict(self.metadata.get((bucket, object_key), {})),
        }

    async def iter_object(self, object_key, bucket=None, byte_range=None, owner_id=None):
        from fastapi import HTTPException

        if (bucket, object_key) not in self.objects:
            raise HTTPException(status_code=404, detail="Not Found")
        self.body_reads.append((bucket, object_key, byte_range))
        data = self.objects[(bucket, object_key)][0]
        if byte_range is not None:
            start, end = byte_range
            data = data[start : end + 1]
        yield data

    async def delete_object(self, object_key, bucket=None, owner_id=None):
        self.objects.pop((bucket, object_key), None)
        self.metadata.pop((bucket, object_key), None)

    async def list_objects(self, bucket, prefix="", owner_id=None):
        out = []
        for (b, k), (data, _ctype) in self.objects.items():
            if b == bucket and k.startswith(prefix or ""):
                out.append(
                    {
                        "key": k,
                        "size": len(data),
                        "etag": "d41d8cd98f00b204e9800998ecf8427e",
                        "last_modified": None,
                    }
                )
        return out

    async def iter_objects(self, bucket, prefix="", owner_id=None):
        for obj in await self.list_objects(bucket, prefix=prefix, owner_id=owner_id):
            yield obj


def _make_png(width=240, height=120, seed=0):
    im = Image.new("RGB", (width, height))
    px = im.load()
    for y in range(height):
        for x in range(width):
            px[x, y] = ((x * 3 + seed) % 256, (y * 5) % 256, (x + y) % 256)
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture()
async def client(monkeypatch):
    fake = FakeStorage()
    from app.clients import rustfs

    monkeypatch.setattr(rustfs, "list_buckets", fake.list_buckets)
    monkeypatch.setattr(rustfs, "create_bucket", fake.create_bucket)
    monkeypatch.setattr(rustfs, "upload_bytes", fake.upload_bytes)
    monkeypatch.setattr(rustfs, "copy_object", fake.copy_object)
    monkeypatch.setattr(rustfs, "head_object", fake.head_object)
    monkeypatch.setattr(rustfs, "iter_object", fake.iter_object)
    monkeypatch.setattr(rustfs, "delete_object", fake.delete_object)

    # 清空数据库文件，保证每个用例从干净数据库启动（含初始管理员）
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
    # 释放数据库连接，便于 Windows 下清理临时 SQLite 文件
    await engine.dispose()


async def _login(client: AsyncClient) -> dict:
    resp = await client.post(
        "/api/auth/login", data={"username": "admin", "password": "pytest-admin-pw"}
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def _upload(
    client: AsyncClient, headers: dict, bucket: str | None = None, name="pic.png", seed=0
):
    data = {"bucket": bucket} if bucket else None
    return await client.post(
        "/api/files/upload",
        headers=headers,
        files={"file": (name, _make_png(seed=seed), "image/png")},
        data=data,
    )


async def test_gallery_core_flow(client):
    c, _fake = client

    assert (await c.get("/healthz")).json()["status"] == "ok"
    ready = await c.get("/readyz")
    assert ready.status_code == 200 and ready.json()["storage"] is True

    H = await _login(c)

    # 1) 上传图片 → 后台生成缩略图并可通过 /v 访问
    resp = await _upload(c, H, "img")
    assert resp.status_code == 200, resp.text
    f1 = resp.json()
    assert f1["bucket"] == "img"
    assert f1["url"].startswith("http://cdn.test/img/")

    variants = await c.get(f"/api/files/{f1['id']}/variants", headers=H)
    kinds = {v["variant"] for v in variants.json()}
    assert "thumb" in kinds

    thumb = await c.get(f"/v/{f1['id']}/thumb")
    assert thumb.status_code == 200 and thumb.headers["content-type"].startswith("image/webp")
    assert (await c.get(f"/v/{f1['id']}/unknown")).status_code == 404

    # 2) 站点设置：图片处理字段可读写且带范围校验
    site = (await c.get("/api/settings/site", headers=H)).json()
    assert "thumb_max_width" in site and "compress_quality" in site
    bad = dict(site, thumb_max_width=0)
    assert (await c.put("/api/settings/site", headers=H, json=bad)).status_code == 422
    ok_body = dict(site, thumb_max_width=320)
    assert (await c.put("/api/settings/site", headers=H, json=ok_body)).status_code == 200
    await c.put("/api/settings/site", headers=H, json=site)

    # 3) 存储桶管理
    buckets = {b["name"]: b for b in (await c.get("/api/buckets", headers=H)).json()}
    assert {"img", "backups"} <= set(buckets)
    created = await c.post("/api/buckets", headers=H, json={"name": "photos", "label": "相册桶"})
    assert created.status_code == 200 and created.json()["has_config"] is True
    assert (await c.post("/api/buckets", headers=H, json={"name": "photos"})).status_code == 409
    updated = await c.put(
        "/api/buckets/img", headers=H, json={"label": "主图桶", "is_default": True, "enabled": True}
    )
    assert updated.json()["is_default"] is True
    await c.put("/api/buckets/photos", headers=H, json={"is_default": True, "enabled": True})
    defaults = [b["name"] for b in (await c.get("/api/buckets", headers=H)).json() if b["is_default"]]
    assert defaults == ["photos"]
    await c.put("/api/buckets/backups", headers=H, json={"enabled": False})
    disabled_upload = await _upload(c, H, "backups")
    assert disabled_upload.status_code == 400

    # 4) 再上传一张图片，外链按输出 URL 模板生成
    f2 = (await _upload(c, H, "img", seed=1)).json()
    assert f2["url"].startswith("http://cdn.test/")

    # 5) 相册
    album = (await c.post("/api/albums", headers=H, json={"name": "旅行"})).json()
    aid = album["id"]
    added = await c.post(
        f"/api/albums/{aid}/items", headers=H, json={"file_ids": [f1["id"], f2["id"], f1["id"]]}
    )
    assert added.status_code == 200 and added.json()["item_count"] == 2
    detail = (await c.get(f"/api/albums/{aid}", headers=H)).json()
    assert {i["id"] for i in detail["items"]} == {f1["id"], f2["id"]}
    assert detail["cover_file_id"] == f1["id"]
    assert (await c.delete(f"/api/albums/{aid}/items/{f1['id']}", headers=H)).status_code == 200
    detail = (await c.get(f"/api/albums/{aid}", headers=H)).json()
    assert [i["id"] for i in detail["items"]] == [f2["id"]]
    assert detail["cover_file_id"] == f2["id"]
    assert (await c.delete(f"/api/albums/{aid}", headers=H)).status_code == 200

    # 6) 收藏
    assert (await c.post("/api/favorites", headers=H, json={"file_id": f1["id"]})).status_code == 200
    fav_ids = (await c.get("/api/favorites/ids", headers=H)).json()["file_ids"]
    assert f1["id"] in fav_ids
    fav_page = (await c.get("/api/favorites?page=1&page_size=10", headers=H)).json()
    assert fav_page["total"] == 1 and fav_page["items"][0]["id"] == f1["id"]
    overview = (await c.get("/api/dashboard/overview", headers=H)).json()
    assert "album_count" in overview and "favorite_count" in overview
    assert (await c.delete(f"/api/favorites/{f1['id']}", headers=H)).status_code == 200

    # 7) 删除 = 移入回收站（软删除）：公开访问立即 404，可恢复，彻底删除才清理派生版本
    assert (await c.delete(f"/api/files/{f1['id']}", headers=H)).status_code == 200
    assert (await c.get(f"/v/{f1['id']}/thumb")).status_code == 404
    trash = (await c.get("/api/files/trash?page=1&page_size=10", headers=H)).json()
    assert any(i["id"] == f1["id"] and i["deleted_at"] for i in trash["items"])
    impact = (await c.get(f"/api/files/{f2['id']}/impact", headers=H)).json()
    assert "albums" in impact and "retention_days" in impact
    restored = await c.post(f"/api/files/{f1['id']}/restore", headers=H)
    assert restored.status_code == 200 and restored.json()["status"] == 1
    assert (await c.get(f"/v/{f1['id']}/thumb")).status_code == 200
    # 再次删除后彻底清理：对象、派生、元数据全部删除
    assert (await c.delete(f"/api/files/{f1['id']}", headers=H)).status_code == 200
    purged = await c.delete(f"/api/files/{f1['id']}/purge", headers=H)
    assert purged.status_code == 200, purged.text
    after = await c.get(f"/api/files/{f1['id']}/variants", headers=H)
    assert after.status_code == 404
    assert (await c.get(f"/api/files/{f1['id']}", headers=H)).status_code == 404
    assert (await c.get(f"/v/{f1['id']}/thumb")).status_code == 404

    # 8) 未登录访问受保护接口
    assert (await c.get("/api/buckets")).status_code == 401


async def test_s3_gateway_admin_config_and_rotate(client):
    """S3 管理：接入信息接口 + 密钥轮换后旧密钥立即失效。"""
    c, _fake = client
    H = await _login(c)

    resp = await c.get("/api/s3/config", headers=H)
    assert resp.status_code == 200, resp.text
    cfg = resp.json()
    assert cfg["endpoint"] == "http://test/s3"
    assert cfg["access_key_id"] == "pytest-gateway-ak"
    assert cfg["secret_access_key"] == "pytest-gateway-sk"
    assert cfg["addressing_style"] == "path"
    assert cfg["region"] == "us-east-1"
    assert "img" in cfg["buckets"] and "backups" in cfg["buckets"]
    assert cfg["default_bucket"] == "img"  # 未显式配置时回退存储端第一个可用桶，前端直接展示给用户

    rotated = await c.post("/api/s3/credentials/rotate", headers=H)
    assert rotated.status_code == 200, rotated.text
    new = rotated.json()
    assert new["access_key_id"].startswith("MRF")
    assert new["access_key_id"] != "pytest-gateway-ak"
    assert len(new["secret_access_key"]) >= 30
    assert new["updated_by"] == "admin"

    from app.auth import sigv4

    assert sigv4._secret_for_key("pytest-gateway-ak") is None
    assert sigv4._secret_for_key(new["access_key_id"]) == new["secret_access_key"]

    cfg2 = (await c.get("/api/s3/config", headers=H)).json()
    assert cfg2["access_key_id"] == new["access_key_id"]
    assert cfg2["secret_access_key"] == new["secret_access_key"]
    assert cfg2["updated_by"] == "admin"


async def test_proxy_plain_compression_strategies(client):
    """图片代理：/proxy/plain 访问、处理指令、缓存、ETag、签名与回源端点。"""
    c, fake = client
    H = await _login(c)
    fake.objects[("img", "2024/demo.png")] = (_make_png(400, 200), "image/png")

    # 默认策略（均衡：auto + webp 协商）→ 输出 webp
    r = await c.get(
        "/proxy/plain/img/2024/demo.png",
        headers={"Accept": "image/webp,*/*"},
    )
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "image/webp"
    assert r.headers["x-proxy-engine"] == "builtin"
    with Image.open(io.BytesIO(r.content)) as im:
        assert im.format == "WEBP" and im.size == (400, 200)
    etag = r.headers["etag"]
    # 同参数再次请求命中内存缓存
    r2 = await c.get(
        "/proxy/plain/img/2024/demo.png",
        headers={"Accept": "image/webp,*/*"},
    )
    assert r2.headers["x-proxy-cache"] == "HIT"
    # If-None-Match 返回 304
    r304 = await c.get(
        "/proxy/plain/img/2024/demo.png",
        headers={"Accept": "image/webp,*/*", "If-None-Match": etag},
    )
    assert r304.status_code == 304 and r304.content == b""

    # 指令：宽 100 + jpeg
    r3 = await c.get("/proxy/plain/w:100/f:jpeg/img/2024/demo.png")
    assert r3.status_code == 200 and r3.headers["content-type"] == "image/jpeg"
    with Image.open(io.BytesIO(r3.content)) as im:
        assert im.format == "JPEG" and im.size == (100, 50)

    # 指令：fill 裁剪 100x100
    r4 = await c.get("/proxy/plain/rs:fill:100:100/f:png/img/2024/demo.png")
    assert r4.status_code == 200 and r4.headers["content-type"] == "image/png"
    with Image.open(io.BytesIO(r4.content)) as im:
        assert im.size == (100, 100)

    # 参数校验 / 不存在对象
    assert (await c.get("/proxy/plain/f:avif/img/2024/demo.png")).status_code == 400
    assert (await c.get("/proxy/nope/img/2024/demo.png")).status_code == 400
    assert (await c.get("/proxy/plain/img/2024/missing.png")).status_code == 404

    # 切换压缩策略为「省流量」→ webp 72 1280，且 preset 覆盖策略字段
    body = {
        "hotlink_enabled": False,
        "image_process_enabled": True,
        "proxy_enabled": True,
        "proxy_engine": "builtin",
        "proxy_preset": "traffic",
        "proxy_format": "auto",
        "proxy_quality": 82,
        "proxy_max_width": 1920,
    }
    rs = await c.put("/api/settings/site", headers=H, json=body)
    assert rs.status_code == 200, rs.text
    data = rs.json()
    assert data["proxy_preset"] == "traffic"
    assert data["proxy_format"] == "webp" and data["proxy_quality"] == 72
    assert data["proxy_max_width"] == 1280
    r5 = await c.get("/proxy/plain/img/2024/demo.png")
    assert r5.headers["content-type"] == "image/webp"

    # 签名模式：未配置签名密钥时拒绝；配置后可用
    body2 = {**body, "proxy_preset": "custom", "proxy_format": "webp", "proxy_quality": 80,
             "proxy_max_width": 1000, "proxy_sign_key": "k1", "proxy_sign_salt": "s1"}
    assert (await c.put("/api/settings/site", headers=H, json=body2)).status_code == 200
    assert (await c.get(f"/proxy/sig/{'0' * 40}/img/2024/demo.png")).status_code == 403
    from app.services import proxy_service, site_config

    cfg = site_config.get_site_config()
    sig = proxy_service.sign_local_path("img/2024/demo.png", cfg)
    ok = await c.get(f"/proxy/sig/{sig}/img/2024/demo.png")
    assert ok.status_code == 200 and ok.headers["content-type"] == "image/webp"

    # 外部 imgproxy 回源端点：签名有效返回原图，过期/错误签名 403
    exp = int(__import__("time").time()) + 60
    ssig = proxy_service.build_source_signature("img", "2024/demo.png", exp, cfg)
    src = await c.get(f"/proxy/src/img/2024/demo.png?exp={exp}&sig={ssig}")
    assert src.status_code == 200 and src.headers["content-type"] == "image/png"
    assert src.content == fake.objects[("img", "2024/demo.png")][0]
    assert (await c.get("/proxy/src/img/2024/demo.png?exp=%d&sig=bad" % exp)).status_code == 403

    # 关闭代理 → 503
    body3 = {**body2, "proxy_enabled": False}
    assert (await c.put("/api/settings/site", headers=H, json=body3)).status_code == 200
    assert (await c.get("/proxy/plain/img/2024/demo.png")).status_code == 503

    # 外部引擎校验：需要填写 http(s) 地址
    body4 = {**body2, "proxy_engine": "imgproxy", "proxy_imgproxy_url": ""}
    assert (await c.put("/api/settings/site", headers=H, json=body4)).status_code == 400
    body5 = {**body2, "proxy_engine": "imgproxy", "proxy_imgproxy_url": "http://imgproxy:8080"}
    r6 = await c.put("/api/settings/site", headers=H, json=body5)
    assert r6.status_code == 200 and r6.json()["proxy_engine"] == "imgproxy"
    assert r6.json()["proxy_presets"]["balanced"]["quality"] == 82


async def test_site_identity_and_smtp_settings(client):
    """系统设置：站点名称 / Logo / SMTP 配置保存、密码不回传且留空保持不变。"""
    c, _fake = client
    H = await _login(c)

    info = (await c.get("/api/site/info")).json()
    assert info["site_name"] == "MiniPic"
    assert info["email_verify_enabled"] is False

    logo = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
    body = {
        "site_name": "我的图床",
        "site_subtitle": "MY PIC",
        "site_logo": logo,
        "smtp_enabled": True,
        "smtp_host": "smtp.example.com",
        "smtp_port": 465,
        "smtp_username": "mailer@example.com",
        "smtp_password": "smtp-secret-password",
        "smtp_encryption": "ssl",
        "smtp_from_email": "mailer@example.com",
        "smtp_from_name": "图床通知",
    }
    saved = await c.put("/api/settings/site", headers=H, json=body)
    assert saved.status_code == 200, saved.text
    data = saved.json()
    assert data["site_name"] == "我的图床"
    assert data["site_subtitle"] == "MY PIC"
    assert data["site_logo"] == logo
    assert data["smtp_enabled"] is True
    assert data["smtp_password_set"] is True
    assert data["email_verify_enabled"] is True
    assert "smtp_password" not in data

    info = (await c.get("/api/site/info")).json()
    assert info["site_name"] == "我的图床"
    assert info["site_subtitle"] == "MY PIC"
    assert info["site_logo"] == logo
    assert info["email_verify_enabled"] is True

    # 留空密码不覆盖已保存密码
    body2 = {**body, "site_name": "新名称", "smtp_password": None}
    saved2 = await c.put("/api/settings/site", headers=H, json=body2)
    assert saved2.status_code == 200, saved2.text
    assert saved2.json()["site_name"] == "新名称"
    assert saved2.json()["smtp_password_set"] is True

    # 开启邮件服务但缺少发件邮箱应拒绝
    bad = await c.put(
        "/api/settings/site",
        headers=H,
        json={**body, "smtp_from_email": ""},
    )
    assert bad.status_code == 400


async def test_site_footer_customization(client):
    """系统设置：页脚显示开关、自定义文案与占位符渲染。"""
    c, _fake = client
    H = await _login(c)

    info = (await c.get("/api/site/info")).json()
    assert info["site_footer_enabled"] is True
    assert info["site_footer"] == ""
    assert "开源共建" in info["site_footer_text"]
    assert "MiniPic" in info["site_footer_text"]

    body = {
        "site_name": "我的图床",
        "site_footer_enabled": True,
        "site_footer": '© {year} <span style="color:#6366f1;">{site_name}</span> · <a href="https://beian.miit.gov.cn" target="_blank">备案</a>',
    }
    saved = await c.put("/api/settings/site", headers=H, json=body)
    assert saved.status_code == 200, saved.text
    assert saved.json()["site_footer"] == body["site_footer"]
    assert saved.json()["site_footer_enabled"] is True

    info = (await c.get("/api/site/info")).json()
    assert info["site_footer"] == body["site_footer"]
    assert "<span" in info["site_footer_text"]
    assert '<a href="https://beian.miit.gov.cn"' in info["site_footer_text"]
    assert "我的图床" in info["site_footer_text"]
    assert "{year}" not in info["site_footer_text"]
    assert "{site_name}" not in info["site_footer_text"]

    # 站点名称中的特殊字符替换进 HTML 模板时需转义
    long_footer = "© {year} " + "<span>·</span>" * 300
    saved_long = await c.put(
        "/api/settings/site", headers=H, json={**body, "site_footer": long_footer}
    )
    assert saved_long.status_code == 200, saved_long.text

    too_long = await c.put(
        "/api/settings/site", headers=H, json={**body, "site_footer": "a" * 5001}
    )
    assert too_long.status_code == 422

    saved2 = await c.put(
        "/api/settings/site", headers=H, json={**body, "site_footer_enabled": False}
    )
    assert saved2.status_code == 200, saved2.text
    assert saved2.json()["site_footer_enabled"] is False
    info = (await c.get("/api/site/info")).json()
    assert info["site_footer_enabled"] is False
    assert info["site_footer_text"] == ""


async def test_email_code_registration(client, monkeypatch):
    """邮箱验证码注册：未启用时不可发送；启用后发码、校验、注册、防重发与一次性。"""
    c, _fake = client
    H = await _login(c)

    # 未启用邮件服务时发送验证码被拒绝
    r = await c.post("/api/auth/send-code", json={"email": "newuser@example.com"})
    assert r.status_code == 400

    saved = await c.put(
        "/api/settings/site",
        headers=H,
        json={
            "smtp_enabled": True,
            "smtp_host": "smtp.example.com",
            "smtp_port": 465,
            "smtp_username": "mailer@example.com",
            "smtp_password": "secret",
            "smtp_encryption": "ssl",
            "smtp_from_email": "mailer@example.com",
        },
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["email_verify_enabled"] is True

    sent: list[tuple[str, str]] = []
    from app.services import mail_service

    async def fake_send(cfg, to_email, code, minutes=10):
        sent.append((to_email, code))

    monkeypatch.setattr(mail_service, "send_verification_code", fake_send)

    r = await c.post("/api/auth/send-code", json={"email": "NewUser@Example.com"})
    assert r.status_code == 200, r.text
    assert len(sent) == 1
    email, code = sent[0]
    assert email == "newuser@example.com"
    assert len(code) == 6 and code.isdigit()

    # 60 秒内重发被限流
    again = await c.post("/api/auth/send-code", json={"email": "newuser@example.com"})
    assert again.status_code == 429

    # 启用邮箱验证后，注册缺邮箱 / 缺验证码 / 错验证码均失败
    reg = await c.post(
        "/api/auth/register",
        json={"username": "mailuser1", "password": "password123"},
    )
    assert reg.status_code == 400
    reg = await c.post(
        "/api/auth/register",
        json={
            "username": "mailuser1",
            "password": "password123",
            "email": "newuser@example.com",
            "code": "000000" if code != "000000" else "111111",
        },
    )
    assert reg.status_code == 400

    # 正确验证码注册成功，邮箱随用户保存
    reg = await c.post(
        "/api/auth/register",
        json={
            "username": "mailuser1",
            "password": "password123",
            "email": "newuser@example.com",
            "code": code,
        },
    )
    assert reg.status_code == 200, reg.text
    assert reg.json()["email"] == "newuser@example.com"

    # 验证码一次性：重复使用失败
    reg2 = await c.post(
        "/api/auth/register",
        json={
            "username": "mailuser2",
            "password": "password123",
            "email": "newuser@example.com",
            "code": code,
        },
    )
    assert reg2.status_code == 400

    # 已注册邮箱不能再发送验证码
    r = await c.post("/api/auth/send-code", json={"email": "newuser@example.com"})
    assert r.status_code == 400


async def test_email_test_endpoint(client, monkeypatch):
    """系统设置：测试邮件发送接口调用 SMTP 发信。"""
    c, _fake = client
    H = await _login(c)

    # 未开启时拒绝
    r = await c.post("/api/settings/email/test", headers=H, json={"to_email": "a@example.com"})
    assert r.status_code == 400

    saved = await c.put(
        "/api/settings/site",
        headers=H,
        json={
            "smtp_enabled": True,
            "smtp_host": "smtp.example.com",
            "smtp_port": 465,
            "smtp_username": "mailer@example.com",
            "smtp_password": "secret",
            "smtp_encryption": "ssl",
            "smtp_from_email": "mailer@example.com",
        },
    )
    assert saved.status_code == 200, saved.text

    sent: list[str] = []
    from app.services import mail_service

    async def fake_test(cfg, to_email):
        sent.append(to_email)

    monkeypatch.setattr(mail_service, "send_test_mail", fake_test)
    r = await c.post("/api/settings/email/test", headers=H, json={"to_email": "a@example.com"})
    assert r.status_code == 200, r.text
    assert sent == ["a@example.com"]


async def test_email_only_registration_and_login(client, monkeypatch):
    """邮箱注册：无需用户名，用户名自动取邮箱，且可直接用邮箱登录。"""
    c, _fake = client
    H = await _login(c)
    saved = await c.put(
        "/api/settings/site",
        headers=H,
        json={
            "smtp_enabled": True,
            "smtp_host": "smtp.example.com",
            "smtp_port": 465,
            "smtp_username": "mailer@example.com",
            "smtp_password": "secret",
            "smtp_encryption": "ssl",
            "smtp_from_email": "mailer@example.com",
        },
    )
    assert saved.status_code == 200, saved.text

    sent: list[tuple[str, str]] = []
    from app.services import mail_service

    async def fake_send(cfg, to_email, code, minutes=10):
        sent.append((to_email, code))

    monkeypatch.setattr(mail_service, "send_verification_code", fake_send)

    email = "onlymail@example.com"
    r = await c.post("/api/auth/send-code", json={"email": email})
    assert r.status_code == 200, r.text
    _, code = sent[-1]

    reg = await c.post(
        "/api/auth/register",
        json={"password": "password123", "email": email, "code": code},
    )
    assert reg.status_code == 200, reg.text
    body = reg.json()
    assert body["username"] == email
    assert body["email"] == email

    login = await c.post(
        "/api/auth/login",
        data={"username": email, "password": "password123"},
    )
    assert login.status_code == 200, login.text
    assert login.json().get("access_token")


async def _enable_smtp(c, H):
    saved = await c.put(
        "/api/settings/site",
        headers=H,
        json={
            "smtp_enabled": True,
            "smtp_host": "smtp.example.com",
            "smtp_port": 465,
            "smtp_username": "mailer@example.com",
            "smtp_password": "secret",
            "smtp_encryption": "ssl",
            "smtp_from_email": "mailer@example.com",
        },
    )
    assert saved.status_code == 200, saved.text


async def _register_email_user(c, email, password, monkeypatch):
    from app.services import mail_service

    sent: list[str] = []

    async def fake_send(cfg, to_email, code, minutes=10):
        sent.append(code)

    monkeypatch.setattr(mail_service, "send_verification_code", fake_send)
    r = await c.post("/api/auth/send-code", json={"email": email})
    assert r.status_code == 200, r.text
    code = sent[-1]
    reg = await c.post(
        "/api/auth/register",
        json={"email": email, "code": code, "password": password},
    )
    assert reg.status_code == 200, reg.text
    return code


async def test_login_captcha_required(client, monkeypatch):
    """登录图形验证码：缺失/错误拒绝，一次性使用，正确后登录成功。"""
    c, _fake = client
    from app.auth import captcha
    from app.config import settings

    monkeypatch.setattr(settings, "CAPTCHA_ENABLED", True)

    info = (await c.get("/api/auth/captcha")).json()
    assert info["captcha_id"] and info["image"].startswith("data:image/png;base64,")

    r = await c.post("/api/auth/login", data={"username": "admin", "password": "pytest-admin-pw"})
    assert r.status_code == 400
    assert "验证码" in r.json()["detail"]

    cid, code, _ = captcha.create_captcha()
    r = await c.post(
        "/api/auth/login",
        data={
            "username": "admin",
            "password": "pytest-admin-pw",
            "captcha_id": cid,
            "captcha_code": "ZZZZ",
        },
    )
    assert r.status_code == 400

    # 同一个 captcha_id 已作废，即使填对也不能复用
    r = await c.post(
        "/api/auth/login",
        data={
            "username": "admin",
            "password": "pytest-admin-pw",
            "captcha_id": cid,
            "captcha_code": code,
        },
    )
    assert r.status_code == 400

    cid2, code2, _ = captcha.create_captcha()
    r = await c.post(
        "/api/auth/login",
        data={
            "username": "admin",
            "password": "pytest-admin-pw",
            "captcha_id": cid2,
            "captcha_code": code2.lower(),
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["access_token"]


async def test_email_code_login_after_three_failures(client, monkeypatch):
    """密码连续失败 3 次后改为邮箱验证码登录，登录后凭票据免原密码改密。"""
    c, _fake = client
    H = await _login(c)
    await _enable_smtp(c, H)
    email = "lockme@example.com"
    await _register_email_user(c, email, "oldpass123", monkeypatch)

    # 前两次密码错误仍为 401，第三次触发邮箱验证码登录
    for _ in range(2):
        r = await c.post("/api/auth/login", data={"username": email, "password": "wrong-pass"})
        assert r.status_code == 401
    r = await c.post("/api/auth/login", data={"username": email, "password": "wrong-pass"})
    assert r.status_code == 403
    detail = r.json()["detail"]
    assert detail["email_verify_required"] is True
    assert detail["email_masked"].startswith("lo***") and detail["email_masked"].endswith("@example.com")

    # 失败达到 3 次后，即使密码正确也必须走邮箱验证码
    r = await c.post("/api/auth/login", data={"username": email, "password": "oldpass123"})
    assert r.status_code == 403

    sent: list[str] = []
    from app.services import mail_service

    async def fake_login_code(cfg, to_email, code, minutes=10):
        sent.append(code)

    monkeypatch.setattr(mail_service, "send_login_code", fake_login_code)

    r = await c.post("/api/auth/send-login-code", json={"email": email, "username": email})
    assert r.status_code == 200, r.text
    login_code = sent[-1]

    r = await c.post(
        "/api/auth/login-by-code",
        json={"email": email, "code": "000000" if login_code != "000000" else "111111", "username": email},
    )
    assert r.status_code == 400

    r = await c.post(
        "/api/auth/login-by-code",
        json={"email": email, "code": login_code, "username": email},
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["access_token"]
    assert data["suggest_change_password"] is True
    ticket = data["password_change_ticket"]
    assert ticket

    # 凭票据免原密码修改密码，票据一次性
    r = await c.post(
        "/api/auth/change-password-by-ticket",
        json={"ticket": ticket, "new_password": "newpass456"},
    )
    assert r.status_code == 200, r.text
    r = await c.post(
        "/api/auth/change-password-by-ticket",
        json={"ticket": ticket, "new_password": "another789"},
    )
    assert r.status_code == 400

    # 失败记录已清空，可用新密码正常登录，旧密码失败
    r = await c.post("/api/auth/login", data={"username": email, "password": "newpass456"})
    assert r.status_code == 200, r.text
    r = await c.post("/api/auth/login", data={"username": email, "password": "oldpass123"})
    assert r.status_code == 401


async def test_forgot_password_by_email(client, monkeypatch):
    """找回密码：邮箱验证码重置密码。"""
    c, _fake = client
    H = await _login(c)
    await _enable_smtp(c, H)
    email = "forget@example.com"
    await _register_email_user(c, email, "oldpass123", monkeypatch)

    sent: list[str] = []
    from app.services import mail_service

    async def fake_reset_code(cfg, to_email, code, minutes=10):
        sent.append(code)

    monkeypatch.setattr(mail_service, "send_password_reset_code", fake_reset_code)

    r = await c.post("/api/auth/send-reset-code", json={"email": "nobody@example.com"})
    assert r.status_code == 400
    r = await c.post("/api/auth/send-reset-code", json={"email": email})
    assert r.status_code == 200, r.text
    code = sent[-1]

    r = await c.post(
        "/api/auth/reset-password",
        json={"email": email, "code": "000000" if code != "000000" else "111111", "new_password": "resetpass789"},
    )
    assert r.status_code == 400
    r = await c.post(
        "/api/auth/reset-password",
        json={"email": email, "code": code, "new_password": "123"},
    )
    assert r.status_code == 400
    r = await c.post(
        "/api/auth/reset-password",
        json={"email": email, "code": code, "new_password": "resetpass789"},
    )
    assert r.status_code == 200, r.text

    # 验证码一次性
    r = await c.post(
        "/api/auth/reset-password",
        json={"email": email, "code": code, "new_password": "another999"},
    )
    assert r.status_code == 400

    r = await c.post("/api/auth/login", data={"username": email, "password": "resetpass789"})
    assert r.status_code == 200, r.text
    r = await c.post("/api/auth/login", data={"username": email, "password": "oldpass123"})
    assert r.status_code == 401
