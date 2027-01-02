"""本轮增强能力回归测试：审计日志、告警通知、占用物化、分布式锁、短链增强、标签与洞察统计。"""
import asyncio
import os
from datetime import timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from test_api_gallery import FakeStorage, _login, _make_png

from app.config import settings  # noqa: F401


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


async def _upload(c, headers, name="pic.png", seed=0, bucket="img"):
    data = {"bucket": bucket} if bucket else None
    return await c.post(
        "/api/files/upload",
        headers=headers,
        files={"file": (name, _make_png(seed=seed), "image/png")},
        data=data,
    )


async def _wait_audit(c, headers, action, status=None, timeout=3.0):
    deadline = asyncio.get_running_loop().time() + timeout
    rows = []
    while asyncio.get_running_loop().time() < deadline:
        q = f"/api/audit-logs?page=1&page_size=50&action={action}"
        if status:
            q += f"&status={status}"
        res = await c.get(q, headers=headers)
        assert res.status_code == 200, res.text
        rows = res.json()["items"]
        if rows:
            return rows
        await asyncio.sleep(0.05)
    return rows


async def test_audit_logs_record_and_admin_only(client):
    c, _fake = client
    H = await _login(c)

    # 登录失败与成功都应写入审计日志
    bad = await c.post("/api/auth/login", data={"username": "admin", "password": "wrong-password"})
    assert bad.status_code in (401, 400)
    fails = await _wait_audit(c, H, "auth.login", "failure")
    assert fails and fails[0]["action"] == "auth.login" and fails[0]["status"] == "failure"

    ok = await c.post("/api/auth/login", data={"username": "admin", "password": "pytest-admin-pw"})
    assert ok.status_code == 200
    oks = await _wait_audit(c, H, "auth.login", "success")
    assert oks and oks[0]["status"] == "success"

    # 上传与标签修改均记入审计
    up = await _upload(c, H, name="audit.png", seed=1)
    assert up.status_code == 200, up.text
    fid = up.json()["id"]
    rows = await _wait_audit(c, H, "file.upload")
    assert rows and rows[0]["target"] == fid

    r = await c.put(
        f"/api/files/{fid}", headers=H,
        json={"original_name": "audit2.png", "tags": "审计"},
    )
    assert r.status_code == 200, r.text
    uprows = await _wait_audit(c, H, "file.update")
    assert uprows and uprows[0]["target"] == fid

    # 动作枚举接口
    acts = await c.get("/api/audit-logs/actions", headers=H)
    assert acts.status_code == 200 and "file.upload" in acts.json()["actions"]

    # 普通用户不能查看审计日志
    await c.post("/api/auth/register", json={"username": "audituser", "password": "pw123456"})
    lr = await c.post("/api/auth/login", data={"username": "audituser", "password": "pw123456"})
    uh = {"Authorization": "Bearer " + lr.json()["access_token"]}
    assert (await c.get("/api/audit-logs", headers=uh)).status_code == 403
    assert (await c.get("/api/audit-logs")).status_code in (401, 403)


async def test_short_link_password_expiry_and_hits(client):
    c, _fake = client
    H = await _login(c)
    up = await _upload(c, H, name="secret.png", seed=2)
    assert up.status_code == 200, up.text
    fid = up.json()["id"]

    created = await c.post(
        "/api/short-links", headers=H,
        json={"file_id": fid, "password": "secret1", "expires_in_days": 7},
    )
    assert created.status_code == 200, created.text
    link = created.json()
    token = link["token"]
    assert link["has_password"] is True
    assert link["expires_at"] is not None
    assert link["expired"] is False and link["hits"] == 0

    # 无密码 / 错误密码返回 401 密码页；密码正确返回原图并累计访问次数
    no_pwd = await c.get(f"/view/{token}")
    assert no_pwd.status_code == 401
    assert "text/html" in no_pwd.headers["content-type"]
    assert "密码" in no_pwd.text
    wrong = await c.get(f"/view/{token}?pwd=bad-pass")
    assert wrong.status_code == 401
    ok = await c.get(f"/view/{token}?pwd=secret1")
    assert ok.status_code == 200 and ok.headers["content-type"] == "image/png"
    # 也支持通过请求头传递密码
    ok2 = await c.get(f"/view/{token}", headers={"X-ShortLink-Password": "secret1"})
    assert ok2.status_code == 200

    listed = (await c.get("/api/short-links", headers=H)).json()
    row = next(x for x in listed if x["token"] == token)
    assert row["hits"] == 2 and row["last_accessed_at"] is not None

    # 更新密码与有效期
    upd = await c.put(
        f"/api/short-links/{link['id']}", headers=H,
        json={"password": "newpass", "expires_in_days": 3},
    )
    assert upd.status_code == 200, upd.text
    assert upd.json()["has_password"] is True
    assert (await c.get(f"/view/{token}?pwd=secret1")).status_code == 401
    assert (await c.get(f"/view/{token}?pwd=newpass")).status_code == 200

    # 清除密码与有效期后恢复公开访问
    clr = await c.put(
        f"/api/short-links/{link['id']}", headers=H,
        json={"clear_password": True, "clear_expiry": True},
    )
    assert clr.status_code == 200, clr.text
    assert clr.json()["has_password"] is False and clr.json()["expires_at"] is None
    assert (await c.get(f"/view/{token}")).status_code == 200

    # 过期短链返回 410
    from app.db.base import AsyncSessionLocal
    from app.db.models import ShortLink
    from app.utils.time import now_shanghai

    async with AsyncSessionLocal() as s:
        rec = await s.get(ShortLink, int(link["id"]))
        rec.expires_at = now_shanghai() - timedelta(minutes=1)
        await s.commit()
    gone = await c.get(f"/view/{token}")
    assert gone.status_code == 410

    # 无效更新：密码过短返回 400
    bad = await c.put(f"/api/short-links/{link['id']}", headers=H, json={"password": "123"})
    assert bad.status_code == 400


