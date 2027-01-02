"""MiniPic CLI 测试：用本地 Mock HTTP 服务验证鉴权、请求构造与输出。"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
CLI_SCRIPT = REPO_ROOT / "cli" / "minipic_cli.py"
SKILL_SCRIPT = REPO_ROOT / "skills" / "minipic-cli" / "scripts" / "minipic_cli.py"
RAW_TOKEN = "mtr_" + "a" * 32


def _make_jwt(exp: int) -> str:
    header = base64.urlsafe_b64encode(json.dumps({"alg": "HS256", "typ": "JWT"}).encode()).decode().rstrip("=")
    payload = base64.urlsafe_b64encode(
        json.dumps({"sub": "1", "username": "admin", "exp": exp}).encode()
    ).decode().rstrip("=")
    return f"{header}.{payload}.sig"


class MockServer:
    """极简 HTTP Mock：handler(req) -> (status, body) / (status, body, content_type)。"""

    def __init__(self, handler: Callable[[dict[str, Any]], tuple]) -> None:
        self.handler = handler
        self.requests: list[dict[str, Any]] = []
        outer = self

        class _Handler(BaseHTTPRequestHandler):
            def _handle(self, method: str) -> None:
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length else b""
                parsed = None
                if raw and "application/json" in (self.headers.get("Content-Type") or ""):
                    parsed = json.loads(raw.decode("utf-8"))
                req = {
                    "method": method,
                    "path": self.path,
                    "headers": {k.lower(): v for k, v in self.headers.items()},
                    "body": parsed,
                    "raw": raw,
                }
                outer.requests.append(req)
                result = outer.handler(req)
                status = result[0]
                body = result[1]
                ctype = result[2] if len(result) > 2 else "application/json"
                if isinstance(body, bytes):
                    payload = body
                elif isinstance(body, str):
                    payload = body.encode("utf-8")
                else:
                    payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def do_GET(self) -> None:
                self._handle("GET")

            def do_POST(self) -> None:
                self._handle("POST")

            def do_PUT(self) -> None:
                self._handle("PUT")

            def do_PATCH(self) -> None:
                self._handle("PATCH")

            def do_DELETE(self) -> None:
                self._handle("DELETE")

            def log_message(self, *args: Any) -> None:
                return

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.base_url = f"http://127.0.0.1:{self._server.server_address[1]}"
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    def __enter__(self) -> "MockServer":
        self._thread.start()
        return self

    def __exit__(self, *exc: Any) -> None:
        self._server.shutdown()
        self._server.server_close()


def _run_cli(
    args: list[str],
    env_extra: dict[str, str] | None = None,
    cwd: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    for key in list(env):
        if key.startswith("MINIPIC_"):
            env.pop(key, None)
    env["PYTHONIOENCODING"] = "utf-8"
    env.update(env_extra or {})
    return subprocess.run(
        [sys.executable, str(CLI_SCRIPT), *args],
        cwd=str(cwd or REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )


def _parse_json(proc: subprocess.CompletedProcess[str]) -> dict[str, Any]:
    assert proc.stdout.strip(), f"空输出，stderr={proc.stderr}"
    return json.loads(proc.stdout)


@pytest.fixture()
def config_path(tmp_path: Path) -> Path:
    return tmp_path / "minipic-config.json"


def _default_handler(state: dict[str, Any], req: dict[str, Any]) -> tuple:
    path = req["path"].split("?", 1)[0]
    if req["method"] == "GET" and path == "/openapi/minipic/me":
        return 200, {"token": {"prefix": "mtr_aaaa", "scopes": ["upload", "read", "delete"]}, "user": {"username": "admin", "role": "admin"}}
    if req["method"] == "POST" and path == "/api/auth/login-by-token":
        state["logins"] = state.get("logins", 0) + 1
        assert (req["body"] or {}).get("token") == RAW_TOKEN
        return 200, {"access_token": _make_jwt(int(time.time()) + 3600), "expires_in": 3600}
    if req["method"] == "GET" and path == "/api/auth/me":
        return 200, {"id": "1", "username": "admin", "role": "admin", "nickname": "管理员"}
    if req["method"] == "GET" and path == "/api/files":
        return 200, {
            "items": [
                {"id": "1001", "original_name": "a.png", "size": 12, "bucket": "img"},
                {"id": "1002", "original_name": "b.jpg", "size": 34, "bucket": "img"},
            ],
            "total": 2,
            "page": 1,
            "page_size": 2,
        }
    if req["method"] == "POST" and path == "/api/files/upload":
        return 200, {"id": "2001", "original_name": "upload.png", "bucket": "img", "url": "/proxy/plain/img/2026/x.png"}
    if req["method"] == "POST" and path == "/api/files/trash/empty":
        return 200, {"deleted": 3}
    if req["method"] == "DELETE" and path.startswith("/api/files/") and path.endswith("/purge"):
        return 200, {"purged": True}
    if req["method"] == "GET" and path == "/api/users":
        return 403, {"detail": "需要管理员权限"}
    if req["method"] == "GET" and path == "/api/settings/site":
        return 200, {
            "site_name": "MiniPic",
            "site_subtitle": "MINIPIC",
            "hotlink_enabled": False,
            "smtp_password_set": True,
            "updated_by": "admin",
        }
    if req["method"] == "PUT" and path == "/api/settings/site":
        return 200, {"site_name": (req["body"] or {}).get("site_name"), "received": req["body"]}
    return 404, {"detail": f"未匹配的 Mock 路由：{req['method']} {req['path']}"}


def test_commands_catalog_json(config_path: Path) -> None:
    proc = _run_cli(["commands", "--json"], {"MINIPIC_CONFIG": str(config_path)})
    assert proc.returncode == 0, proc.stderr
    payload = _parse_json(proc)
    assert payload["ok"] is True
    commands = {item["command"] for item in payload["data"]}
    assert {"status", "config set", "files list", "files upload", "settings site-set", "openapi upload"} <= commands
    assert len(commands) > 60


def test_config_set_verify_and_token_login_cache(config_path: Path) -> None:
    state: dict[str, Any] = {}
    with MockServer(lambda req: _default_handler(state, req)) as server:
        env = {"MINIPIC_CONFIG": str(config_path)}
        proc = _run_cli(
            ["config", "set", "--url", server.base_url, "--token", RAW_TOKEN, "--json"], env
        )
        assert proc.returncode == 0, proc.stdout + proc.stderr
        payload = _parse_json(proc)
        assert payload["ok"] is True
        assert payload["data"]["verified"] is True
        assert payload["data"]["token"] != RAW_TOKEN  # 只输出掩码

        saved = json.loads(config_path.read_text(encoding="utf-8"))
        assert saved["profiles"]["default"]["token"] == RAW_TOKEN
        assert saved["profiles"]["default"]["url"] == server.base_url
        assert saved["profiles"]["default"]["jwt"]

        # 管理命令：使用缓存 JWT，不再重复登录
        proc = _run_cli(["files", "list", "--page-size", "2", "--json"], env)
        assert proc.returncode == 0, proc.stdout + proc.stderr
        payload = _parse_json(proc)
        assert payload["data"]["total"] == 2
        assert len(payload["data"]["items"]) == 2
        file_req = server.requests[-1]
        assert file_req["path"] == "/api/files?page_size=2"
        assert file_req["headers"]["authorization"].startswith("Bearer ey")

        proc = _run_cli(["auth", "whoami", "--json"], env)
        assert proc.returncode == 0
        assert _parse_json(proc)["data"]["username"] == "admin"
        assert state.get("logins") == 1

        # 人类可读表格输出
        proc = _run_cli(["files", "list"], env)
        assert proc.returncode == 0
        assert "original_name" in proc.stdout and "a.png" in proc.stdout


def test_env_token_override_without_config(tmp_path: Path, config_path: Path) -> None:
    state: dict[str, Any] = {}
    with MockServer(lambda req: _default_handler(state, req)) as server:
        env = {
            "MINIPIC_CONFIG": str(config_path),
            "MINIPIC_URL": server.base_url,
            "MINIPIC_TOKEN": RAW_TOKEN,
        }
        png = tmp_path / "demo.png"
        png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 16)
        proc = _run_cli(["files", "upload", str(png), "--bucket", "img", "--json"], env)
        assert proc.returncode == 0, proc.stdout + proc.stderr
        assert _parse_json(proc)["data"]["id"] == "2001"
        upload_req = server.requests[-1]
        assert upload_req["path"] == "/api/files/upload"
        assert upload_req["headers"]["content-type"].startswith("multipart/form-data; boundary=")
        raw = upload_req["raw"].decode("utf-8", errors="replace")
        assert 'name="bucket"' in raw and "img" in raw
        assert 'filename="demo.png"' in raw
        # 环境变量方式不写本地配置
        assert not config_path.exists()


def test_destructive_requires_yes(config_path: Path) -> None:
    state: dict[str, Any] = {}
    with MockServer(lambda req: _default_handler(state, req)) as server:
        env = {"MINIPIC_CONFIG": str(config_path)}
        _run_cli(["config", "set", "--url", server.base_url, "--token", RAW_TOKEN, "--json"], env)
        before = len(server.requests)
        proc = _run_cli(["files", "empty-trash", "--json"], env)
        assert proc.returncode == 5, proc.stdout + proc.stderr
        payload = _parse_json(proc)
        assert payload["ok"] is False and payload["error"]["code"] == "confirm_required"
        assert len(server.requests) == before

        proc = _run_cli(["files", "empty-trash", "--yes", "--json"], env)
        assert proc.returncode == 0, proc.stdout + proc.stderr
        assert _parse_json(proc)["data"]["deleted"] == 3


def test_dry_run_does_not_send_request(config_path: Path) -> None:
    state: dict[str, Any] = {}
    with MockServer(lambda req: _default_handler(state, req)) as server:
        env = {"MINIPIC_CONFIG": str(config_path)}
        _run_cli(["config", "set", "--url", server.base_url, "--token", RAW_TOKEN, "--json"], env)
        before = len(server.requests)
        proc = _run_cli(["files", "purge", "1001", "--yes", "--dry-run", "--json"], env)
        assert proc.returncode == 0, proc.stdout + proc.stderr
        data = _parse_json(proc)["data"]
        assert data["dry_run"] is True and data["method"] == "DELETE"
        assert data["url"].endswith("/api/files/1001/purge")
        assert len(server.requests) == before


def test_api_error_envelope(config_path: Path) -> None:
    state: dict[str, Any] = {}
    with MockServer(lambda req: _default_handler(state, req)) as server:
        env = {"MINIPIC_CONFIG": str(config_path)}
        _run_cli(["config", "set", "--url", server.base_url, "--token", RAW_TOKEN, "--json"], env)
        proc = _run_cli(["users", "list", "--json"], env)
        assert proc.returncode == 1
        payload = _parse_json(proc)
        assert payload["ok"] is False
        assert payload["error"]["code"] == "api_error"
        assert payload["error"]["status"] == 403
        assert "需要管理员权限" in payload["error"]["message"]
        assert payload["error"].get("hint")

        proc = _run_cli(["users", "list"], env)
        assert proc.returncode == 1
        assert "需要管理员权限" in proc.stderr


def test_settings_site_set_merges_current(config_path: Path) -> None:
    state: dict[str, Any] = {}
    with MockServer(lambda req: _default_handler(state, req)) as server:
        env = {"MINIPIC_CONFIG": str(config_path)}
        _run_cli(["config", "set", "--url", server.base_url, "--token", RAW_TOKEN, "--json"], env)
        proc = _run_cli(["settings", "site-set", "site_name=NewName", "hotlink_enabled=true", "--json"], env)
        assert proc.returncode == 0, proc.stdout + proc.stderr
        put_req = server.requests[-1]
        assert put_req["method"] == "PUT"
        body = put_req["body"]
        assert body["site_name"] == "NewName"
        assert body["hotlink_enabled"] is True
        assert body["site_subtitle"] == "MINIPIC"  # 合并保留原值
        assert "smtp_password_set" not in body  # 只回传可写入字段
        assert set(body) == {"site_name", "site_subtitle", "hotlink_enabled"}

        proc = _run_cli(["settings", "site-set", "not_a_field=1", "--json"], env)
        assert proc.returncode == 2
        assert _parse_json(proc)["error"]["code"] == "usage"


def test_config_show_masks_token(config_path: Path) -> None:
    config_path.write_text(
        json.dumps({"default_profile": "default", "profiles": {"default": {"url": "https://pic.example.com", "token": RAW_TOKEN, "jwt": "x.y.z", "jwt_exp": 1}}}),
        encoding="utf-8",
    )
    proc = _run_cli(["config", "show", "--json"], {"MINIPIC_CONFIG": str(config_path)})
    assert proc.returncode == 0, proc.stderr
    data = _parse_json(proc)["data"]
    assert data["url"] == "https://pic.example.com"
    assert RAW_TOKEN not in proc.stdout
    assert data["jwt_cached"] is False


def test_missing_config_returns_auth_exit_code(config_path: Path) -> None:
    proc = _run_cli(["status", "--json"], {"MINIPIC_CONFIG": str(config_path)})
    assert proc.returncode == 3
    payload = _parse_json(proc)
    assert payload["ok"] is False and payload["error"]["code"] == "config"


def test_skill_script_matches_cli() -> None:
    assert SKILL_SCRIPT.is_file(), "缺少技能内置 CLI 脚本，请同步 skills/minipic-cli/scripts/minipic_cli.py"
    canonical = hashlib.sha256(CLI_SCRIPT.read_bytes()).hexdigest()
    bundled = hashlib.sha256(SKILL_SCRIPT.read_bytes()).hexdigest()
    assert canonical == bundled, "技能内 CLI 脚本与 cli/minipic_cli.py 不一致，请重新复制同步"
