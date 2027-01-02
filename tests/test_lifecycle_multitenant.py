"""P0/P1/P2 新增能力测试：回收站生命周期、多租户隔离、配额、同步隔离 derived、
对账修复、公开读路径（ETag/304/Range/UV）与动图缩略图。"""
import hashlib
import io
import os
from dataclasses import replace

import pytest
from httpx import ASGITransport, AsyncClient
from PIL import Image
from test_api_gallery import FakeStorage, _login, _make_png, _upload


class SyncStorage(FakeStorage):
    """在 FakeStorage 基础上补齐同步/差异分析需要的列举接口。"""

    async def iter_objects(self, bucket=None, prefix="", page_size=1000, owner_id=None):
        for (b, key), (data, _ct) in list(self.objects.items()):
            if b != bucket:
                continue
            if prefix and not key.startswith(prefix):
                continue
            yield {
                "key": key,
                "size": len(data),
                "etag": hashlib.md5(data).hexdigest(),
                "last_modified": None,
            }

    async def list_objects(self, bucket=None, prefix="", max_keys=1000, owner_id=None):
        return [o async for o in self.iter_objects(bucket, prefix, max_keys, owner_id)]


@pytest.fixture()
async def app_client(monkeypatch):
    fake = SyncStorage()
    from app.clients import rustfs

    for name in (
        "list_buckets", "create_bucket", "upload_bytes", "head_object",
        "iter_object", "delete_object", "iter_objects", "list_objects", "copy_object",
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


def _make_gif(width=80, height=60):
    frames = [Image.new("RGB", (width, height), (255, 0, 0)), Image.new("RGB", (width, height), (0, 0, 255))]
    buf = io.BytesIO()
    frames[0].save(buf, format="GIF", save_all=True, append_images=frames[1:], duration=120, loop=0)
    return buf.getvalue()


async def _create_user(client, admin_h, username="alice", password="alice123", **extra):
    body = {"username": username, "password": password, "role": "user", **extra}
    resp = await client.post("/api/users", headers=admin_h, json=body)
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _login_as(client, username, password):
    resp = await client.post("/api/auth/login", data={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def _set_storage(client, headers, *, quota_gb=100, endpoint="http://127.0.0.1:9000", cdn="http://cdn-alice.test"):
    """为指定用户配置其独立的 S3 对象存储。"""
    resp = await client.put(
        "/api/settings/storage",
        headers=headers,
        json={
            "protocol": "s3",
            "endpoint_url": endpoint,
            "access_key_id": "alice-ak",
            "secret_access_key": "alice-sk",
            "region_name": "us-east-1",
            "acl": "public-read",
            "addressing_style": "path",
            "output_url_pattern": f"{cdn}/{{RUSTFS_BUCKET_NAME}}/{{path}}",
            "upload_path_pattern": "{year}/{stamp}.{extName}",
            "quota_gb": quota_gb,
            "max_upload_size_mb": 100,
        },
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


async def test_recycle_restore_purge_and_references(app_client):
    c, fake = app_client
    H = await _login(c)
    f1 = (await _upload(c, H, "img", name="a.png", seed=1)).json()
    f2 = (await _upload(c, H, "img", name="b.png", seed=2)).json()

    album = (await c.post("/api/albums", headers=H, json={"name": "旅行"})).json()
    aid = album["id"]
    assert (await c.post(f"/api/albums/{aid}/items", headers=H, json={"file_ids": [f1["id"]]})).status_code == 200
    assert (await c.post("/api/favorites", headers=H, json={"file_id": f1["id"]})).status_code == 200

    # 删除 = 移入回收站：对象仍在存储中，但公开访问 404；相册/收藏口径同步为有效图片
    assert (await c.delete(f"/api/files/{f1['id']}", headers=H)).status_code == 200
    assert (fake.objects.get(("img", f1["object_key"])) is not None)
    assert (await c.get(f"/v/{f1['id']}/thumb")).status_code == 404
    assert (await c.get(f"/f/{f1['id']}")).status_code == 404
    albums = (await c.get("/api/albums", headers=H)).json()
    assert next(a for a in albums if a["id"] == aid)["item_count"] == 0
    favs = (await c.get("/api/favorites?page=1&page_size=10", headers=H)).json()
    assert favs["total"] == 0
    detail = (await c.get(f"/api/albums/{aid}", headers=H)).json()
    assert detail["items"] == []

    impact = (await c.get(f"/api/files/{f1['id']}/impact", headers=H)).json()
    assert impact["albums"][0]["name"] == "旅行"
    assert impact["favorite_count"] == 1
    assert impact["retention_days"] >= 0

    # 恢复：重新出现在相册/收藏/公开访问
    restored = await c.post(f"/api/files/{f1['id']}/restore", headers=H)
    assert restored.status_code == 200 and restored.json()["status"] == 1
    assert (await c.get(f"/v/{f1['id']}/thumb")).status_code == 200
    assert (await c.get("/api/favorites?page=1&page_size=10", headers=H)).json()["total"] == 1
    assert next(a for a in (await c.get("/api/albums", headers=H)).json() if a["id"] == aid)["item_count"] == 1

    # 再次删除后彻底清理：存储对象、派生对象、引用、元数据全部消失
    assert (await c.delete(f"/api/files/{f1['id']}", headers=H)).status_code == 200
    derived_keys = [k for (b, k) in fake.objects if b == "img" and k.startswith(f"derived/{f1['id']}/")]
    assert derived_keys, "上传后应生成派生对象"
    purged = await c.delete(f"/api/files/{f1['id']}/purge", headers=H)
    assert purged.status_code == 200, purged.text
    assert fake.objects.get(("img", f1["object_key"])) is None
    assert all(k not in fake.objects for (b, k) in list(fake.objects) if b == "img" and k.startswith(f"derived/{f1['id']}/"))
    assert (await c.get(f"/api/files/{f1['id']}", headers=H)).status_code == 404
    assert (await c.get("/api/favorites?page=1&page_size=10", headers=H)).json()["total"] == 0
    assert next(a for a in (await c.get("/api/albums", headers=H)).json() if a["id"] == aid)["item_count"] == 0

    # 批量移入回收站 + 清空回收站
    assert (await c.post("/api/files/batch-delete", headers=H, json={"ids": [f2["id"]]})).status_code == 200
    assert (await c.get("/f/" + f2["id"])).status_code == 404
    emptied = await c.post("/api/files/trash/empty", headers=H)
    assert emptied.status_code == 200 and emptied.json()["deleted"] == 1
    assert fake.objects.get(("img", f2["object_key"])) is None
    trash = (await c.get("/api/files/trash?page=1&page_size=10", headers=H)).json()
    assert trash["total"] == 0


async def test_public_read_headers_range_and_visit_stats(app_client):
    c, _fake = app_client
    H = await _login(c)
    f = (await _upload(c, H, "img", name="r.png", seed=3)).json()

    r = await c.get(f"/f/{f['id']}")
    assert r.status_code == 200
    etag = r.headers["etag"]
    assert etag and f["etag"] in etag
    assert "max-age=3600" in r.headers["cache-control"]
    assert r.headers["accept-ranges"] == "bytes"

    r304 = await c.get(f"/f/{f['id']}", headers={"If-None-Match": etag})
    assert r304.status_code == 304 and r304.content == b""

    full = len(_make_png(seed=3))
    r_range = await c.get(f"/f/{f['id']}", headers={"Range": "bytes=10-19"})
    assert r_range.status_code == 206
    assert r_range.headers["content-range"] == f"bytes 10-19/{full}"
    assert len(r_range.content) == 10

    r_bad = await c.get(f"/f/{f['id']}", headers={"Range": "bytes=999999-"})
    assert r_bad.status_code == 416
    assert r_bad.headers["content-range"] == f"bytes */{full}"

    dl = await c.get(f"/api/files/{f['id']}/download", headers={**H, "Range": "bytes=0-9"})
    assert dl.status_code == 206 and len(dl.content) == 10
    assert dl.headers["content-range"] == f"bytes 0-9/{full}"

    # 派生图缓存头与 ETag 304
    v = await c.get(f"/v/{f['id']}/thumb")
    assert v.status_code == 200
    assert "max-age=604800" in v.headers["cache-control"]
    v304 = await c.get(f"/v/{f['id']}/thumb", headers={"If-None-Match": v.headers["etag"]})
    assert v304.status_code == 304

    # 访问统计：仅成功读取（200/206）计入；304 / 416 / 下载不计；同一 IP 当天 UV 只计 1
    ov = (await c.get("/api/dashboard/overview", headers=H)).json()
    assert ov["today_views"] == 3          # /f 200 + /f 206 + /v 200
    assert ov["today_unique_views"] == 1
    assert ov["total_views"] == ov["today_views"]
    assert ov["used_size"] >= ov["total_size"]
    assert ov["variant_size"] > 0


async def test_sync_isolates_derived_and_repairs(app_client):
    c, fake = app_client
    H = await _login(c)

    fake.objects[("img", "2024/a.png")] = (_make_png(seed=5), "image/png")
    fake.objects[("img", "2024/b.png")] = (_make_png(seed=6), "image/png")
    # 平台派生对象：即使存在于桶中，也绝不能被当成用户图片导入
    fake.objects[("img", "derived/123/thumb.webp")] = (b"fake-webp", "image/webp")

    sync = await c.post("/api/files/sync-from-rustfs", headers=H, json={"bucket": "img", "prefix": ""})
    assert sync.status_code == 200, sync.text
    data = sync.json()
    assert data["created"] == 2 and data["total"] == 2

    listing = (await c.get("/api/files?page=1&page_size=50", headers=H)).json()
    keys = {i["object_key"] for i in listing["items"]}
    assert keys == {"2024/a.png", "2024/b.png"}
    by_key = {i["object_key"]: i for i in listing["items"]}

    # 存储端删除 b：再次同步应识别并标记缺失（status=2），图库不再显示
    fake.objects.pop(("img", "2024/b.png"))
    sync2 = await c.post("/api/files/sync-from-rustfs", headers=H, json={"bucket": "img", "prefix": ""})
    assert sync2.status_code == 200
    assert sync2.json()["missing"] == 1
    b_detail = (await c.get(f"/api/files/{by_key['2024/b.png']['id']}", headers=H)).json()
    assert b_detail["status"] == 2
    listing2 = (await c.get("/api/files?page=1&page_size=50", headers=H)).json()
    assert {i["object_key"] for i in listing2["items"]} == {"2024/a.png"}

    # 历史污染：数据库里混入 derived 元数据记录
    fake.objects[("img", "2024/b.png")] = (_make_png(seed=6), "image/png")
    from app.db.base import AsyncSessionLocal
    from app.db.models import RustfsMetaData
    from app.utils.snowflake import gen_id

    async with AsyncSessionLocal() as session:
        session.add(
            RustfsMetaData(
                id=gen_id(), bucket="img", object_key="derived/old/thumb.webp",
                file_name="thumb.webp", ext="webp", size=9, status=1,
            )
        )
        await session.commit()

    diff = (await c.get("/api/files/diff?bucket=img", headers=H)).json()
    assert diff["counts"]["only_in_rustfs"] == 1
    assert diff["counts"]["derived_metadata"] == 1
    assert "2024/b.png" in diff["only_in_rustfs"]

    repaired = await c.post("/api/files/diff/repair?bucket=img", headers=H)
    assert repaired.status_code == 200, repaired.text
    rd = repaired.json()
    assert rd["revived"] == 1 and rd["cleaned_derived"] == 1
    listing3 = (await c.get("/api/files?page=1&page_size=50", headers=H)).json()
    assert {i["object_key"] for i in listing3["items"]} == {"2024/a.png", "2024/b.png"}


async def test_multi_user_share_platform_storage_and_asset_isolation(app_client):
    """管理员配置平台统一对象存储，多个用户共用；支持自助注册，普通用户资产隔离，管理员可查看全平台图片。"""
    c, _fake = app_client
    H = await _login(c)
    admin_id = (await c.get("/api/auth/me", headers=H)).json()["id"]

    # 管理员统一配置对象存储（全局唯一配置）
    await _set_storage(c, H, cdn="http://cdn-platform.test")
    admin_cfg = (await c.get("/api/settings/storage", headers=H)).json()
    assert admin_cfg["configured"] is True
    assert admin_cfg["endpoint_url"] == "http://127.0.0.1:9000"

    # 支持个人自助注册：新账号固定为普通用户，可登录使用；重复用户名被拒
    reg = await c.post(
        "/api/auth/register",
        json={"username": "bob", "password": "bob12345", "nickname": "Bob"},
    )
    assert reg.status_code == 200, reg.text
    bob = reg.json()
    assert bob["role"] == "user" and bob["username"] == "bob"
    dup_reg = await c.post("/api/auth/register", json={"username": "bob", "password": "bob12345"})
    assert dup_reg.status_code == 400
    HB = await _login_as(c, "bob", "bob12345")
    assert (await c.get("/api/users", headers=HB)).status_code == 403

    alice = await _create_user(c, H, "alice", "alice123", quota_gb=5)
    HA = await _login_as(c, "alice", "alice123")

    # 普通用户不能修改平台存储配置、管理存储桶、访问用户管理，但可管理自己的 S3 协议密钥
    assert (await c.put("/api/settings/storage", headers=HA, json={"endpoint_url": "http://x"})).status_code == 403
    assert (await c.get("/api/buckets", headers=HA)).status_code == 403
    assert (await c.get("/api/users", headers=HA)).status_code == 403
    assert (await c.get("/api/s3/config", headers=HA)).status_code == 200
    assert (await c.post("/api/s3/keys", headers=HA, json={"name": "my-key"})).status_code == 200
    assert (await c.get("/api/files/diff?bucket=img", headers=HA)).status_code == 403

    # 普通用户使用独立专属桶：写平台共享桶 img 无权限（403），只能写本人专属桶 u{雪花ID}
    f_admin = (await _upload(c, H, "img", name="admin.png", seed=11)).json()
    assert f_admin["owner_id"] == str(admin_id)
    assert f_admin["url"].startswith("http://cdn-platform.test/")
    assert (await _upload(c, HA, "img", name="denied.png", seed=12)).status_code == 403
    alice_b = f"u{alice['id']}"
    # 注册/创建用户只建本地桶配置，物理桶延迟到首次上传时按需创建（防止刷号建空桶）
    assert alice_b not in _fake.buckets
    f_alice = (await _upload(c, HA, alice_b, name="alice.png", seed=12)).json()
    assert alice_b in _fake.buckets  # 首次上传已自动补建专属物理桶
    assert f_alice["owner_id"] == str(alice["id"])
    assert f_alice["bucket"] == alice_b
    assert f_alice["url"].startswith(f"http://cdn-platform.test/{alice_b}/")
    assert not f_alice["object_key"].startswith(alice_b)

    # 不同用户各自独立记录（按归属隔离去重），不会秒传到他人记录
    same = await c.post(
        "/api/files/upload", headers=HA,
        files={"file": ("copy.png", _make_png(seed=11), "image/png")}, data={"bucket": alice_b},
    )
    assert same.status_code == 200, same.text
    assert same.json()["duplicate"] is False
    assert same.json()["id"] != f_admin["id"]
    again = await c.post(
        "/api/files/upload", headers=HA,
        files={"file": ("copy2.png", _make_png(seed=11), "image/png")}, data={"bucket": alice_b},
    )
    assert again.status_code == 200 and again.json()["duplicate"] is True
    assert again.json()["id"] == same.json()["id"]

    # 普通用户严格隔离：看不到/改不了/删不掉别人的文件
    assert (await c.get("/api/files", headers=HA)).json()["total"] == 2
    assert (await c.get(f"/api/files/{f_admin['id']}", headers=HA)).status_code == 404
    assert (await c.put(f"/api/files/{f_admin['id']}", headers=HA, json={"remark": "hack"})).status_code == 404
    assert (await c.delete(f"/api/files/{f_admin['id']}", headers=HA)).status_code == 404
    assert (await c.get("/api/files", headers=HB)).json()["total"] == 0
    assert (await c.get(f"/api/files/{f_alice['id']}", headers=HB)).status_code == 404

    # 管理员可以查看并管理全平台用户的图片
    admin_files = (await c.get("/api/files?page=1&page_size=50", headers=H)).json()
    assert {f_admin["id"], f_alice["id"], same.json()["id"]} <= {i["id"] for i in admin_files["items"]}
    assert (await c.get(f"/api/files/{f_alice['id']}", headers=H)).status_code == 200
    assert (await c.put(f"/api/files/{f_alice['id']}", headers=H, json={"remark": "admin-remark"})).status_code == 200

    # 别人把外链地址发给你，无需登录即可访问
    pub = await c.get(f"/f/{f_alice['id']}")
    assert pub.status_code == 200

    # 相册隔离
    album_a = (await c.post("/api/albums", headers=HA, json={"name": "Alice 相册"})).json()
    added = (await c.post(
        f"/api/albums/{album_a['id']}/items", headers=HA,
        json={"file_ids": [f_admin["id"], f_alice["id"]]},
    )).json()
    assert added["added"] == [f_alice["id"]] and added["item_count"] == 1
    assert (await c.get(f"/api/albums/{album_a['id']}", headers=H)).status_code == 404
    assert "Alice 相册" not in {a["name"] for a in (await c.get("/api/albums", headers=H)).json()}

    # 工作台统计：管理员统计全平台图片，普通用户仅统计自己的图片
    ov_admin = (await c.get("/api/dashboard/overview", headers=H)).json()
    assert ov_admin["total_count"] == 3 and ov_admin["album_count"] == 0
    ov_alice = (await c.get("/api/dashboard/overview", headers=HA)).json()
    assert ov_alice["total_count"] == 2 and ov_alice["album_count"] == 1
    ov_bob = (await c.get("/api/dashboard/overview", headers=HB)).json()
    assert ov_bob["total_count"] == 0

    # 自助注册的新用户同样自动获得专属桶配置，物理桶在首次使用时按需创建
    bob_b = f"u{bob['id']}"
    assert bob_b not in _fake.buckets
    f_bob = (await _upload(c, HB, bob_b, name="bob.png", seed=13)).json()
    assert bob_b in _fake.buckets
    assert f_bob["owner_id"] == str(bob["id"])
    assert f_bob["url"].startswith("http://cdn-platform.test/")
    assert (await c.get(f"/api/files/{f_bob['id']}", headers=HA)).status_code == 404
    assert (await c.get(f"/api/files/{f_bob['id']}", headers=H)).status_code == 200
    assert (await c.get(f"/f/{f_bob['id']}")).status_code == 200

    # 管理员用户列表包含占用信息
    users = (await c.get("/api/users", headers=H)).json()
    row = next(u for u in users if u["username"] == "alice")
    assert row["file_count"] == 2 and row["used_bytes"] > 0 and row["quota_gb"] == 5

    # 禁用用户后已有 Token 立即失效；重新启用并重置密码后可登录
    assert (await c.put(f"/api/users/{alice['id']}", headers=H, json={"status": 0})).status_code == 200
    assert (await c.get("/api/files", headers=HA)).status_code == 401
    assert (await c.put(f"/api/users/{alice['id']}", headers=H, json={"status": 1})).status_code == 200
    reset = await c.post(
        f"/api/users/{alice['id']}/reset-password", headers=H, json={"new_password": "newpass123"}
    )
    assert reset.status_code == 200
    HA2 = await _login_as(c, "alice", "newpass123")
    assert (await c.get("/api/files", headers=HA2)).json()["total"] == 2


async def test_quota_enforced_for_platform_and_user(app_client, monkeypatch):
    c, _fake = app_client
    H = await _login(c)
    carol = await _create_user(c, H, "carol", "carol123", quota_gb=2)
    HC = await _login_as(c, "carol", "carol123")

    carol_b = f"u{carol['id']}"
    f1 = await _upload(c, HC, carol_b, name="first.png", seed=21)
    assert f1.status_code == 200, f1.text

    # 模拟平台已用接近 1GB 配额：新内容被拒，命中秒传不受影响
    from app.services import file_service, storage_config

    cfg = storage_config.get_storage_config()
    monkeypatch.setattr(storage_config, "get_storage_config", lambda owner_id=None: replace(cfg, quota_gb=1))

    async def _used_platform(session, owner_id=None):
        return {"original": 1024 ** 3 - 8, "variants": 0, "total": 1024 ** 3 - 8}

    monkeypatch.setattr(file_service, "used_bytes", _used_platform)
    blocked = await _upload(c, HC, carol_b, name="new.png", seed=22)
    assert blocked.status_code == 413, blocked.text
    assert "平台存储配额不足" in blocked.json()["detail"]
    dup = await _upload(c, HC, carol_b, name="first-again.png", seed=21)
    assert dup.status_code == 200 and dup.json()["duplicate"] is True

    # 平台配额充足，但个人配额（2GB）不足 → 拒绝并提示个人配额
    monkeypatch.setattr(storage_config, "get_storage_config", lambda owner_id=None: replace(cfg, quota_gb=100))

    async def _used(session, owner_id=None):
        if owner_id == int(carol["id"]):
            return {"original": 2 * 1024 ** 3 - 8, "variants": 0, "total": 2 * 1024 ** 3 - 8}
        return {"original": 0, "variants": 0, "total": 0}

    monkeypatch.setattr(file_service, "used_bytes", _used)
    blocked_user = await _upload(c, HC, carol_b, name="over.png", seed=23)
    assert blocked_user.status_code == 413, blocked_user.text
    assert "个人存储配额不足" in blocked_user.json()["detail"]


async def test_animated_gif_gets_static_thumbnail(app_client):
    c, _fake = app_client
    H = await _login(c)
    resp = await c.post(
        "/api/files/upload", headers=H,
        files={"file": ("anim.gif", _make_gif(), "image/gif")}, data={"bucket": "img"},
    )
    assert resp.status_code == 200, resp.text
    fid = resp.json()["id"]
    info = await c.get(f"/api/files/{fid}", headers=H)
    assert info.json()["ext"] == "gif"

    variants = (await c.get(f"/api/files/{fid}/variants", headers=H)).json()
    kinds = {v["variant"]: v["status"] for v in variants}
    # 动图：生成首帧静态缩略/中图，不生成会丢动画的 compressed
    assert kinds.get("thumb") == "ready"
    assert "compressed" not in kinds or kinds["compressed"] != "ready"

    # 原图仍保持动画；/v thumb 正常返回 webp，且访问计入统计
    r = await c.get(f"/v/{fid}/thumb")
    assert r.status_code == 200 and r.headers["content-type"].startswith("image/webp")
    ov = (await c.get("/api/dashboard/overview", headers=H)).json()
    assert ov["today_views"] >= 1


async def test_trash_thumb_private_preview(app_client):
    """回收站缩略图仅登录本人/管理员可读；公开直链保持 404，恢复后预览失效。"""
    c, _fake = app_client
    H = await _login(c)
    alice = await _create_user(c, H, "alice", "alice123")
    HA = await _login_as(c, "alice", "alice123")
    resp = await c.post(
        "/api/files/upload", headers=HA,
        files={"file": ("preview.png", _make_png(), "image/png")},
        data={"bucket": f"u{alice['id']}"},
    )
    assert resp.status_code == 200, resp.text
    fid = resp.json()["id"]
    assert (await c.get(f"/v/{fid}/thumb")).status_code == 200

    assert (await c.delete(f"/api/files/{fid}", headers=HA)).status_code == 200
    assert (await c.get(f"/api/files/{fid}/trash-thumb")).status_code == 401
    assert (await c.get(f"/f/{fid}")).status_code == 404
    assert (await c.get(f"/v/{fid}/thumb")).status_code == 404

    own = await c.get(f"/api/files/{fid}/trash-thumb", headers=HA)
    assert own.status_code == 200, own.text
    assert own.headers["content-type"].startswith("image/webp")
    assert own.headers["cache-control"] == "private, no-store"

    await _create_user(c, H, "bob", "bob123")
    HB = await _login_as(c, "bob", "bob123")
    assert (await c.get(f"/api/files/{fid}/trash-thumb", headers=HB)).status_code == 404
    assert (await c.get(f"/api/files/{fid}/trash-thumb", headers=H)).status_code == 200

    assert (await c.post(f"/api/files/{fid}/restore", headers=HA)).status_code == 200
    assert (await c.get(f"/api/files/{fid}/trash-thumb", headers=HA)).status_code == 404
    assert (await c.get(f"/f/{fid}")).status_code == 200


async def test_sync_fills_image_dimensions(app_client):
    """同步/差异/修复都应把图片分辨率填充到 width/height 表字段。"""
    from sqlalchemy import select

    from app.db.base import AsyncSessionLocal
    from app.db.models import RustfsMetaData

    c, fake = app_client
    H = await _login(c)

    fake.objects[("img", "2024/dim.png")] = (_make_png(width=321, height=123), "image/png")
    fake.objects[("img", "2024/vector.svg")] = (
        b'<svg xmlns="http://www.w3.org/2000/svg" width="640" height="480" viewBox="0 0 640 480" content="'
        + b"x" * 9000 + b'"></svg>',
        "image/svg+xml",
    )
    # 扩展 WebP（VP8X）：PIL 解析截断字节会失败，应直接从 RIFF 头读出尺寸
    vp8x_payload = bytes([0x08, 0, 0, 0]) + (2720 - 1).to_bytes(3, "little") + (1536 - 1).to_bytes(3, "little")
    vp8x = (
        b"RIFF" + (4 + 8 + len(vp8x_payload)).to_bytes(4, "little") + b"WEBP"
        + b"VP8X" + len(vp8x_payload).to_bytes(4, "little") + vp8x_payload + b"\x00" * 128
    )
    fake.objects[("img", "2024/ext.webp")] = (vp8x, "image/webp")
    fake.objects[("img", "2024/readme.txt")] = (b"hello", "text/plain")

    sync = await c.post("/api/files/sync-from-rustfs", headers=H, json={"bucket": "img"})
    assert sync.status_code == 200, sync.text
    assert sync.json()["dimensions"] == 3
    listing = (await c.get("/api/files?page=1&page_size=50", headers=H)).json()
    by_key = {i["object_key"]: i for i in listing["items"]}
    assert (by_key["2024/dim.png"]["width"], by_key["2024/dim.png"]["height"]) == (321, 123)
    assert (by_key["2024/vector.svg"]["width"], by_key["2024/vector.svg"]["height"]) == (640, 480)
    assert (by_key["2024/ext.webp"]["width"], by_key["2024/ext.webp"]["height"]) == (2720, 1536)
    assert by_key["2024/readme.txt"]["width"] is None

    # 模拟历史记录缺宽高：差异分析应统计，增量同步应补上
    async with AsyncSessionLocal() as s:
        rec = await s.scalar(select(RustfsMetaData).where(RustfsMetaData.object_key == "2024/dim.png"))
        rec.width = None
        rec.height = None
        await s.commit()
    diff = (await c.get("/api/files/diff?bucket=img", headers=H)).json()
    assert diff["counts"]["missing_dimensions"] == 1

    sync2 = await c.post("/api/files/sync-from-rustfs", headers=H, json={"bucket": "img"})
    assert sync2.status_code == 200
    assert sync2.json()["dimensions"] == 1
    assert sync2.json()["updated"] == 1
    async with AsyncSessionLocal() as s:
        rec = await s.scalar(select(RustfsMetaData).where(RustfsMetaData.object_key == "2024/dim.png"))
        assert (rec.width, rec.height) == (321, 123)

    # 关闭开关时不应再填充分辨率
    async with AsyncSessionLocal() as s:
        rec = await s.scalar(select(RustfsMetaData).where(RustfsMetaData.object_key == "2024/dim.png"))
        rec.width = None
        rec.height = None
        await s.commit()
    sync3 = await c.post(
        "/api/files/sync-from-rustfs",
        headers=H,
        json={"bucket": "img", "fill_image_size": False},
    )
    assert sync3.status_code == 200
    assert sync3.json()["dimensions"] == 0
    async with AsyncSessionLocal() as s:
        rec = await s.scalar(select(RustfsMetaData).where(RustfsMetaData.object_key == "2024/dim.png"))
        assert rec.width is None

    # 一键修复同样能补全缺分辨率的记录
    repaired = await c.post("/api/files/diff/repair?bucket=img", headers=H)
    assert repaired.status_code == 200, repaired.text
    assert repaired.json()["dimensions"] == 1
    async with AsyncSessionLocal() as s:
        rec = await s.scalar(select(RustfsMetaData).where(RustfsMetaData.object_key == "2024/dim.png"))
        assert (rec.width, rec.height) == (321, 123)



async def test_sync_uses_object_metadata_without_downloading_bytes(app_client):
    """上传时写入 x-amz-meta-width/height；同步优先读元数据，零字节下载。"""
    from sqlalchemy import select

    from app.db.base import AsyncSessionLocal
    from app.db.models import RustfsMetaData

    c, fake = app_client
    H = await _login(c)

    # 网页/API 上传：PutObject 同时带上自定义元数据
    up = await _upload(c, H, "img", name="web-dim.png", seed=11)
    assert up.status_code == 200, up.text
    body_up = up.json()
    key_up = body_up["object_key"]
    meta_up = fake.metadata.get(("img", key_up), {})
    assert meta_up.get("width") and meta_up.get("height")
    assert (int(meta_up["width"]), int(meta_up["height"])) == (body_up["width"], body_up["height"])

    # 模拟外部直传到存储端、但自带宽高元数据的对象（DB 无记录、md5 可由 etag 得到）
    png = _make_png(777, 333, seed=3)
    fake.objects[("img", "2024/meta-only.png")] = (png, "image/png")
    fake.metadata[("img", "2024/meta-only.png")] = {"width": "777", "height": "333"}

    fake.body_reads.clear()
    sync = await c.post("/api/files/sync-from-rustfs", headers=H, json={"bucket": "img"})
    assert sync.status_code == 200, sync.text
    # 该对象在同步全程不应产生任何 GetObject/Range 字节下载
    assert not [r for r in fake.body_reads if r[1] == "2024/meta-only.png"]

    async with AsyncSessionLocal() as s:
        rec = await s.scalar(
            select(RustfsMetaData).where(RustfsMetaData.object_key == "2024/meta-only.png")
        )
        assert rec is not None
        assert (rec.width, rec.height) == (777, 333)


async def test_multipart_finalize_fills_dimensions_from_memory(app_client):
    """分片合并时直接复用网关内存分片头解析宽高并写入对象元数据，零额外下载。"""
    from app.clients import rustfs
    from app.db.base import AsyncSessionLocal
    from app.services import s3_service
    from app.utils.hash import md5_of_bytes

    c, fake = app_client
    H = await _login(c)
    me = (await c.get("/api/auth/me", headers=H)).json()
    owner_id = int(me["id"])

    png = _make_png(555, 222, seed=9)
    uid = "pytest-mp-dim-1"
    phys_key = "2026/mp-dim.png"
    rustfs.remember_multipart_meta(uid, "img", phys_key, "image/png", owner_id=owner_id)
    mid = 37  # 宽高信息在文件头前几十字节内，跨分片边界也要能拼出
    rustfs._buffer_part(uid, 1, png[:mid], "img", phys_key, owner_id=owner_id)
    rustfs._buffer_part(uid, 2, png[mid:], "img", phys_key, owner_id=owner_id)
    try:
        head_bytes = rustfs.peek_multipart_head(uid)
        assert len(head_bytes) == len(png)
        # 模拟存储端合并完成：ContentType 被写成 Complete 的 application/xml，且无宽高元数据
        fake.objects[("img", phys_key)] = (png, "application/xml")
        fake.body_reads.clear()

        async with AsyncSessionLocal() as s:
            rec = await s3_service.finalize_multipart(
                s, "img", phys_key,
                content_type="image/png",
                content_md5=md5_of_bytes(png),
                owner_id=owner_id,
                head_bytes=head_bytes,
            )
        assert rec is not None
        assert (rec.width, rec.height) == (555, 222)
        assert rec.content_type == "image/png"
        assert not [r for r in fake.body_reads if r[1] == phys_key]
        assert fake.metadata[("img", phys_key)].get("width") == "555"
        assert fake.metadata[("img", phys_key)].get("height") == "222"
    finally:
        rustfs.discard_multipart(uid)
