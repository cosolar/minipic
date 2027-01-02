#!/usr/bin/env python3
"""MiniPic CLI：MiniPic 图床平台的命令行控制工具。

只用 Python 标准库实现（Python 3.10+），可直接复制到任意机器运行：
  python minipic_cli.py status --json

鉴权说明：
- 在 MiniPic 网页「API 管理」创建个人 API Token（mtr_...），通过
  `minipic-cli config set --url https://pic.minims.cn --token mtr_xxx` 保存。
- 管理类命令会自动用 API Token 换取短期 JWT（/api/auth/login-by-token）并缓存；
  `/openapi/minipic/*` 命令直接使用 Token 本身（受 Token scopes 约束）。
- 也可用环境变量 MINIPIC_URL / MINIPIC_TOKEN / MINIPIC_PROFILE 覆盖配置，
  适合 CI 与 AI Agent 临时授权。

退出码：
  0 成功；1 接口错误；2 用法错误；3 配置/鉴权错误；4 网络错误；5 需要 --yes 确认。
"""
from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import os
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2
EXIT_AUTH = 3
EXIT_NETWORK = 4
EXIT_CONFIRM = 5


def _detect_version() -> str:
    # 优先读取仓库内 pyproject.toml（未重新安装时元数据可能滞后），其次包元数据
    for base in Path(__file__).resolve().parents:
        candidate = base / "pyproject.toml"
        if candidate.is_file():
            try:
                text = candidate.read_text(encoding="utf-8")
                if 'name = "minipic"' in text:
                    for line in text.splitlines():
                        if line.strip().startswith("version ="):
                            return line.split("=", 1)[1].strip().strip('"').strip("'")
            except OSError:
                pass
    try:
        from importlib.metadata import PackageNotFoundError
        from importlib.metadata import version as _pkg_version

        try:
            return _pkg_version("minipic")
        except PackageNotFoundError:
            pass
    except Exception:
        pass
    return "dev"


VERSION = _detect_version()


# ---------------------------------------------------------------------------
# 错误与基础工具
# ---------------------------------------------------------------------------


class CliError(Exception):
    """可预期错误：带退出码、错误码与排查提示。"""

    def __init__(
        self,
        message: str,
        *,
        code: str = "error",
        exit_code: int = EXIT_ERROR,
        status: int | None = None,
        hint: str | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.exit_code = exit_code
        self.status = status
        self.hint = hint


class ApiError(CliError):
    def __init__(self, message: str, *, status: int) -> None:
        hint = None
        if status == 401:
            hint = "Token 无效/过期/已吊销，或 Token 所属账号无权限；请重新执行 config set 或更换 Token"
        elif status == 403:
            hint = "当前账号权限不足（例如需要管理员），请使用管理员账号创建的 Token"
        super().__init__(message, code="api_error", exit_code=EXIT_ERROR, status=status, hint=hint)


def _normalize_url(url: str) -> str:
    url = (url or "").strip().rstrip("/")
    if not url:
        return url
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    return url


def _mask(token: str | None) -> str | None:
    if not token:
        return None
    if len(token) <= 12:
        return token[:4] + "***"
    return token[:8] + "…" + token[-4:]


def _mask_url(url: str) -> str:
    parsed = urllib.parse.urlsplit(url)
    if parsed.query:
        return urllib.parse.urlunsplit(parsed._replace(query="<query>"))
    return url


def _parse_scalar(raw: str) -> Any:
    low = raw.lower()
    if low == "true":
        return True
    if low == "false":
        return False
    if low in ("null", "none"):
        return None
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, ValueError):
        return raw


def _parse_kv(pairs: list[str] | None, *, flag: str = "key=value") -> dict[str, Any]:
    out: dict[str, Any] = {}
    for item in pairs or []:
        if "=" not in item:
            raise CliError(f"参数格式应为 {flag}：{item}", code="usage", exit_code=EXIT_USAGE)
        key, raw = item.split("=", 1)
        key = key.strip()
        if not key:
            raise CliError(f"缺少参数名：{item}", code="usage", exit_code=EXIT_USAGE)
        out[key] = _parse_scalar(raw)
    return out


def _parse_list(value: str | None) -> list[str] | None:
    if value is None:
        return None
    text = value.strip()
    if not text:
        return []
    if text.startswith("["):
        try:
            parsed = json.loads(text)
            if isinstance(parsed, list):
                return [str(x).strip() for x in parsed if str(x).strip()]
        except json.JSONDecodeError:
            pass
    return [part.strip() for part in text.split(",") if part.strip()]


def _pick(args: argparse.Namespace, mapping: dict[str, str]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for arg_name, api_name in mapping.items():
        value = getattr(args, arg_name, None)
        if value is not None:
            out[api_name] = value
    return out


def _seg(value: Any) -> str:
    return urllib.parse.quote(str(value), safe="")


def _kv(pairs: list[str] | None) -> dict[str, str]:
    out: dict[str, str] = {}
    for item in pairs or []:
        if "=" not in item:
            raise CliError(f"--query 参数格式应为 key=value：{item}", code="usage", exit_code=EXIT_USAGE)
        key, value = item.split("=", 1)
        out[key.strip()] = value
    return out


# ---------------------------------------------------------------------------
# 本地配置与档案（~/.minipic/config.json）
# ---------------------------------------------------------------------------


def config_path() -> Path:
    override = os.environ.get("MINIPIC_CONFIG")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".minipic" / "config.json"


def load_config() -> dict[str, Any]:
    path = config_path()
    if not path.is_file():
        return {"default_profile": "default", "profiles": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CliError(
            f"读取配置文件失败：{exc}",
            code="config",
            exit_code=EXIT_AUTH,
            hint=f"请检查或删除损坏的配置文件：{path}",
        ) from exc
    if not isinstance(data, dict):
        return {"default_profile": "default", "profiles": {}}
    data.setdefault("default_profile", "default")
    data.setdefault("profiles", {})
    return data


def save_config(cfg: dict[str, Any]) -> None:
    path = config_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)
        if os.name != "nt":
            try:
                os.chmod(path, 0o600)
            except OSError:
                pass
    except OSError as exc:
        raise CliError(f"写入配置文件失败：{exc}", code="config", exit_code=EXIT_AUTH) from exc


def _profile_name(args: argparse.Namespace, cfg: dict[str, Any] | None = None) -> str:
    cfg = cfg if cfg is not None else load_config()
    return (
        getattr(args, "profile", None)
        or os.environ.get("MINIPIC_PROFILE")
        or cfg.get("default_profile")
        or "default"
    )


@dataclass
class Settings:
    profile: str
    url: str | None
    token: str | None
    jwt: str | None = None
    jwt_exp: int = 0

    @classmethod
    def from_args(cls, args: argparse.Namespace) -> "Settings":
        cfg = load_config()
        profile = _profile_name(args, cfg)
        prof = (cfg.get("profiles") or {}).get(profile) or {}
        url = getattr(args, "url", None) or os.environ.get("MINIPIC_URL") or prof.get("url")
        token = getattr(args, "token", None) or os.environ.get("MINIPIC_TOKEN") or prof.get("token")
        token_from_cfg = bool(prof.get("token")) and token == prof.get("token")
        jwt = prof.get("jwt") if token_from_cfg else None
        jwt_exp = int(prof.get("jwt_exp") or 0) if token_from_cfg else 0
        return cls(
            profile=profile,
            url=_normalize_url(url) if url else None,
            token=token,
            jwt=jwt,
            jwt_exp=jwt_exp,
        )


def _cache_jwt(settings: Settings) -> None:
    try:
        cfg = load_config()
        prof = (cfg.get("profiles") or {}).get(settings.profile)
        if not prof or prof.get("token") != settings.token:
            return
        prof["jwt"] = settings.jwt
        prof["jwt_exp"] = settings.jwt_exp
        save_config(cfg)
    except CliError:
        pass


def _jwt_exp(token: str) -> int:
    try:
        payload = token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        data = json.loads(base64.urlsafe_b64decode(payload).decode("utf-8"))
        return int(data.get("exp") or 0)
    except Exception:
        return 0


# ---------------------------------------------------------------------------
# HTTP 客户端（标准库 urllib）
# ---------------------------------------------------------------------------


def _encode_multipart(
    fields: dict[str, Any], files: list[tuple[str, Path]]
) -> tuple[bytes, str]:
    boundary = "----MinipicCli" + uuid.uuid4().hex
    chunks: list[bytes] = []
    for key, value in fields.items():
        if value is None:
            continue
        if isinstance(value, bool):
            value = "true" if value else "false"
        chunks.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode(
                "utf-8"
            )
        )
    for field, path in files:
        if not path.is_file():
            raise CliError(f"文件不存在：{path}", code="usage", exit_code=EXIT_USAGE)
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        chunks.append(
            (
                f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"; '
                f'filename="{path.name}"\r\nContent-Type: {mime}\r\n\r\n'
            ).encode("utf-8")
        )
        chunks.append(path.read_bytes())
        chunks.append(b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def _extract_error(status: int, raw: bytes) -> str:
    text = raw.decode("utf-8", errors="replace").strip()
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, ValueError):
        return f"HTTP {status}: {text[:300] or '空响应'}"
    if isinstance(data, dict):
        detail = data.get("detail")
        if isinstance(detail, str) and detail:
            return detail
        if isinstance(detail, list):
            parts = []
            for item in detail:
                if isinstance(item, dict):
                    loc = ".".join(str(x) for x in (item.get("loc") or []) if x != "body")
                    msg = item.get("msg") or json.dumps(item, ensure_ascii=False)
                    parts.append(f"{loc}: {msg}" if loc else str(msg))
                else:
                    parts.append(str(item))
            return "；".join(parts) or f"HTTP {status}"
        message = data.get("message")
        if isinstance(message, str) and message:
            return message
    return f"HTTP {status}: {text[:300]}"


