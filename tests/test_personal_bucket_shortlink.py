"""个人专属桶（u{雪花ID}）+ 桶级权限隔离 + 短链（view/{token}）专项测试。"""
import os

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


async def _register_and_login(c, username, password="pw123456"):
    r = await c.post("/api/auth/register", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    lr = await c.post("/api/auth/login", data={"username": username, "password": password})
    assert lr.status_code == 200, lr.text
    return r.json(), {"Authorization": f"Bearer {lr.json()['access_token']}"}


async def _upload(c, h, bucket=None, name="a.png", seed=1):
    data = {"bucket": bucket} if bucket is not None else {}
    return await c.post(
        "/api/files/upload", headers=h,
        files={"file": (name, _make_png(seed=seed), "image/png")}, data=data,
    )


async def test_personal_bucket_provision_and_permission_isolation(client):
    c, fake = client
    admin_h = await _login(c)

    u1, h1 = await _register_and_login(c, "u1")
    u1_id = int(u1["id"])
    assert u1_id > 10**15  # 雪花算法生成的唯一 ID
    ub = f"u{u1_id}"
    # 注册只创建本地专属桶配置，物理桶延迟到首次访问存储/上传时按需创建
    assert ub not in fake.buckets

    cfg = (await c.get("/api/s3/config", headers=h1)).json()
    assert cfg["default_bucket"] == ub and cfg["buckets"] == [ub] and cfg["is_admin"] is False
    # 查看接入信息不触发建桶；首次上传/S3 访问时才按需创建
    assert ub not in fake.buckets

    # 普通用户桶列表只看到自己名下的桶，看不到平台 img / backups
    bl = (await c.get("/api/files/buckets", headers=h1)).json()["buckets"]
    assert [b["bucket"] for b in bl] == [ub]

    # 普通用户无权限使用其他存储桶：Web 上传与秒传预检均 403
    assert (await _upload(c, h1, "img", seed=1)).status_code == 403
    assert (await _upload(c, h1, "backups", seed=1)).status_code == 403
    chk = await c.post("/api/files/check", headers=h1, json={"md5": "0" * 32, "bucket": "img"})
    assert chk.status_code == 403

    # 上传到本人专属桶：成功，object_key 为纯文件路径，URL 为 {桶名}/{文件路径}
    r1 = await _upload(c, h1, ub, name="mine.png", seed=2)
    assert r1.status_code == 200, r1.text
    assert ub in fake.buckets  # 首次上传已按需创建专属物理桶
    f1 = r1.json()
    assert f1["bucket"] == ub and f1["owner_id"] == str(u1_id)
    assert f1["object_key"].endswith(".png") and "/" in f1["object_key"]
    assert not f1["object_key"].startswith("u/")
    assert f1["url"].endswith(f"/{ub}/{f1['object_key']}")

    # 兼容用户书写大写 U{雪花ID} 作为桶名：归一化到 u{雪花ID}
    r2 = await _upload(c, h1, f"U{u1_id}", name="alias.png", seed=3)
    assert r2.status_code == 200 and r2.json()["bucket"] == ub

    # 公开代理访问：域名/proxy/plain/{桶名}/{文件路径}，小写桶名与大写 U 别名均可
    p1 = await c.get(f"/proxy/plain/{ub}/{f1['object_key']}", headers={"Accept": "image/webp"})
    assert p1.status_code == 200, p1.text
    p2 = await c.get(f"/proxy/plain/U{u1_id}/{f1['object_key']}", headers={"Accept": "image/webp"})
    assert p2.status_code == 200

    # 另一用户 u2：看不到 u1 的桶和文件，管理员可看到全平台
    u2, h2 = await _register_and_login(c, "u2")
    bl2 = (await c.get("/api/files/buckets", headers=h2)).json()["buckets"]
    assert [b["bucket"] for b in bl2] == [f"u{u2['id']}"]
    assert (await c.get("/api/files", headers=h2)).json()["total"] == 0
    admin_total = (await c.get("/api/files", headers=admin_h)).json()["total"]
    assert admin_total == 2
    # 管理员可以使用所有存储桶
    assert (await _upload(c, admin_h, "img", name="admin.png", seed=9)).status_code == 200
    assert (await _upload(c, admin_h, ub, name="admin-to-u1.png", seed=10)).status_code == 200

    # 开放 API Token 上传同样受桶权限约束
    t = await c.post("/api/tokens", headers=h1, json={"name": "cli", "scopes": ["upload"]})
    api_tok = t.json()["token"]
    bh = {"Authorization": f"Bearer {api_tok}"}
    r_other = await c.post(
        "/openapi/minipic/upload", headers=bh, data={"bucket": "img"},
        files={"file": ("x.png", _make_png(seed=20), "image/png")},
    )
    assert r_other.status_code == 403
    r_own = await c.post(
        "/openapi/minipic/upload", headers=bh,
        files={"file": ("x.png", _make_png(seed=21), "image/png")},
    )
    assert r_own.status_code == 200, r_own.text
    assert r_own.json()["data"]["bucket"] == ub
    # 规范路径可校验 Token；旧路径 /api/v1/* 继续兼容
    assert (await c.get("/openapi/minipic/me", headers=bh)).status_code == 200
    assert (await c.get("/api/v1/me", headers=bh)).status_code == 200


async def test_short_link_lifecycle_and_isolation(client):
    c, fake = client
    admin_h = await _login(c)
    _, ha = await _register_and_login(c, "alice")
    _, hb = await _register_and_login(c, "bob")

    ra = (await _upload(c, ha, name="a.png", seed=31)).json()
    rb = (await _upload(c, hb, name="b.png", seed=32)).json()

    # 生成短链（幂等：同一文件再次生成返回同一 token）
    s1 = await c.post("/api/short-links", headers=ha, json={"file_id": ra["id"]})
    assert s1.status_code == 200, s1.text
    link1 = s1.json()
    assert link1["url"] == f"http://test/view/{link1['token']}"
    assert len(link1["token"]) == 12  # 默认 12 位随机 token，抗碰撞与穷举
    s2 = await c.post("/api/short-links", headers=ha, json={"file_id": ra["id"]})
    assert s2.json()["token"] == link1["token"]

    # 文件列表自动附带 short_url / short_token
    items = (await c.get("/api/files", headers=ha)).json()["items"]
    row = next(i for i in items if i["id"] == ra["id"])
    assert row["short_url"] == link1["url"] and row["short_token"] == link1["token"]

    # 公开访问 view/{token}：无需登录即可拿到原图字节，支持 Range
    v = await c.get(f"/view/{link1['token']}")
    assert v.status_code == 200 and v.headers["content-type"] == "image/png"
    assert v.content == fake.objects[(ra["bucket"], ra["object_key"])][0]
    vr = await c.get(f"/view/{link1['token']}", headers={"Range": "bytes=0-9"})
    assert vr.status_code == 206 and len(vr.content) == 10
    assert (await c.get("/view/does-not-exist-404")).status_code == 404

    # Bob 不能为 Alice 的文件生成短链、不能看到/删除 Alice 的短链
    assert (await c.post("/api/short-links", headers=hb, json={"file_id": ra["id"]})).status_code == 404
    assert (await c.get("/api/short-links", headers=hb)).json() == []
    assert len((await c.get("/api/short-links", headers=ha)).json()) == 1
    admin_links = (await c.get("/api/short-links", headers=admin_h)).json()
    assert any(lk["token"] == link1["token"] for lk in admin_links)
    assert (await c.delete(f"/api/short-links/{link1['id']}", headers=hb)).status_code == 404

    # 自定义 token 全局唯一，不能被其他文件占用
    sc = await c.post(
        "/api/short-links", headers=ha, json={"file_id": ra["id"], "token": "my-link_1"}
    )
    assert sc.status_code == 200 and sc.json()["token"] == "my-link_1"
    assert (await c.get("/view/my-link_1")).status_code == 200
    conflict = await c.post(
        "/api/short-links", headers=hb, json={"file_id": rb["id"], "token": "my-link_1"}
    )
    assert conflict.status_code == 400

    # Bob 自己的短链 token 与 Alice 不同（全局唯一）
    sb = (await c.post("/api/short-links", headers=hb, json={"file_id": rb["id"]})).json()
    assert sb["token"] != link1["token"]

    # 删除自定义短链不影响同文件其他短链；回收站中的文件短链返回 404
    assert (await c.delete(f"/api/short-links/{sc.json()['id']}", headers=ha)).status_code == 200
    assert (await c.get("/view/my-link_1")).status_code == 404
    assert (await c.get(f"/view/{link1['token']}")).status_code == 200

    assert (await c.delete(f"/api/files/{ra['id']}", headers=ha)).status_code == 200
    assert (await c.get(f"/view/{link1['token']}")).status_code == 404


async def test_token_login_and_public_captcha_flag(client):
    """个人 API Token 可换取登录 JWT；公开站点信息下发图形验证码开关。"""
    c, _ = client
    user, h = await _register_and_login(c, "tokenuser")

    info = (await c.get("/api/site/info")).json()
    assert "captcha_enabled" in info

    created = await c.post("/api/tokens", headers=h, json={"name": "login", "scopes": ["upload"]})
    assert created.status_code == 200, created.text
    raw = created.json()["token"]

    # 正确 Token 登录并可用返回的 JWT 访问个人接口
    lr = await c.post("/api/auth/login-by-token", json={"token": raw})
    assert lr.status_code == 200, lr.text
    jwt = lr.json()["access_token"]
    me = await c.get("/api/auth/me", headers={"Authorization": f"Bearer {jwt}"})
    assert me.status_code == 200 and me.json()["username"] == "tokenuser"

    # 无效 Token 拒绝；空 Token 返回 400
    assert (await c.post("/api/auth/login-by-token", json={"token": "mtr_invalid"})).status_code == 401
    assert (await c.post("/api/auth/login-by-token", json={"token": "  "})).status_code == 400

    # 吊销后不能再用于登录
    token_id = created.json()["id"]
    assert (await c.delete(f"/api/tokens/{token_id}", headers=h)).status_code == 200
    assert (await c.post("/api/auth/login-by-token", json={"token": raw})).status_code == 401


async def test_profile_avatar_bio_and_file_meta_detail(client):
    """个人中心支持头像/简介修改；图片列表与详情返回上传人和分辨率，缺失上传人回退 SYSTEM。"""
    c, _ = client
    _, h = await _register_and_login(c, "profileuser")

    me = (await c.get("/api/auth/me", headers=h)).json()
    assert me["avatar"] is None and me["bio"] is None

    avatar = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
    upd = await c.put(
        "/api/auth/profile",
        headers=h,
        json={"username": "profileuser", "nickname": "个人中心用户", "avatar": avatar, "bio": "专注收集插画与设计素材"},
    )
    assert upd.status_code == 200, upd.text
    body = upd.json()
    assert body["avatar"] == avatar and body["bio"] == "专注收集插画与设计素材"
    assert body["nickname"] == "个人中心用户"
    # /me 同步返回头像与简介
    me2 = (await c.get("/api/auth/me", headers=h)).json()
    assert me2["avatar"] == avatar and me2["bio"] == "专注收集插画与设计素材"

    # 非图片 data URL 拒绝
    bad = await c.put("/api/auth/profile", headers=h, json={"avatar": "http://example.com/a.png"})
    assert bad.status_code == 400
    # 超长简介拒绝
    long_bio = await c.put("/api/auth/profile", headers=h, json={"bio": "x" * 201})
    assert long_bio.status_code == 400

    # 上传图片：响应、列表、详情都包含上传人昵称与分辨率
    up = await _upload(c, h, name="meta.png", seed=41)
    assert up.status_code == 200, up.text
    f = up.json()
    assert f["owner_name"] == "个人中心用户"
    assert int(f["width"]) > 0 and int(f["height"]) > 0

    detail = (await c.get(f"/api/files/{f['id']}", headers=h)).json()
    assert detail["owner_name"] == "个人中心用户"
    assert detail["width"] == f["width"] and detail["height"] == f["height"]

    listed = (await c.get("/api/files", headers=h)).json()["items"]
    row = next(i for i in listed if i["id"] == f["id"])
    assert row["owner_name"] == "个人中心用户"
    assert row["width"] == f["width"] and row["height"] == f["height"]

    # 清空头像与简介（空字符串表示清除）
    cleared = await c.put("/api/auth/profile", headers=h, json={"avatar": "", "bio": ""})
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["avatar"] is None and cleared.json()["bio"] is None
    # 未传字段保持不变
    assert cleared.json()["nickname"] == "个人中心用户"

    # 没有上传人的历史文件：管理员查看详情时上传人回退为 SYSTEM
    from sqlalchemy import update as sa_update

    from app.db.base import AsyncSessionLocal
    from app.db.models import RustfsMetaData

    async with AsyncSessionLocal() as s:
        await s.execute(sa_update(RustfsMetaData).where(RustfsMetaData.id == int(f["id"])).values(owner_id=None))
        await s.commit()
    admin_h = await _login(c)
    legacy = (await c.get(f"/api/files/{f['id']}", headers=admin_h)).json()
    assert legacy["owner_name"] == "SYSTEM"



async def test_email_bind_and_change_with_verification(client, monkeypatch):
    """未绑定邮箱可验证新邮箱后绑定；已绑定邮箱更换必须先通过旧邮箱验证码，再验证新邮箱。"""
    c, _ = client
    # 启用 SMTP 前先注册用户（启用后注册需邮箱验证码）
    _, h = await _register_and_login(c, "mailchanger")
    _, h2 = await _register_and_login(c, "mailother")
    admin_h = await _login(c)
    saved = await c.put(
        "/api/settings/site",
        headers=admin_h,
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

    sent: list[tuple[str, str, str]] = []
    from app.services import mail_service

    async def fake_old(cfg, to_email, code, minutes=10):
        sent.append(("old", to_email, code))

    async def fake_bind(cfg, to_email, code, minutes=10):
        sent.append(("bind", to_email, code))

    async def fake_new(cfg, to_email, code, minutes=10):
        sent.append(("new", to_email, code))

    monkeypatch.setattr(mail_service, "send_email_change_old_code", fake_old)
    monkeypatch.setattr(mail_service, "send_email_bind_code", fake_bind)
    monkeypatch.setattr(mail_service, "send_email_change_new_code", fake_new)

    # 未绑定邮箱：不填邮箱不能发码；新邮箱格式不合法被拒绝
    r = await c.post("/api/auth/email/send-code", headers=h, json={})
    assert r.status_code == 400
    r = await c.post("/api/auth/email/send-code", headers=h, json={"email": "bad-email"})
    assert r.status_code == 400

    # 首次绑定：向新邮箱发送 bind 验证码
    r = await c.post("/api/auth/email/send-code", headers=h, json={"email": "First@Example.com"})
    assert r.status_code == 200, r.text
    assert sent[-1][0] == "bind" and sent[-1][1] == "first@example.com"
    bind_code = sent[-1][2]
    assert r.json()["masked_email"] == "fi***t@example.com"

    # 验证码错误不能绑定；正确验证码绑定成功（未绑定场景无需旧邮箱票据）
    wrong_bind = await c.put(
        "/api/auth/email", headers=h,
        json={"email": "first@example.com", "code": "000000" if bind_code != "000000" else "111111"},
    )
    assert wrong_bind.status_code == 400
    ok = await c.put("/api/auth/email", headers=h, json={"email": "first@example.com", "code": bind_code})
    assert ok.status_code == 200, ok.text
    assert ok.json()["email"] == "first@example.com"
    assert (await c.get("/api/auth/me", headers=h)).json()["email"] == "first@example.com"

    # 已绑定邮箱：先向新邮箱发确认码，但未验证旧邮箱直接换绑被拒绝
    r = await c.post("/api/auth/email/send-code", headers=h, json={"email": "second@example.com"})
    assert r.status_code == 200, r.text
    assert sent[-1][0] == "new" and sent[-1][1] == "second@example.com"
    new_code = sent[-1][2]
    direct = await c.put("/api/auth/email", headers=h, json={"email": "second@example.com", "code": new_code})
    assert direct.status_code == 400 and "当前邮箱" in direct.json()["detail"]

    # 第一步：向当前邮箱（first@）发送旧邮箱验证码
    r = await c.post("/api/auth/email/send-code", headers=h, json={})
    assert r.status_code == 200, r.text
    assert sent[-1][0] == "old" and sent[-1][1] == "first@example.com"
    old_code = sent[-1][2]

    # 旧邮箱验证码错误不能换取票据
    bad_verify = await c.post(
        "/api/auth/email/verify-current", headers=h,
        json={"code": "000000" if old_code != "000000" else "111111"},
    )
    assert bad_verify.status_code == 400

    # 正确旧邮箱验证码换取票据，且验证码一次性
    verified = await c.post("/api/auth/email/verify-current", headers=h, json={"code": old_code})
    assert verified.status_code == 200, verified.text
    ticket = verified.json()["ticket"]
    assert ticket
    again = await c.post("/api/auth/email/verify-current", headers=h, json={"code": old_code})
    assert again.status_code == 400

    # 60 秒内重发新邮箱验证码被限流；此前发出的 new_code 仍有效
    r = await c.post("/api/auth/email/send-code", headers=h, json={"email": "second@example.com"})
    assert r.status_code == 429

    # 新邮箱验证码错误：失败且不消耗票据，可重试
    wrong_new = await c.put(
        "/api/auth/email", headers=h,
        json={"email": "second@example.com", "code": "000000" if new_code != "000000" else "111111", "ticket": ticket},
    )
    assert wrong_new.status_code == 400

    # 正确新邮箱验证码 + 旧邮箱票据完成更换
    done = await c.put(
        "/api/auth/email", headers=h,
        json={"email": "second@example.com", "code": new_code, "ticket": ticket},
    )
    assert done.status_code == 200, done.text
    assert done.json()["email"] == "second@example.com"
    assert (await c.get("/api/auth/me", headers=h)).json()["email"] == "second@example.com"

    # 票据一次性：重复使用失败
    reuse = await c.put(
        "/api/auth/email", headers=h,
        json={"email": "third@example.com", "code": new_code, "ticket": ticket},
    )
    assert reuse.status_code == 400

    # 已被其他账号绑定的邮箱不可绑定
    taken = await c.post("/api/auth/email/send-code", headers=h2, json={"email": "second@example.com"})
    assert taken.status_code == 400