async def test_file_tags_filter_and_aggregation(client):
    c, _fake = client
    H = await _login(c)
    r1 = await _upload(c, H, name="tag1.png", seed=3)
    r2 = await _upload(c, H, name="tag2.png", seed=4)
    assert r1.status_code == 200 and r2.status_code == 200
    fid1, fid2 = r1.json()["id"], r2.json()["id"]

    upd = await c.put(
        f"/api/files/{fid1}", headers=H,
        json={"tags": " 风景，#壁纸, 风景 "},
    )
    assert upd.status_code == 200, upd.text
    assert upd.json()["tags"] == "风景,壁纸"

    # 只更新标签时不应覆盖文件名
    assert upd.json()["original_name"] == "tag1.png"

    upd2 = await c.put(f"/api/files/{fid2}", headers=H, json={"tags": "壁纸"})
    assert upd2.status_code == 200

    # 按标签筛选
    by_tag = (await c.get("/api/files?tag=壁纸", headers=H)).json()
    ids = {it["id"] for it in by_tag["items"]}
    assert ids == {fid1, fid2}
    by_tag1 = (await c.get("/api/files?tag=风景", headers=H)).json()
    assert {it["id"] for it in by_tag1["items"]} == {fid1}
    assert (await c.get("/api/files?tag=不存在", headers=H)).json()["total"] == 0

    # 标签聚合与计数
    tags = (await c.get("/api/files/tags", headers=H)).json()["tags"]
    counts = {t["tag"]: t["count"] for t in tags}
    assert counts.get("壁纸") == 2 and counts.get("风景") == 1

    # 清空标签
    cleared = await c.put(f"/api/files/{fid1}", headers=H, json={"tags": ""})
    assert cleared.status_code == 200 and cleared.json()["tags"] == ""
    assert (await c.get("/api/files?tag=风景", headers=H)).json()["total"] == 0

    # 修改文件名但不传 tags 时保留原标签
    renamed = await c.put(f"/api/files/{fid2}", headers=H, json={"original_name": "new-name.png"})
    assert renamed.status_code == 200
    assert renamed.json()["tags"] == "壁纸" and renamed.json()["original_name"] == "new-name.png"