class Client:
    def __init__(self, settings: Settings, *, timeout: float = 30.0, dry_run: bool = False) -> None:
        if not settings.url:
            raise CliError(
                "未配置服务地址",
                code="config",
                exit_code=EXIT_AUTH,
                hint="运行 minipic-cli config set --url https://pic.minims.cn --token mtr_xxx，或设置环境变量 MINIPIC_URL / MINIPIC_TOKEN",
            )
        self.settings = settings
        self.base_url = settings.url.rstrip("/")
        self.timeout = timeout
        self.dry_run = dry_run

    def ensure_jwt(self) -> str:
        st = self.settings
        if self.dry_run:
            return "<dry-run>"
        if st.jwt and st.jwt_exp - 60 > time.time():
            return st.jwt
        if not st.token:
            raise CliError(
                "未配置 API Token",
                code="auth",
                exit_code=EXIT_AUTH,
                hint="运行 minipic-cli config set --url <服务地址> --token mtr_xxx，或设置环境变量 MINIPIC_TOKEN",
            )
        data = self.request(
            "POST", "/api/auth/login-by-token", json_body={"token": st.token}, auth="none"
        )
        jwt = data.get("access_token") if isinstance(data, dict) else None
        if not jwt:
            raise CliError("Token 登录失败：响应缺少 access_token", code="auth", exit_code=EXIT_AUTH)
        exp = _jwt_exp(jwt)
        if not exp:
            exp = int(time.time() + float((data or {}).get("expires_in") or 3600))
        st.jwt = jwt
        st.jwt_exp = exp
        _cache_jwt(st)
        return jwt

    def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: Any = None,
        form: dict[str, Any] | None = None,
        multipart: dict[str, Any] | None = None,
        auth: str = "jwt",
        expect: str = "json",
        optional: bool = False,
    ) -> Any:
        method = method.upper()
        url = self.base_url + path
        if params:
            clean = {k: v for k, v in params.items() if v is not None}
            if clean:
                url += "?" + urllib.parse.urlencode(clean, doseq=True)
        headers: dict[str, str] = {
            "Accept": "application/json",
            "User-Agent": f"minipic-cli/{VERSION}",
        }
        data: bytes | None = None
        if multipart is not None:
            data, content_type = _encode_multipart(
                multipart.get("fields") or {}, multipart.get("files") or []
            )
            headers["Content-Type"] = content_type
        elif json_body is not None:
            data = json.dumps(json_body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"
        elif form is not None:
            data = urllib.parse.urlencode(form).encode("utf-8")
            headers["Content-Type"] = "application/x-www-form-urlencoded"

        if auth == "jwt":
            headers["Authorization"] = "Bearer " + self.ensure_jwt()
        elif auth == "token":
            if not self.settings.token:
                raise CliError(
                    "未配置 API Token",
                    code="auth",
                    exit_code=EXIT_AUTH,
                    hint="运行 minipic-cli config set --url <服务地址> --token mtr_xxx，或设置环境变量 MINIPIC_TOKEN",
                )
            headers["Authorization"] = "Bearer " + self.settings.token
        elif auth != "none":
            raise CliError(f"未知鉴权方式：{auth}", code="usage", exit_code=EXIT_USAGE)

        if self.dry_run:
            return {
                "dry_run": True,
                "method": method,
                "url": _mask_url(url),
                "auth": auth,
                "body": json_body,
            }

        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read()
                content_type = resp.headers.get("Content-Type", "")
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            message = _extract_error(exc.code, raw)
            if optional:
                return {"error": message, "status": exc.code}
            raise ApiError(message, status=exc.code) from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            if optional:
                return {"error": f"网络请求失败：{exc}"}
            raise CliError(
                f"网络请求失败：{exc}",
                code="network",
                exit_code=EXIT_NETWORK,
                hint=f"请检查服务地址是否正确、网络是否可达：{self.base_url}",
            ) from None

        if expect == "bytes":
            return raw
        text = raw.decode("utf-8", errors="replace").strip()
        if not text:
            return None
        if "json" in content_type.lower() or text[:1] in ("{", "["):
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                pass
        return text


# ---------------------------------------------------------------------------
# 输出渲染
# ---------------------------------------------------------------------------


def _display_width(text: str) -> int:
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in text)


def _truncate(text: str, limit: int = 64) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 1] + "…"


def _cell(value: Any, limit: int = 64) -> str:
    if value is None:
        return "-"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (dict, list)):
        text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    else:
        text = str(value)
    text = text.replace("\r", " ").replace("\n", " ")
    return _truncate(text, limit)


def _render_table(rows: list[Any]) -> str:
    if not rows:
        return "（空）"
    dict_rows = [r for r in rows if isinstance(r, dict)]
    if not dict_rows:
        return "\n".join(_cell(r, limit=200) for r in rows)
    columns: list[str] = []
    for row in dict_rows:
        for key in row:
            if key not in columns:
                columns.append(key)
    table = [[_cell(row.get(col)) for col in columns] for row in dict_rows]
    widths = [
        max(_display_width(col), *(_display_width(line[i]) for line in table))
        for i, col in enumerate(columns)
    ]
    header = "  ".join(col + " " * (widths[i] - _display_width(col)) for i, col in enumerate(columns))
    sep = "  ".join("-" * width for width in widths)
    lines = [header.rstrip(), sep.rstrip()]
    for line in table:
        lines.append(
            "  ".join(cell + " " * (widths[i] - _display_width(cell)) for i, cell in enumerate(line)).rstrip()
        )
    return "\n".join(lines)


_LIST_KEYS = ("items", "files", "list", "logs", "tasks", "records", "data", "results")


def render_human(data: Any) -> None:
    if data is None:
        print("（无返回内容）")
        return
    if isinstance(data, list):
        print(_render_table(data))
        return
    if isinstance(data, dict):
        list_key = next((k for k in _LIST_KEYS if isinstance(data.get(k), list)), None)
        if list_key:
            for key, value in data.items():
                if key == list_key:
                    continue
                print(f"{key}: {_cell(value, limit=200)}")
            print(_render_table(data[list_key]))
            return
        for key, value in data.items():
            if isinstance(value, (dict, list)) and value:
                print(f"{key}:")
                print(json.dumps(value, ensure_ascii=False, indent=2))
            else:
                print(f"{key}: {_cell(value, limit=500)}")
        return
    print(data)


def emit_json(data: Any) -> None:
    print(json.dumps({"ok": True, "data": data}, ensure_ascii=False, indent=2))


class Context:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.json_mode = bool(getattr(args, "json_mode", False))
        self.yes = bool(getattr(args, "yes", False))
        self._client: Client | None = None

    @property
    def client(self) -> Client:
        if self._client is None:
            self._client = Client(
                Settings.from_args(self.args),
                timeout=float(getattr(self.args, "timeout", 30.0) or 30.0),
                dry_run=bool(getattr(self.args, "dry_run", False)),
            )
        return self._client

    def emit(self, data: Any) -> None:
        if self.json_mode:
            emit_json(data)
        else:
            render_human(data)


def _confirm(ctx: Context, message: str) -> None:
    if ctx.yes:
        return
    raise CliError(
        message,
        code="confirm_required",
        exit_code=EXIT_CONFIRM,
        hint="该操作不可恢复，确认执行请追加 --yes",
    )


def _emit_error(exc: CliError, json_mode: bool) -> None:
    if json_mode:
        payload: dict[str, Any] = {
            "ok": False,
            "error": {"code": exc.code, "message": str(exc)},
        }
        if exc.status is not None:
            payload["error"]["status"] = exc.status
        if exc.hint:
            payload["error"]["hint"] = exc.hint
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return
    print(f"错误：{exc}", file=sys.stderr)
    if exc.hint:
        print(f"提示：{exc.hint}", file=sys.stderr)


# ---------------------------------------------------------------------------
# 命令处理器：状态、配置、鉴权、通用请求
# ---------------------------------------------------------------------------


