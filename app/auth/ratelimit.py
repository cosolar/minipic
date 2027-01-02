"""登录失败限流：基于内存的滑动窗口（单实例部署足够）。

设计要点：
- 维度是「IP + 用户名」而非单纯 IP：只按 IP 会让同一 NAT 出口的用户互相误伤，
  只按用户名则无法阻止针对某个账号的分布式爆破，两者结合更稳妥。
- 状态存进程内存：重启即清空，对单机部署可接受；
  多实例部署时应改用 Redis，并在键中包含实例标识或共享存储。
- 只记录失败，成功即清空计数。
"""
import threading
import time
from dataclasses import dataclass, field

from app.config import settings
from app.utils.log import get_logger

log = get_logger("ratelimit")


@dataclass
class _Attempt:
    """单个维度的失败记录。"""
    fails: list[float] = field(default_factory=list)
    locked_until: float = 0.0


_lock = threading.Lock()
_attempts: dict[str, _Attempt] = {}

# 内存兜底：避免攻击者用海量随机用户名撑爆字典
_MAX_TRACKED_KEYS = 10_000


def _key(ip: str, username: str) -> str:
    # 用户名统一小写，避免同账号大小写变形绕过限流
    return f"{ip}|{username.lower()}"


def _prune_locked(now: float) -> None:
    """定期清理已过期的条目，防止字典无限增长。"""
    if len(_attempts) <= _MAX_TRACKED_KEYS:
        return
    expired = [
        k
        for k, v in _attempts.items()
        if v.locked_until < now
        and (not v.fails or now - v.fails[-1] > settings.LOGIN_FAIL_WINDOW_SECONDS)
    ]
    for k in expired:
        _attempts.pop(k, None)


def is_locked(ip: str, username: str) -> int:
    """返回剩余锁定秒数；0 表示未锁定。"""
    if settings.LOGIN_MAX_FAILS <= 0:
        return 0
    now = time.monotonic()
    with _lock:
        att = _attempts.get(_key(ip, username))
        if not att:
            return 0
        remain = att.locked_until - now
        return int(remain) if remain > 0 else 0


def record_failure(ip: str, username: str) -> int:
    """记录一次登录失败，返回剩余锁定秒数（0 表示尚未触发锁定）。"""
    if settings.LOGIN_MAX_FAILS <= 0:
        return 0

    now = time.monotonic()
    window = settings.LOGIN_FAIL_WINDOW_SECONDS
    max_fails = settings.LOGIN_MAX_FAILS

    with _lock:
        _prune_locked(now)
        key = _key(ip, username)
        att = _attempts.setdefault(key, _Attempt())

        # 丢弃窗口期之外的旧失败记录
        att.fails = [t for t in att.fails if now - t < window]
        att.fails.append(now)

        if len(att.fails) >= max_fails:
            att.locked_until = now + settings.LOGIN_LOCKOUT_SECONDS
            att.fails.clear()
            log.warning(
                "登录失败次数超限，已临时锁定 ip=%s username=%s 锁定时长=%ds",
                ip, username, settings.LOGIN_LOCKOUT_SECONDS,
            )
            return settings.LOGIN_LOCKOUT_SECONDS
        return 0


def failure_count(ip: str, username: str) -> int:
    """窗口期内当前失败次数（用于判断是否切换邮箱验证码登录）。"""
    now = time.monotonic()
    window = settings.LOGIN_FAIL_WINDOW_SECONDS
    with _lock:
        att = _attempts.get(_key(ip, username))
        if not att:
            return 0
        if att.locked_until > now:
            return max(len(att.fails), settings.LOGIN_MAX_FAILS)
        att.fails = [t for t in att.fails if now - t < window]
        return len(att.fails)


def record_success(ip: str, username: str) -> None:
    """登录成功，清空该维度的失败记录。"""
    with _lock:
        _attempts.pop(_key(ip, username), None)


def clear_user(username: str) -> None:
    """清空某账号在所有 IP 下的失败记录（邮箱验证码登录/重置密码成功后调用）。"""
    suffix = f"|{(username or '').lower()}"
    with _lock:
        for k in [k for k in _attempts if k.endswith(suffix)]:
            _attempts.pop(k, None)


# 注册限流：按 IP 滑动窗口计数，防止批量刷号（每个号会占用本地配置与配额资源）
_register_hits: dict[str, list[float]] = {}
_MAX_REGISTER_IPS = 5000


def consume_register(ip: str, limit: int, window_seconds: int) -> bool:
    """登记一次注册尝试；窗口期内超过上限返回 False。

    计数包含尝试而非仅成功注册，避免批量提交失败请求反复冲击接口。
    limit<=0 表示不限制。
    """
    if limit <= 0:
        return True
    now = time.monotonic()
    with _lock:
        hits = [t for t in _register_hits.get(ip or "-", []) if now - t < window_seconds]
        if len(hits) >= limit:
            _register_hits[ip or "-"] = hits
            return False
        hits.append(now)
        _register_hits[ip or "-"] = hits
        if len(_register_hits) > _MAX_REGISTER_IPS:
            expired = [k for k, v in _register_hits.items() if not v or now - v[-1] > window_seconds]
            for k in expired[: max(1, len(_register_hits) - _MAX_REGISTER_IPS)]:
                _register_hits.pop(k, None)
        return True


def reset_register_hits() -> None:
    """清空注册限流计数（测试与运维手工解锁用）。"""
    with _lock:
        _register_hits.clear()