async def test_alert_settings_and_notify_cooldown(client, monkeypatch):
    c, _fake = client
    H = await _login(c)

    site = (await c.get("/api/settings/site", headers=H)).json()
    site.update({
        "alert_enabled": True,
        "alert_webhook_url": "ftp://bad-hook",
        "alert_email": "",
    })
    bad = await c.put("/api/settings/site", headers=H, json=site)
    assert bad.status_code == 400

    site.update({
        "alert_enabled": True,
        "alert_webhook_url": "https://example.test/hook",
        "alert_email": "admin@example.test",
        "alert_quota_percent": 85,
        "alert_sync_fail_enabled": False,
        "alert_min_interval_minutes": 15,
    })
    saved = await c.put("/api/settings/site", headers=H, json=site)
    assert saved.status_code == 200, saved.text
    got = (await c.get("/api/settings/site", headers=H)).json()
    assert got["alert_enabled"] is True
    assert got["alert_webhook_url"] == "https://example.test/hook"
    assert got["alert_email"] == "admin@example.test"
    assert got["alert_quota_percent"] == 85
    assert got["alert_sync_fail_enabled"] is False
    assert got["alert_min_interval_minutes"] == 15

    # 发送与冷却：同一 key 在冷却期内只发一次
    from app.services import alert_service

    sent = []

    async def fake_webhook(cfg, title, message, level, extra):
        sent.append((title, message, level, extra))

    async def fake_email(cfg, title, message):
        sent.append(("email", title))

    monkeypatch.setattr(alert_service, "_send_webhook", fake_webhook)
    monkeypatch.setattr(alert_service, "_send_email", fake_email)
    alert_service.reset_cooldown()
    assert await alert_service.notify("quota", "配额告警", "已用 90%", key="quota:test") is True
    assert len(sent) == 2  # Webhook + 邮件各一次
    assert await alert_service.notify("quota", "配额告警", "已用 95%", key="quota:test") is False
    assert len(sent) == 2

    # 校验审计写入设置变更
    rows = await _wait_audit(c, H, "settings.site")
    assert rows


async def test_insights_endpoint(client):
    c, _fake = client
    H = await _login(c)
    for i, name in enumerate(("a.png", "b.jpg", "c.jpg"), start=1):
        # 用 png 内容上传，但文件名扩展名决定格式统计
        r = await _upload(c, H, name=name, seed=10 + i)
        assert r.status_code == 200, r.text

    res = await c.get("/api/dashboard/insights", headers=H)
    assert res.status_code == 200, res.text
    data = res.json()
    for key in (
        "formats", "top_storage", "top_files", "buckets",
        "month_views", "avg_daily_views", "peak_day", "trend_30d",
    ):
        assert key in data, key
    assert len(data["trend_30d"]) == 30
    assert data["formats"]
    assert data["top_storage"] and data["top_storage"][0]["size"] > 0
    # 访问一次后 Top 访问应能统计到
    fid = (await c.get("/api/files", headers=H)).json()["items"][0]["id"]
    assert (await c.get(f"/f/{fid}")).status_code == 200
    data2 = (await c.get("/api/dashboard/insights", headers=H)).json()
    assert data2["top_files"] and data2["top_files"][0]["views"] >= 1


async def test_usage_snapshot_materialized(client):
    c, _fake = client
    H = await _login(c)
    me = (await c.get("/api/auth/me", headers=H)).json()
    uid = int(me["id"])

    from app.db.base import AsyncSessionLocal
    from app.db.models import StorageUsage

    r1 = await _upload(c, H, name="u1.png", seed=21)
    assert r1.status_code == 200, r1.text
    r2 = await _upload(c, H, name="u2.png", seed=22)
    assert r2.status_code == 200, r2.text

    async with AsyncSessionLocal() as s:
        row = await s.get(StorageUsage, uid)
        assert row is not None
        assert row.file_count >= 2 and row.used_bytes >= row.original_bytes > 0
        before_total = row.used_bytes
        before_count = row.file_count

    # 彻底删除一张：物化快照同步下降
    fid = r1.json()["id"]
    purged = await c.delete(f"/api/files/{fid}/purge", headers=H)
    assert purged.status_code == 200, purged.text
    async with AsyncSessionLocal() as s:
        row = await s.get(StorageUsage, uid)
        await s.refresh(row)
        assert row.file_count == before_count - 1
        assert row.used_bytes <= before_total

    # overview 返回的 used_size 读取物化结果
    ov = (await c.get("/api/dashboard/overview", headers=H)).json()
    assert ov["used_size"] >= 0


async def test_distributed_lock_mutual_exclusion(client):
    c, _fake = client
    await _login(c)  # 确保应用生命周期已初始化数据库

    from app.services import lock_service

    async with lock_service.distributed_lock("test:job", ttl_seconds=30) as first:
        assert first is True
        async with lock_service.distributed_lock("test:job", ttl_seconds=30) as second:
            assert second is False
    # 释放后可以再次获取
    async with lock_service.distributed_lock("test:job", ttl_seconds=30) as again:
        assert again is True

    # 过期锁可被抢占
    from app.db.base import AsyncSessionLocal
    from app.db.models import DistributedLock
    from app.utils.time import now_shanghai

    async with AsyncSessionLocal() as s:
        s.add(
            DistributedLock(
                name="test:expired", owner="old", expires_at=now_shanghai() - timedelta(seconds=5),
            )
        )
        await s.commit()
    async with lock_service.distributed_lock("test:expired", ttl_seconds=30) as ok:
        assert ok is True