def cmd_status(args: argparse.Namespace, ctx: Context) -> Any:
    c = ctx.client
    return {
        "server": c.base_url,
        "profile": c.settings.profile,
        "health": c.request("GET", "/healthz", auth="none", optional=True),
        "site": c.request("GET", "/api/site/info", auth="none", optional=True),
        "token": c.request("GET", "/openapi/minipic/me", auth="token", optional=True),
        "user": c.request("GET", "/api/auth/me", auth="jwt", optional=True),
    }


def cmd_auth_whoami(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request("GET", "/api/auth/me", auth="jwt")


def cmd_auth_token_info(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request("GET", "/openapi/minipic/me", auth="token")


def cmd_config_show(args: argparse.Namespace, ctx: Context) -> Any:
    cfg = load_config()
    settings = Settings.from_args(args)
    prof = (cfg.get("profiles") or {}).get(settings.profile) or {}
    env_override = [
        name
        for name in ("MINIPIC_URL", "MINIPIC_TOKEN", "MINIPIC_PROFILE", "MINIPIC_CONFIG")
        if os.environ.get(name)
    ]
    return {
        "config_path": str(config_path()),
        "profile": settings.profile,
        "default_profile": cfg.get("default_profile"),
        "url": settings.url,
        "token": _mask(settings.token),
        "token_source": "env/flag"
        if os.environ.get("MINIPIC_TOKEN") or getattr(args, "token", None)
        else ("config" if prof.get("token") else None),
        "jwt_cached": bool(settings.jwt and settings.jwt_exp - 60 > time.time()),
        "jwt_expires_at": settings.jwt_exp or None,
        "env_overrides": env_override,
    }


def cmd_config_set(args: argparse.Namespace, ctx: Context) -> Any:
    if not args.url and not args.token:
        raise CliError("请至少提供 --url 或 --token", code="usage", exit_code=EXIT_USAGE)
    cfg = load_config()
    profile = _profile_name(args, cfg)
    profiles = cfg.setdefault("profiles", {})
    prof = dict(profiles.get(profile) or {})
    if args.url:
        prof["url"] = _normalize_url(args.url)
    if args.token:
        prof["token"] = args.token.strip()
    if not prof.get("url"):
        raise CliError("缺少服务地址，请提供 --url", code="usage", exit_code=EXIT_USAGE)
    if not prof.get("token"):
        raise CliError("缺少 API Token，请提供 --token", code="usage", exit_code=EXIT_USAGE)
    prof.pop("jwt", None)
    prof.pop("jwt_exp", None)

    verified = None
    if not args.no_verify:
        probe = Client(
            Settings(profile=profile, url=prof["url"], token=prof["token"]),
            timeout=float(getattr(args, "timeout", 30.0) or 30.0),
        )
        verified = probe.request("GET", "/openapi/minipic/me", auth="token")
        probe.ensure_jwt()  # 同时确认该 Token 能换取管理 JWT
        prof["jwt"] = probe.settings.jwt
        prof["jwt_exp"] = probe.settings.jwt_exp

    profiles[profile] = prof
    if args.use or not cfg.get("default_profile"):
        cfg["default_profile"] = profile
    save_config(cfg)
    return {
        "profile": profile,
        "url": prof["url"],
        "token": _mask(prof["token"]),
        "verified": verified is not None,
        "token_info": verified,
        "default_profile": cfg.get("default_profile"),
        "config_path": str(config_path()),
    }


def cmd_config_use(args: argparse.Namespace, ctx: Context) -> Any:
    cfg = load_config()
    if args.name not in (cfg.get("profiles") or {}):
        raise CliError(
            f"档案不存在：{args.name}",
            code="config",
            exit_code=EXIT_USAGE,
            hint="可用 `minipic-cli config show` 查看当前档案，或先执行 config set --profile <名称>",
        )
    cfg["default_profile"] = args.name
    save_config(cfg)
    return {"default_profile": args.name}


def cmd_config_unset(args: argparse.Namespace, ctx: Context) -> Any:
    cfg = load_config()
    profile = _profile_name(args, cfg)
    prof = (cfg.get("profiles") or {}).get(profile)
    if prof:
        prof.pop("token", None)
        prof.pop("jwt", None)
        prof.pop("jwt_exp", None)
        save_config(cfg)
    return {"profile": profile, "token": None, "jwt_cached": False}


def cmd_config_delete(args: argparse.Namespace, ctx: Context) -> Any:
    _confirm(ctx, f"确认删除本地配置档案 {args.name}（不影响服务器上的 Token）？")
    cfg = load_config()
    profiles = cfg.get("profiles") or {}
    if args.name in profiles:
        profiles.pop(args.name)
    if cfg.get("default_profile") == args.name:
        cfg["default_profile"] = next(iter(profiles), "default")
    save_config(cfg)
    return {"deleted": args.name, "default_profile": cfg.get("default_profile")}


def cmd_config_path(args: argparse.Namespace, ctx: Context) -> Any:
    return {"config_path": str(config_path()), "exists": config_path().is_file()}


def cmd_commands(args: argparse.Namespace, ctx: Context) -> Any:
    return CATALOG


def cmd_api(args: argparse.Namespace, ctx: Context) -> Any:
    method = args.method.upper()
    if method not in ("GET", "POST", "PUT", "PATCH", "DELETE"):
        raise CliError(
            f"不支持的 HTTP 方法：{args.method}", code="usage", exit_code=EXIT_USAGE
        )
    path = args.path if args.path.startswith("/") else "/" + args.path
    body = None
    if args.data:
        raw = args.data
        if raw.startswith("@"):
            file_path = Path(raw[1:])
            if not file_path.is_file():
                raise CliError(f"数据文件不存在：{file_path}", code="usage", exit_code=EXIT_USAGE)
            raw = file_path.read_text(encoding="utf-8")
        try:
            body = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise CliError(f"--data 不是合法 JSON：{exc}", code="usage", exit_code=EXIT_USAGE) from None
    params = _kv(args.query) if args.query else None
    return ctx.client.request(method, path, params=params, json_body=body, auth=args.auth)


# ---------------------------------------------------------------------------
# 命令处理器：用户 / 存储桶 / 文件 / 相册 / 收藏 / 短链 / S3 / Token
# ---------------------------------------------------------------------------


def cmd_users_list(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request("GET", "/api/users")


def cmd_users_create(args: argparse.Namespace, ctx: Context) -> Any:
    body = _pick(
        args,
        {
            "username": "username",
            "password": "password",
            "nickname": "nickname",
            "role": "role",
            "quota_gb": "quota_gb",
        },
    )
    return ctx.client.request("POST", "/api/users", json_body=body)


def _update_user(user_id: str, body: dict[str, Any], ctx: Context) -> Any:
    if not body:
        raise CliError("未提供要修改的字段", code="usage", exit_code=EXIT_USAGE)
    return ctx.client.request("PUT", f"/api/users/{_seg(user_id)}", json_body=body)


def cmd_users_update(args: argparse.Namespace, ctx: Context) -> Any:
    body = _pick(
        args,
        {"nickname": "nickname", "role": "role", "status": "status", "quota_gb": "quota_gb"},
    )
    return _update_user(args.user_id, body, ctx)


def cmd_users_set_status(args: argparse.Namespace, ctx: Context) -> Any:
    return _update_user(args.user_id, {"status": 1 if args.enable else 0}, ctx)


def cmd_users_reset_password(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request(
        "POST",
        f"/api/users/{_seg(args.user_id)}/reset-password",
        json_body={"new_password": args.password},
    )


def cmd_buckets_list(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request("GET", "/api/buckets")


def cmd_buckets_create(args: argparse.Namespace, ctx: Context) -> Any:
    body: dict[str, Any] = {"name": args.name}
    if args.label is not None:
        body["label"] = args.label
    if args.purpose is not None:
        body["purpose"] = args.purpose
    if args.is_default:
        body["is_default"] = True
    return ctx.client.request("POST", "/api/buckets", json_body=body)


def cmd_buckets_update(args: argparse.Namespace, ctx: Context) -> Any:
    body = _pick(
        args, {"label": "label", "purpose": "purpose", "is_default": "is_default", "enabled": "enabled"}
    )
    if not body:
        raise CliError("未提供要修改的字段", code="usage", exit_code=EXIT_USAGE)
    return ctx.client.request("PUT", f"/api/buckets/{_seg(args.name)}", json_body=body)


def cmd_buckets_delete(args: argparse.Namespace, ctx: Context) -> Any:
    _confirm(ctx, f"确认移除存储桶本地配置 {args.name}（不删除存储端桶与对象）？")
    return ctx.client.request("DELETE", f"/api/buckets/{_seg(args.name)}")


_FILE_FILTERS = {
    "page": "page",
    "page_size": "page_size",
    "keyword": "keyword",
    "ext": "ext",
    "bucket": "bucket",
    "md5": "md5",
    "min_size": "min_size",
    "max_size": "max_size",
    "start_date": "start_date",
    "end_date": "end_date",
    "tag": "tag",
    "sort_by": "sort_by",
    "order": "order",
}


def cmd_files_list(args: argparse.Namespace, ctx: Context) -> Any:
    params = _pick(args, _FILE_FILTERS)
    return ctx.client.request("GET", "/api/files", params=params)


def cmd_files_get(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request("GET", f"/api/files/{_seg(args.file_id)}")


def cmd_files_upload(args: argparse.Namespace, ctx: Context) -> Any:
    path = Path(args.file)
    if not path.is_file():
        raise CliError(f"文件不存在：{path}", code="usage", exit_code=EXIT_USAGE)
    return ctx.client.request(
        "POST",
        "/api/files/upload",
        multipart={"fields": {"bucket": args.bucket}, "files": [("file", path)]},
    )


def cmd_files_delete(args: argparse.Namespace, ctx: Context) -> Any:
    if args.purge:
        _confirm(ctx, f"确认彻底删除文件 {args.file_id}（不可恢复）？")
        return ctx.client.request("DELETE", f"/api/files/{_seg(args.file_id)}/purge")
    return ctx.client.request("DELETE", f"/api/files/{_seg(args.file_id)}")


def cmd_files_restore(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request("POST", f"/api/files/{_seg(args.file_id)}/restore")


def cmd_files_purge(args: argparse.Namespace, ctx: Context) -> Any:
    _confirm(ctx, f"确认彻底删除文件 {args.file_id}（不可恢复）？")
    return ctx.client.request("DELETE", f"/api/files/{_seg(args.file_id)}/purge")


def cmd_files_update(args: argparse.Namespace, ctx: Context) -> Any:
    body: dict[str, Any] = {}
    if args.name is not None:
        body["original_name"] = args.name
    if args.remark is not None:
        body["remark"] = args.remark
    if args.tags is not None:
        body["tags"] = _parse_list(args.tags)
    if not body:
        raise CliError("未提供要修改的字段", code="usage", exit_code=EXIT_USAGE)
    return ctx.client.request("PUT", f"/api/files/{_seg(args.file_id)}", json_body=body)


def cmd_files_download(args: argparse.Namespace, ctx: Context) -> Any:
    target = Path(args.output) if args.output else None
    if target is None:
        detail = ctx.client.request("GET", f"/api/files/{_seg(args.file_id)}")
        name = (detail or {}).get("original_name") or f"file-{args.file_id}"
        target = Path(name).name
    data = ctx.client.request(
        "GET", f"/api/files/{_seg(args.file_id)}/download", expect="bytes"
    )
    target.write_bytes(data)
    return {"saved_to": str(target.resolve()), "bytes": len(data)}


def cmd_files_impact(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request("GET", f"/api/files/{_seg(args.file_id)}/impact")


def cmd_files_variants(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request("GET", f"/api/files/{_seg(args.file_id)}/variants")


def cmd_files_regen_variants(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request("POST", f"/api/files/{_seg(args.file_id)}/variants")


def cmd_files_process_variants(args: argparse.Namespace, ctx: Context) -> Any:
    params = _pick(args, {"limit": "limit"})
    return ctx.client.request("POST", "/api/files/process-variants", params=params)


def cmd_files_stats(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request("GET", "/api/files/stats")


def cmd_files_tags(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request("GET", "/api/files/tags")


def cmd_files_buckets(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request("GET", "/api/files/buckets")


def cmd_files_trash(args: argparse.Namespace, ctx: Context) -> Any:
    params = _pick(args, {"page": "page", "page_size": "page_size"})
    return ctx.client.request("GET", "/api/files/trash", params=params)


def cmd_files_empty_trash(args: argparse.Namespace, ctx: Context) -> Any:
    _confirm(ctx, "确认清空回收站（彻底删除，不可恢复）？")
    return ctx.client.request("POST", "/api/files/trash/empty")


def cmd_files_batch_delete(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request("POST", "/api/files/batch-delete", json_body={"ids": args.file_ids})


def cmd_files_sync(args: argparse.Namespace, ctx: Context) -> Any:
    body = _pick(
        args,
        {"bucket": "bucket", "prefix": "prefix", "force": "force", "fill_image_size": "fill_image_size"},
    )
    return ctx.client.request("POST", "/api/files/sync-from-rustfs", json_body=body)


def cmd_files_diff(args: argparse.Namespace, ctx: Context) -> Any:
    params = _pick(args, {"bucket": "bucket", "prefix": "prefix"})
    return ctx.client.request("GET", "/api/files/diff", params=params)


def cmd_files_repair(args: argparse.Namespace, ctx: Context) -> Any:
    _confirm(ctx, "确认一键修复差异（导入新增对象、更新不一致、标记缺失、清理派生）？")
    params = _pick(args, {"bucket": "bucket", "prefix": "prefix"})
    return ctx.client.request("POST", "/api/files/diff/repair", params=params)


def cmd_files_check(args: argparse.Namespace, ctx: Context) -> Any:
    body = _pick(args, {"md5": "md5", "bucket": "bucket"})
    return ctx.client.request("POST", "/api/files/check", json_body=body)


def cmd_albums_list(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request("GET", "/api/albums")


def cmd_albums_get(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request("GET", f"/api/albums/{_seg(args.album_id)}")


def cmd_albums_create(args: argparse.Namespace, ctx: Context) -> Any:
    body = _pick(args, {"name": "name", "description": "description"})
    return ctx.client.request("POST", "/api/albums", json_body=body)


def cmd_albums_update(args: argparse.Namespace, ctx: Context) -> Any:
    body = _pick(
        args,
        {
            "name": "name",
            "description": "description",
            "cover_file_id": "cover_file_id",
            "clear_cover": "clear_cover",
        },
    )
    if not body:
        raise CliError("未提供要修改的字段", code="usage", exit_code=EXIT_USAGE)
    return ctx.client.request("PUT", f"/api/albums/{_seg(args.album_id)}", json_body=body)


def cmd_albums_delete(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request("DELETE", f"/api/albums/{_seg(args.album_id)}")


def cmd_albums_add_items(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request(
        "POST", f"/api/albums/{_seg(args.album_id)}/items", json_body={"file_ids": args.file_ids}
    )


def cmd_albums_remove_item(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request(
        "DELETE", f"/api/albums/{_seg(args.album_id)}/items/{_seg(args.file_id)}"
    )


def cmd_favorites_list(args: argparse.Namespace, ctx: Context) -> Any:
    params = _pick(args, {"page": "page", "page_size": "page_size"})
    return ctx.client.request("GET", "/api/favorites", params=params)


def cmd_favorites_ids(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request("GET", "/api/favorites/ids")


def cmd_favorites_add(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request("POST", "/api/favorites", json_body={"file_id": args.file_id})


def cmd_favorites_remove(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request("DELETE", f"/api/favorites/{_seg(args.file_id)}")


def cmd_shortlinks_list(args: argparse.Namespace, ctx: Context) -> Any:
    params = _pick(args, {"file_id": "file_id"})
    return ctx.client.request("GET", "/api/short-links", params=params)


def cmd_shortlinks_create(args: argparse.Namespace, ctx: Context) -> Any:
    body = _pick(
        args,
        {
            "file_id": "file_id",
            "token": "token",
            "expires_in_days": "expires_in_days",
            "password": "password",
        },
    )
    if args.renew:
        body["renew"] = True
    return ctx.client.request("POST", "/api/short-links", json_body=body)


def cmd_shortlinks_update(args: argparse.Namespace, ctx: Context) -> Any:
    body = _pick(
        args,
        {
            "expires_in_days": "expires_in_days",
            "clear_expiry": "clear_expiry",
            "password": "password",
            "clear_password": "clear_password",
        },
    )
    if not body:
        raise CliError("未提供要修改的字段", code="usage", exit_code=EXIT_USAGE)
    return ctx.client.request("PUT", f"/api/short-links/{_seg(args.link_id)}", json_body=body)


def cmd_shortlinks_delete(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request("DELETE", f"/api/short-links/{_seg(args.link_id)}")


def cmd_s3_config(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request("GET", "/api/s3/config")


def cmd_s3_keys(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request("GET", "/api/s3/keys")


def cmd_s3_key_create(args: argparse.Namespace, ctx: Context) -> Any:
    body = _pick(args, {"name": "name"})
    return ctx.client.request("POST", "/api/s3/keys", json_body=body)


def cmd_s3_key_rotate(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request("POST", f"/api/s3/keys/{_seg(args.key_id)}/rotate")


def cmd_s3_key_delete(args: argparse.Namespace, ctx: Context) -> Any:
    _confirm(ctx, f"确认删除 S3 网关密钥 {args.key_id}（旧密钥立即失效）？")
    return ctx.client.request("DELETE", f"/api/s3/keys/{_seg(args.key_id)}")


def cmd_s3_rotate_legacy(args: argparse.Namespace, ctx: Context) -> Any:
    _confirm(ctx, "确认轮换当前用户最早的一对 S3 网关密钥（旧密钥立即失效）？")
    return ctx.client.request("POST", "/api/s3/credentials/rotate")


def cmd_tokens_list(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request("GET", "/api/tokens")


def cmd_tokens_create(args: argparse.Namespace, ctx: Context) -> Any:
    body = _pick(
        args,
        {"name": "name", "expires_in_days": "expires_in_days"},
    )
    scopes = _parse_list(args.scopes)
    if scopes is not None:
        body["scopes"] = scopes
    return ctx.client.request("POST", "/api/tokens", json_body=body)


def cmd_tokens_update(args: argparse.Namespace, ctx: Context) -> Any:
    body = _pick(
        args,
        {
            "name": "name",
            "expires_in_days": "expires_in_days",
            "clear_expires": "clear_expires",
        },
    )
    scopes = _parse_list(args.scopes)
    if scopes is not None:
        body["scopes"] = scopes
    if not body:
        raise CliError("未提供要修改的字段", code="usage", exit_code=EXIT_USAGE)
    return ctx.client.request("PUT", f"/api/tokens/{_seg(args.token_id)}", json_body=body)


def cmd_tokens_revoke(args: argparse.Namespace, ctx: Context) -> Any:
    _confirm(ctx, f"确认吊销 Token {args.token_id}？")
    return ctx.client.request("POST", f"/api/tokens/{_seg(args.token_id)}/revoke")


def cmd_tokens_delete(args: argparse.Namespace, ctx: Context) -> Any:
    _confirm(ctx, f"确认删除 Token 记录 {args.token_id}？")
    return ctx.client.request("DELETE", f"/api/tokens/{_seg(args.token_id)}")


# ---------------------------------------------------------------------------
# 命令处理器：审计 / 同步 / 工作台 / 设置 / 图片工坊 / 开放 API
# ---------------------------------------------------------------------------


def cmd_audit_list(args: argparse.Namespace, ctx: Context) -> Any:
    params = _pick(
        args,
        {
            "page": "page",
            "page_size": "page_size",
            "action": "action",
            "username": "username",
            "keyword": "keyword",
            "status": "status",
        },
    )
    return ctx.client.request("GET", "/api/audit-logs", params=params)


def cmd_audit_actions(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request("GET", "/api/audit-logs/actions")


def cmd_sync_stats(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request("GET", "/api/sync/stats")


def cmd_sync_logs(args: argparse.Namespace, ctx: Context) -> Any:
    params = _pick(args, {"page": "page", "page_size": "page_size", "status": "status"})
    return ctx.client.request("GET", "/api/sync/logs", params=params)


def cmd_sync_tasks(args: argparse.Namespace, ctx: Context) -> Any:
    params = _pick(
        args, {"page": "page", "page_size": "page_size", "enabled": "enabled", "keyword": "keyword"}
    )
    return ctx.client.request("GET", "/api/sync/tasks", params=params)


def cmd_sync_tasks_stats(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request("GET", "/api/sync/tasks/stats")


def cmd_sync_task_get(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request("GET", f"/api/sync/tasks/{_seg(args.task_id)}")


def cmd_sync_task_create(args: argparse.Namespace, ctx: Context) -> Any:
    body = _pick(
        args,
        {
            "name": "name",
            "bucket": "bucket",
            "prefix": "prefix",
            "force": "force",
            "cron_expr": "cron_expr",
            "enabled": "enabled",
        },
    )
    return ctx.client.request("POST", "/api/sync/tasks", json_body=body)


def cmd_sync_task_update(args: argparse.Namespace, ctx: Context) -> Any:
    body = _pick(
        args,
        {
            "name": "name",
            "bucket": "bucket",
            "prefix": "prefix",
            "force": "force",
            "cron_expr": "cron_expr",
            "enabled": "enabled",
        },
    )
    if not body:
        raise CliError("未提供要修改的字段", code="usage", exit_code=EXIT_USAGE)
    return ctx.client.request("PUT", f"/api/sync/tasks/{_seg(args.task_id)}", json_body=body)


def cmd_sync_task_delete(args: argparse.Namespace, ctx: Context) -> Any:
    _confirm(ctx, f"确认删除定时同步任务 {args.task_id}？")
    return ctx.client.request("DELETE", f"/api/sync/tasks/{_seg(args.task_id)}")


def cmd_sync_task_run(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request("POST", f"/api/sync/tasks/{_seg(args.task_id)}/run")


def cmd_sync_task_reschedule(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request("POST", f"/api/sync/tasks/{_seg(args.task_id)}/reschedule")


def cmd_dashboard_overview(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request("GET", "/api/dashboard/overview")


def cmd_dashboard_insights(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request("GET", "/api/dashboard/insights")


_ALLOWED_SITE_FIELDS = (
    "register_enabled",
    "hotlink_enabled",
    "hotlink_allow_empty",
    "hotlink_whitelist",
    "image_process_enabled",
    "thumb_max_width",
    "medium_max_width",
    "compress_enabled",
    "compress_max_width",
    "compress_quality",
    "proxy_enabled",
    "proxy_engine",
    "proxy_preset",
    "proxy_format",
    "proxy_quality",
    "proxy_max_width",
    "proxy_upscale",
    "proxy_cache_max_age",
    "proxy_public_base_url",
    "proxy_sign_key",
    "proxy_sign_salt",
    "proxy_imgproxy_url",
    "proxy_imgproxy_key",
    "proxy_imgproxy_salt",
    "site_name",
    "site_subtitle",
    "site_subtitle_align",
    "site_logo",
    "site_footer_enabled",
    "site_footer",
    "smtp_enabled",
    "smtp_host",
    "smtp_port",
    "smtp_username",
    "smtp_password",
    "smtp_encryption",
    "smtp_from_email",
    "smtp_from_name",
    "alert_enabled",
    "alert_webhook_url",
    "alert_email",
    "alert_quota_percent",
    "alert_sync_fail_enabled",
    "alert_min_interval_minutes",
)


def cmd_settings_site_get(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request("GET", "/api/settings/site")


def cmd_settings_site_set(args: argparse.Namespace, ctx: Context) -> Any:
    updates = _parse_kv(args.pairs)
    if not updates:
        raise CliError("请提供要修改的配置项，如 site_name=MyPic", code="usage", exit_code=EXIT_USAGE)
    unknown = [key for key in updates if key not in _ALLOWED_SITE_FIELDS]
    if unknown:
        raise CliError(
            "未知配置项：" + ", ".join(unknown),
            code="usage",
            exit_code=EXIT_USAGE,
            hint="可用配置项：" + ", ".join(_ALLOWED_SITE_FIELDS),
        )
    current = ctx.client.request("GET", "/api/settings/site")
    body = {key: current.get(key) for key in _ALLOWED_SITE_FIELDS if key in current}
    body.update(updates)
    return ctx.client.request("PUT", "/api/settings/site", json_body=body)


_STORAGE_KEYS = (
    "protocol",
    "endpoint_url",
    "access_key_id",
    "secret_access_key",
    "region_name",
    "acl",
    "addressing_style",
    "output_url_pattern",
    "upload_path_pattern",
    "quota_gb",
    "max_upload_size_mb",
)


def cmd_settings_storage_get(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request("GET", "/api/settings/storage")


def cmd_settings_storage_set(args: argparse.Namespace, ctx: Context) -> Any:
    updates = _parse_kv(args.pairs)
    if not updates:
        raise CliError("请提供要修改的配置项，如 quota_gb=200", code="usage", exit_code=EXIT_USAGE)
    unknown = [key for key in updates if key not in _STORAGE_KEYS]
    if unknown:
        raise CliError(
            "未知配置项：" + ", ".join(unknown),
            code="usage",
            exit_code=EXIT_USAGE,
            hint="可用配置项：" + ", ".join(_STORAGE_KEYS),
        )
    current = ctx.client.request("GET", "/api/settings/storage")
    body = {key: current.get(key) for key in _STORAGE_KEYS if key in current}
    body.update(updates)
    return ctx.client.request("PUT", "/api/settings/storage", json_body=body)


def cmd_settings_storage_test(args: argparse.Namespace, ctx: Context) -> Any:
    body = _parse_kv(args.pairs)
    unknown = [key for key in body if key not in _STORAGE_KEYS]
    if unknown:
        raise CliError(
            "未知配置项：" + ", ".join(unknown), code="usage", exit_code=EXIT_USAGE
        )
    return ctx.client.request("POST", "/api/settings/storage/test", json_body=body)


def cmd_settings_email_test(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request("POST", "/api/settings/email/test", json_body={"to_email": args.to})


def cmd_tools_image_info(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request("GET", "/api/tools/image/info")


def cmd_tools_image_process(args: argparse.Namespace, ctx: Context) -> Any:
    path = Path(args.file)
    if not path.is_file():
        raise CliError(f"文件不存在：{path}", code="usage", exit_code=EXIT_USAGE)
    fields = _pick(
        args,
        {
            "fmt": "fmt",
            "quality": "quality",
            "max_width": "max_width",
            "max_height": "max_height",
            "resize": "resize",
            "target_kb": "target_kb",
            "gravity": "gravity",
        },
    )
    if args.allow_upscale is not None:
        fields["allow_upscale"] = args.allow_upscale
    data = ctx.client.request(
        "POST",
        "/api/tools/image/process",
        multipart={"fields": fields, "files": [("file", path)]},
        expect="bytes",
    )
    out = Path(args.output)
    out.write_bytes(data)
    return {"saved_to": str(out.resolve()), "bytes": len(data)}


def cmd_openapi_me(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request("GET", "/openapi/minipic/me", auth="token")


def cmd_openapi_files(args: argparse.Namespace, ctx: Context) -> Any:
    params = _pick(
        args, {"page": "page", "page_size": "page_size", "bucket": "bucket", "keyword": "keyword"}
    )
    return ctx.client.request("GET", "/openapi/minipic/files", params=params, auth="token")


def cmd_openapi_upload(args: argparse.Namespace, ctx: Context) -> Any:
    path = Path(args.file)
    if not path.is_file():
        raise CliError(f"文件不存在：{path}", code="usage", exit_code=EXIT_USAGE)
    return ctx.client.request(
        "POST",
        "/openapi/minipic/upload",
        multipart={"fields": {"bucket": args.bucket}, "files": [("file", path)]},
        auth="token",
    )


def cmd_openapi_delete(args: argparse.Namespace, ctx: Context) -> Any:
    return ctx.client.request("DELETE", f"/openapi/minipic/files/{_seg(args.file_id)}", auth="token")


# ---------------------------------------------------------------------------
# 参数解析与命令注册
# ---------------------------------------------------------------------------

CATALOG: list[dict[str, str]] = []


def _global_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument("--url", help="MiniPic 服务地址（覆盖配置与环境变量）")
    p.add_argument("--token", help="API Token（mtr_...，覆盖配置与环境变量）")
    p.add_argument("--profile", help="配置档案名（默认 default，也可用 MINIPIC_PROFILE）")
    p.add_argument("--json", dest="json_mode", action="store_true", help="以 JSON 输出，便于程序与 AI Agent 解析")
    p.add_argument("--yes", "-y", action="store_true", help="跳过危险操作确认")
    p.add_argument("--dry-run", dest="dry_run", action="store_true", help="只展示将要发送的请求，不实际执行")
    p.add_argument("--timeout", type=float, default=30.0, help="请求超时秒数（默认 30）")
    return p


def _leaf_globals(exclude: tuple[str, ...] = ()) -> argparse.ArgumentParser:
    """子命令上的全局参数副本：未显式传入时不覆盖根命令解析结果。

    exclude 用于命令自身定义了同名参数（如 config set --url、shortlinks create --token）
    时避免 argparse 冲突。
    """
    p = argparse.ArgumentParser(add_help=False)
    if "--url" not in exclude:
        p.add_argument("--url", default=argparse.SUPPRESS)
    if "--token" not in exclude:
        p.add_argument("--token", default=argparse.SUPPRESS)
    if "--profile" not in exclude:
        p.add_argument("--profile", default=argparse.SUPPRESS)
    p.add_argument("--json", dest="json_mode", action="store_true", default=argparse.SUPPRESS)
    p.add_argument("--yes", "-y", action="store_true", default=argparse.SUPPRESS)
    p.add_argument("--dry-run", dest="dry_run", action="store_true", default=argparse.SUPPRESS)
    p.add_argument("--timeout", type=float, default=argparse.SUPPRESS)
    return p


class _Parser(argparse.ArgumentParser):
    pass


def _leaf(
    parent: argparse._SubParsersAction,
    name: str,
    summary: str,
    handler: Any,
    path: str,
    *,
    exclude_globals: tuple[str, ...] = (),
    **kwargs: Any,
) -> argparse.ArgumentParser:
    p = parent.add_parser(
        name, help=summary, description=summary, parents=[_leaf_globals(exclude_globals)], **kwargs
    )
    p.set_defaults(_handler=handler, _command=path)
    CATALOG.append({"command": path, "summary": summary})
    return p


def _group(parent: argparse._SubParsersAction, name: str, summary: str) -> argparse._SubParsersAction:
    g = parent.add_parser(name, help=summary, description=summary)
    g.set_defaults(_group_help=g)
    return g.add_subparsers(dest=f"{name}_action", metavar="<动作>")


def _add_page_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--page", type=int, help="页码（从 1 开始）")
    p.add_argument("--page-size", dest="page_size", type=int, help="每页条数")


def build_parser() -> argparse.ArgumentParser:
    CATALOG.clear()
    parser = _Parser(
        prog="minipic-cli",
        description="MiniPic 图床平台命令行控制工具：AI Agent 通过 API Token 授权后管理平台。",
        epilog=(
            "示例：\n"
            "  minipic-cli config set --url https://pic.minims.cn --token mtr_xxx\n"
            "  minipic-cli status --json\n"
            "  minipic-cli files list --page-size 10 --json\n"
            "  minipic-cli files upload ./a.png --bucket img\n"
            "环境变量：MINIPIC_URL / MINIPIC_TOKEN / MINIPIC_PROFILE / MINIPIC_CONFIG"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        parents=[_global_parser()],
    )
    parser.add_argument("--version", action="version", version=f"minipic-cli {VERSION}")
    sub = parser.add_subparsers(dest="group", metavar="<命令组>")

    # ---- 根级命令 ----
    p = _leaf(sub, "status", "查看服务连通性、当前用户与 Token 概览", cmd_status, "status")
    p = _leaf(sub, "commands", "列出全部命令与说明（含 JSON 目录）", cmd_commands, "commands")
    p = _leaf(sub, "api", "直接调用任意 HTTP 接口（原始请求）", cmd_api, "api")
    p.add_argument("method", help="HTTP 方法：GET/POST/PUT/PATCH/DELETE")
    p.add_argument("path", help="接口路径，如 /api/files")
    p.add_argument("--data", help="JSON 请求体，或 @文件路径")
    p.add_argument("--query", action="append", metavar="KEY=VALUE", help="查询参数，可重复")
    p.add_argument("--auth", choices=["jwt", "token", "none"], default="jwt", help="鉴权方式（默认 jwt）")

    # config
    g = _group(sub, "config", "本地配置与服务档案管理")
    _leaf(g, "show", "查看当前配置、Token 掩码与登录态", cmd_config_show, "config show")
    p = _leaf(
        g,
        "set",
        "保存服务地址与 API Token（会先尝试验证）",
        cmd_config_set,
        "config set",
        exclude_globals=("--url", "--token"),
    )
    p.add_argument("--url", help="MiniPic 服务地址，如 https://pic.minims.cn")
    p.add_argument("--token", help="API Token（mtr_...）")
    p.add_argument("--use", action="store_true", help="设为默认档案")
    p.add_argument("--no-verify", dest="no_verify", action="store_true", help="跳过连通性与 Token 验证")
    p = _leaf(g, "use", "切换默认档案", cmd_config_use, "config use")
    p.add_argument("name", help="档案名")
    _leaf(g, "unset", "清除当前档案的 Token 与 JWT 缓存", cmd_config_unset, "config unset")
    p = _leaf(g, "delete", "删除本地档案（不影响服务端 Token）", cmd_config_delete, "config delete")
    p.add_argument("name", help="档案名")
    _leaf(g, "path", "打印配置文件路径", cmd_config_path, "config path")

    # auth
    g = _group(sub, "auth", "鉴权与身份查询")
    _leaf(g, "whoami", "查看当前 Token 对应账号（JWT 登录态）", cmd_auth_whoami, "auth whoami")
    _leaf(g, "token-info", "查看 Token 自身权限与有效期（开放 API）", cmd_auth_token_info, "auth token-info")

    # users
    g = _group(sub, "users", "用户管理（管理员）")
    _leaf(g, "list", "用户列表（含文件数与占用）", cmd_users_list, "users list")
    p = _leaf(g, "create", "新建用户", cmd_users_create, "users create")
    p.add_argument("--username", required=True)
    p.add_argument("--password", required=True)
    p.add_argument("--nickname")
    p.add_argument("--role", choices=["user", "admin"])
    p.add_argument("--quota-gb", dest="quota_gb", type=int)
    p = _leaf(g, "update", "修改用户角色、状态、昵称或个人配额", cmd_users_update, "users update")
    p.add_argument("user_id")
    p.add_argument("--nickname")
    p.add_argument("--role", choices=["user", "admin"])
    p.add_argument("--status", type=int, choices=[0, 1], help="1 启用 / 0 禁用")
    p.add_argument("--quota-gb", dest="quota_gb", type=int)
    p = _leaf(g, "enable", "启用用户", lambda a, c: _users_toggle(a, c, True), "users enable")
    p.add_argument("user_id")
    p = _leaf(g, "disable", "禁用用户", lambda a, c: _users_toggle(a, c, False), "users disable")
    p.add_argument("user_id")
    p = _leaf(g, "reset-password", "管理员重置用户密码", cmd_users_reset_password, "users reset-password")
    p.add_argument("user_id")
    p.add_argument("--password", required=True, help="新密码")

    # buckets
    g = _group(sub, "buckets", "存储桶配置管理")
    _leaf(g, "list", "列出当前用户的存储桶", cmd_buckets_list, "buckets list")
    p = _leaf(g, "create", "创建存储桶并登记本地配置", cmd_buckets_create, "buckets create")
    p.add_argument("name")
    p.add_argument("--label")
    p.add_argument("--purpose")
    p.add_argument("--default", dest="is_default", action="store_true", help="设为默认桶")
    p = _leaf(g, "update", "修改存储桶本地配置", cmd_buckets_update, "buckets update")
    p.add_argument("name")
    p.add_argument("--label")
    p.add_argument("--purpose")
    p.add_argument("--default", dest="is_default", action=argparse.BooleanOptionalAction)
    p.add_argument("--enabled", dest="enabled", action=argparse.BooleanOptionalAction)
    p = _leaf(g, "delete", "移除存储桶本地配置（不删除对象）", cmd_buckets_delete, "buckets delete")
    p.add_argument("name")

    # files
    g = _group(sub, "files", "文件管理：查询、上传、回收站、同步与修复")
    p = _leaf(g, "list", "多条件分页查询文件", cmd_files_list, "files list")
    _add_page_args(p)
    p.add_argument("--keyword")
    p.add_argument("--ext")
    p.add_argument("--bucket")
    p.add_argument("--md5")
    p.add_argument("--min-size", dest="min_size", type=int)
    p.add_argument("--max-size", dest="max_size", type=int)
    p.add_argument("--start-date", dest="start_date")
    p.add_argument("--end-date", dest="end_date")
    p.add_argument("--tag")
    p.add_argument("--sort-by", dest="sort_by")
    p.add_argument("--order", choices=["asc", "desc"])
    p = _leaf(g, "get", "获取单条文件详情", cmd_files_get, "files get")
    p.add_argument("file_id")
    p = _leaf(g, "upload", "上传文件到图库", cmd_files_upload, "files upload")
    p.add_argument("file", help="本地文件路径")
    p.add_argument("--bucket", help="目标桶（默认自动选择）")
    p = _leaf(g, "delete", "移入回收站（--purge 彻底删除）", cmd_files_delete, "files delete")
    p.add_argument("file_id")
    p.add_argument("--purge", action="store_true", help="彻底删除，不可恢复（需 --yes）")
    p = _leaf(g, "restore", "从回收站恢复文件", cmd_files_restore, "files restore")
    p.add_argument("file_id")
    p = _leaf(g, "purge", "彻底删除文件（不可恢复，需 --yes）", cmd_files_purge, "files purge")
    p.add_argument("file_id")
    p = _leaf(g, "update", "修改文件元数据（文件名/备注/标签）", cmd_files_update, "files update")
    p.add_argument("file_id")
    p.add_argument("--name", help="新的原始文件名")
    p.add_argument("--remark")
    p.add_argument("--tags", help="标签，逗号分隔或 JSON 数组；传空字符串清空")
    p = _leaf(g, "download", "下载原始文件", cmd_files_download, "files download")
    p.add_argument("file_id")
    p.add_argument("-o", "--output", help="保存路径（默认保存到当前目录并使用原文件名）")
    p = _leaf(g, "impact", "查看删除前引用影响", cmd_files_impact, "files impact")
    p.add_argument("file_id")
    p = _leaf(g, "variants", "查看已生成的派生版本", cmd_files_variants, "files variants")
    p.add_argument("file_id")
    p = _leaf(g, "regen-variants", "重新生成派生版本", cmd_files_regen_variants, "files regen-variants")
    p.add_argument("file_id")
    p = _leaf(g, "process-variants", "批量为缺少缩略图的文件补生成派生", cmd_files_process_variants, "files process-variants")
    p.add_argument("--limit", type=int)
    _leaf(g, "stats", "文件总体统计", cmd_files_stats, "files stats")
    _leaf(g, "tags", "列出已使用标签及数量", cmd_files_tags, "files tags")
    _leaf(g, "buckets", "列出所有桶及文件数量", cmd_files_buckets, "files buckets")
    p = _leaf(g, "trash", "回收站列表", cmd_files_trash, "files trash")
    _add_page_args(p)
    _leaf(g, "empty-trash", "清空回收站（不可恢复，需 --yes）", cmd_files_empty_trash, "files empty-trash")
    p = _leaf(g, "batch-delete", "批量移入回收站（可恢复）", cmd_files_batch_delete, "files batch-delete")
    p.add_argument("file_ids", nargs="+", metavar="FILE_ID")
    p = _leaf(g, "sync", "从对象存储全量同步元数据到数据库", cmd_files_sync, "files sync")
    p.add_argument("--bucket")
    p.add_argument("--prefix")
    p.add_argument("--force", action="store_true", help="强制覆盖")
    p.add_argument("--fill-size", dest="fill_image_size", action="store_true", help="回填图片尺寸")
    p = _leaf(g, "diff", "差异分析（仅管理员）", cmd_files_diff, "files diff")
    p.add_argument("--bucket")
    p.add_argument("--prefix")
    p = _leaf(g, "repair", "一键修复差异（仅管理员，需 --yes）", cmd_files_repair, "files repair")
    p.add_argument("--bucket")
    p.add_argument("--prefix")
    p = _leaf(g, "check", "秒传预检：按 md5+bucket 查重", cmd_files_check, "files check")
    p.add_argument("--md5", required=True)
    p.add_argument("--bucket")

    # albums
    g = _group(sub, "albums", "相册管理")
    _leaf(g, "list", "列出可见相册", cmd_albums_list, "albums list")
    p = _leaf(g, "get", "相册详情与图片列表", cmd_albums_get, "albums get")
    p.add_argument("album_id")
    p = _leaf(g, "create", "创建相册", cmd_albums_create, "albums create")
    p.add_argument("--name", required=True)
    p.add_argument("--description")
    p = _leaf(g, "update", "修改相册名称/描述/封面", cmd_albums_update, "albums update")
    p.add_argument("album_id")
    p.add_argument("--name")
    p.add_argument("--description")
    p.add_argument("--cover-file-id", dest="cover_file_id")
    p.add_argument("--clear-cover", dest="clear_cover", action="store_true")
    p = _leaf(g, "delete", "删除相册（不删除图片）", cmd_albums_delete, "albums delete")
    p.add_argument("album_id")
    p = _leaf(g, "add-items", "添加图片到相册", cmd_albums_add_items, "albums add-items")
    p.add_argument("album_id")
    p.add_argument("file_ids", nargs="+", metavar="FILE_ID")
    p = _leaf(g, "remove-item", "从相册移除图片", cmd_albums_remove_item, "albums remove-item")
    p.add_argument("album_id")
    p.add_argument("file_id")

    # favorites
    g = _group(sub, "favorites", "收藏夹")
    p = _leaf(g, "list", "分页列出收藏图片", cmd_favorites_list, "favorites list")
    _add_page_args(p)
    _leaf(g, "ids", "列出全部收藏图片 ID", cmd_favorites_ids, "favorites ids")
    p = _leaf(g, "add", "收藏图片", cmd_favorites_add, "favorites add")
    p.add_argument("file_id")
    p = _leaf(g, "remove", "取消收藏", cmd_favorites_remove, "favorites remove")
    p.add_argument("file_id")

    # short-links
    g = _group(sub, "shortlinks", "图片短链管理")
    p = _leaf(g, "list", "列出短链", cmd_shortlinks_list, "shortlinks list")
    p.add_argument("--file-id", dest="file_id")
    p = _leaf(
        g,
        "create",
        "为文件生成短链",
        cmd_shortlinks_create,
        "shortlinks create",
        exclude_globals=("--token",),
    )
    p.add_argument("file_id")
    p.add_argument("--token", help="自定义短链 token")
    p.add_argument("--renew", action="store_true", help="已有短链时重新生成")
    p.add_argument("--expires-days", dest="expires_in_days", type=int)
    p.add_argument("--password", help="访问密码")
    p = _leaf(g, "update", "修改短链有效期/访问密码", cmd_shortlinks_update, "shortlinks update")
    p.add_argument("link_id")
    p.add_argument("--expires-days", dest="expires_in_days", type=int)
    p.add_argument("--clear-expiry", dest="clear_expiry", action="store_true")
    p.add_argument("--password")
    p.add_argument("--clear-password", dest="clear_password", action="store_true")
    p = _leaf(g, "delete", "删除短链", cmd_shortlinks_delete, "shortlinks delete")
    p.add_argument("link_id")

    # s3
    g = _group(sub, "s3", "S3 兼容网关密钥管理")
    _leaf(g, "config", "获取 S3 网关接入信息与当前用户密钥", cmd_s3_config, "s3 config")
    _leaf(g, "keys", "列出当前用户 S3 密钥", cmd_s3_keys, "s3 keys")
    p = _leaf(g, "key-create", "新建一对 S3 密钥", cmd_s3_key_create, "s3 key-create")
    p.add_argument("--name")
    p = _leaf(g, "key-rotate", "轮换指定 S3 密钥", cmd_s3_key_rotate, "s3 key-rotate")
    p.add_argument("key_id")
    p = _leaf(g, "key-delete", "删除 S3 密钥（需 --yes）", cmd_s3_key_delete, "s3 key-delete")
    p.add_argument("key_id")
    _leaf(g, "rotate", "轮换当前用户最早的一对密钥（需 --yes）", cmd_s3_rotate_legacy, "s3 rotate")

    # tokens
    g = _group(sub, "tokens", "个人 API Token 管理")
    _leaf(g, "list", "列出当前用户的 API Token", cmd_tokens_list, "tokens list")
    p = _leaf(g, "create", "创建 API Token（明文仅返回一次）", cmd_tokens_create, "tokens create")
    p.add_argument("--name", required=True)
    p.add_argument("--scopes", help="权限，逗号分隔：upload,read,delete（默认 upload）")
    p.add_argument("--expires-days", dest="expires_in_days", type=int)
    p = _leaf(g, "update", "修改 Token 名称、权限或有效期", cmd_tokens_update, "tokens update")
    p.add_argument("token_id")
    p.add_argument("--name")
    p.add_argument("--scopes", help="权限，逗号分隔：upload,read,delete")
    p.add_argument("--expires-days", dest="expires_in_days", type=int)
    p.add_argument("--clear-expires", dest="clear_expires", action="store_true")
    p = _leaf(g, "revoke", "吊销 Token（需 --yes）", cmd_tokens_revoke, "tokens revoke")
    p.add_argument("token_id")
    p = _leaf(g, "delete", "删除 Token 记录（需 --yes）", cmd_tokens_delete, "tokens delete")
    p.add_argument("token_id")

    # audit
    g = _group(sub, "audit", "操作审计日志（管理员）")
    p = _leaf(g, "list", "查询审计日志", cmd_audit_list, "audit list")
    _add_page_args(p)
    p.add_argument("--action")
    p.add_argument("--username")
    p.add_argument("--keyword")
    p.add_argument("--status", choices=["success", "failure"])
    _leaf(g, "actions", "列出审计动作类型", cmd_audit_actions, "audit actions")

    # sync
    g = _group(sub, "sync", "同步与定时任务")
    _leaf(g, "stats", "同步统计概览", cmd_sync_stats, "sync stats")
    p = _leaf(g, "logs", "同步日志列表", cmd_sync_logs, "sync logs")
    _add_page_args(p)
    p.add_argument("--status")
    p = _leaf(g, "tasks", "定时任务列表", cmd_sync_tasks, "sync tasks")
    _add_page_args(p)
    p.add_argument("--enabled", type=int, choices=[0, 1])
    p.add_argument("--keyword")
    _leaf(g, "tasks-stats", "定时任务概览", cmd_sync_tasks_stats, "sync tasks-stats")
    p = _leaf(g, "task", "获取单个定时任务详情", cmd_sync_task_get, "sync task")
    p.add_argument("task_id")
    p = _leaf(g, "task-create", "新建定时同步任务", cmd_sync_task_create, "sync task-create")
    p.add_argument("--name", required=True)
    p.add_argument("--bucket", required=True)
    p.add_argument("--cron", dest="cron_expr", required=True, help="cron 表达式")
    p.add_argument("--prefix")
    p.add_argument("--force", action="store_true")
    p.add_argument("--enabled", action=argparse.BooleanOptionalAction, default=None)
    p = _leaf(g, "task-update", "修改定时任务配置", cmd_sync_task_update, "sync task-update")
    p.add_argument("task_id")
    p.add_argument("--name")
    p.add_argument("--bucket")
    p.add_argument("--cron", dest="cron_expr")
    p.add_argument("--prefix")
    p.add_argument("--force", action=argparse.BooleanOptionalAction, default=None)
    p.add_argument("--enabled", action=argparse.BooleanOptionalAction, default=None)
    p = _leaf(g, "task-delete", "删除定时任务（需 --yes）", cmd_sync_task_delete, "sync task-delete")
    p.add_argument("task_id")
    p = _leaf(g, "task-run", "立即执行一次定时任务", cmd_sync_task_run, "sync task-run")
    p.add_argument("task_id")
    p = _leaf(g, "task-reschedule", "重算任务的下次执行时间", cmd_sync_task_reschedule, "sync task-reschedule")
    p.add_argument("task_id")

    # dashboard
    g = _group(sub, "dashboard", "工作台数据")
    _leaf(g, "overview", "工作台概览数据", cmd_dashboard_overview, "dashboard overview")
    _leaf(g, "insights", "增强统计：格式分布、热点图片、存储排行等", cmd_dashboard_insights, "dashboard insights")

    # settings
    g = _group(sub, "settings", "站点、存储与邮件设置（管理员）")
    _leaf(g, "site-get", "获取站点图床策略", cmd_settings_site_get, "settings site-get")
    p = _leaf(g, "site-set", "修改站点配置项（key=value，可多个）", cmd_settings_site_set, "settings site-set")
    p.add_argument("pairs", nargs="+", metavar="KEY=VALUE")
    _leaf(g, "storage-get", "获取平台对象存储配置（Secret 不回传）", cmd_settings_storage_get, "settings storage-get")
    p = _leaf(g, "storage-set", "修改存储配置项（key=value，可多个）", cmd_settings_storage_set, "settings storage-set")
    p.add_argument("pairs", nargs="+", metavar="KEY=VALUE")
    p = _leaf(g, "storage-test", "测试平台存储连接（可附带未保存配置）", cmd_settings_storage_test, "settings storage-test")
    p.add_argument("pairs", nargs="*", metavar="KEY=VALUE")
    p = _leaf(g, "email-test", "发送测试邮件", cmd_settings_email_test, "settings email-test")
    p.add_argument("--to", required=True, help="收件邮箱")

    # tools
    g = _group(sub, "tools", "图片工坊")
    _leaf(g, "image-info", "图片处理能力信息", cmd_tools_image_info, "tools image-info")
    p = _leaf(g, "image-process", "压缩 / 转格式 / 缩放单张图片", cmd_tools_image_process, "tools image-process")
    p.add_argument("file", help="本地图片路径")
    p.add_argument("-o", "--output", required=True, help="输出文件路径")
    p.add_argument("--fmt", default=None, help="目标格式，如 webp/jpeg/png/auto")
    p.add_argument("--quality", type=int)
    p.add_argument("--max-width", dest="max_width", type=int)
    p.add_argument("--max-height", dest="max_height", type=int)
    p.add_argument("--resize", choices=["fit", "fill", "inside", "outside", "force"])
    p.add_argument("--allow-upscale", dest="allow_upscale", action=argparse.BooleanOptionalAction, default=None)
    p.add_argument("--target-kb", dest="target_kb", type=int)
    p.add_argument("--gravity")
    p.add_argument("--format", dest="fmt", help=argparse.SUPPRESS)

    # openapi
    g = _group(sub, "openapi", "开放 API（直接使用 Token，受 scopes 约束）")
    _leaf(g, "me", "校验 Token 并返回权限信息", cmd_openapi_me, "openapi me")
    p = _leaf(g, "files", "分页查询文件列表（需 read 权限）", cmd_openapi_files, "openapi files")
    _add_page_args(p)
    p.add_argument("--bucket")
    p.add_argument("--keyword")
    p = _leaf(g, "upload", "上传文件（需 upload 权限）", cmd_openapi_upload, "openapi upload")
    p.add_argument("file")
    p.add_argument("--bucket")
    p = _leaf(g, "delete", "删除文件（需 delete 权限）", cmd_openapi_delete, "openapi delete")
    p.add_argument("file_id")

    return parser


def _users_toggle(args: argparse.Namespace, ctx: Context, enable: bool) -> Any:
    return _update_user(args.user_id, {"status": 1 if enable else 0}, ctx)


def _ensure_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def main(argv: list[str] | None = None) -> int:
    _ensure_utf8()
    parser = build_parser()
    args = parser.parse_args(argv)
    handler = getattr(args, "_handler", None)
    if handler is None:
        group_help = getattr(args, "_group_help", None)
        (group_help or parser).print_help()
        return EXIT_USAGE
    ctx = Context(args)
    try:
        data = handler(args, ctx)
    except CliError as exc:
        _emit_error(exc, ctx.json_mode)
        return exc.exit_code
    except KeyboardInterrupt:
        print("\n已取消", file=sys.stderr)
        return 130
    if data is not None:
        ctx.emit(data)
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
