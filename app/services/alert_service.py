"""告警通知服务：配额超限/同步失败时通过 Webhook 或邮件提醒管理员。

支持冷却时间（同一告警 key 在配置的间隔内只发一次），发送失败仅记日志、
绝不影响业务请求；Webhook 以 JSON POST 推送（含 title / message / level / time）。
"""
import asyncio
import time

import httpx

from app.services import mail_service, site_config
from app.utils.log import get_logger
from app.utils.time import now_shanghai

log = get_logger("alert")

# key -> 上次发送时间（monotonic 秒）；进程内冷却，避免告警风暴
_last_sent: dict[str, float] = {}
# 持有后台发送任务强引用，避免任务未执行即被 GC
_pending_tasks: set = set()


def reset_cooldown() -> None:
    """清空冷却记录（测试与管理调试用）。"""
    _last_sent.clear()


async def _send_webhook(cfg, title: str, message: str, level: str, extra: dict) -> None:
    url = (cfg.alert_webhook_url or "").strip()
    if not url:
        return
    payload = {
        "title": title,
        "message": message,
        "level": level,
        "site": cfg.site_name,
        "time": now_shanghai().isoformat(),
        **(extra or {}),
    }
    async with httpx.AsyncClient(timeout=6) as client:
        resp = await client.post(url, json=payload)
        if resp.status_code >= 400:
            log.warning("告警 Webhook 返回异常 status=%s body=%s", resp.status_code, resp.text[:200])


async def _send_email(cfg, title: str, message: str) -> None:
    to = (cfg.alert_email or "").strip()
    if not to or "@" not in to:
        return
    if not (cfg.smtp_enabled and cfg.smtp_host.strip() and cfg.smtp_from_email.strip()):
        log.debug("未配置可用 SMTP，跳过告警邮件 to=%s", to)
        return
    subject = f"[{cfg.site_name or 'MiniPic'}] {title}"
    await mail_service.send_mail(cfg, to, subject, f"{title}\n\n{message}\n\n时间：{now_shanghai().isoformat()}")


async def notify(
    kind: str,
    title: str,
    message: str,
    *,
    level: str = "warning",
    key: str | None = None,
    extra: dict | None = None,
) -> bool:
    """发送一条告警；返回是否实际发送（未启用/冷却中返回 False）。"""
    cfg = site_config.get_site_config()
    if not cfg.alert_enabled:
        return False
    cooldown_key = key or kind
    interval = max(0, int(cfg.alert_min_interval_minutes or 0)) * 60
    now = time.monotonic()
    last = _last_sent.get(cooldown_key)
    if interval > 0 and last is not None and now - last < interval:
        log.debug("告警冷却中 key=%s 剩余=%ds", cooldown_key, int(interval - (now - last)))
        return False
    _last_sent[cooldown_key] = now

    sent = False
    if (cfg.alert_webhook_url or "").strip():
        try:
            await _send_webhook(cfg, title, message, level, extra or {})
            sent = True
        except Exception as e:
            log.warning("告警 Webhook 发送失败 kind=%s error=%s", kind, e)
    if (cfg.alert_email or "").strip():
        try:
            await _send_email(cfg, title, message)
            sent = True
        except Exception as e:
            log.warning("告警邮件发送失败 kind=%s error=%s", kind, e)
    log.info("告警已发送 kind=%s level=%s sent=%s title=%s", kind, level, sent, title)
    return sent


def notify_async(kind: str, title: str, message: str, **kwargs) -> None:
    """后台发送告警，不阻塞请求/调度主流程。"""
    try:
        task = asyncio.get_running_loop().create_task(notify(kind, title, message, **kwargs))
        _pending_tasks.add(task)
        task.add_done_callback(_pending_tasks.discard)
    except RuntimeError:
        log.debug("无事件循环，跳过异步告警 kind=%s", kind)


def quota_message(scope: str, used: int, limit: int) -> str:
    gb = lambda n: f"{n / (1024 ** 3):.2f} GB"  # noqa: E731
    pct = int(used * 100 / limit) if limit > 0 else 0
    return f"{scope}存储配额已使用 {gb(used)} / {gb(limit)}（{pct}%），请及时清理或扩容。"
