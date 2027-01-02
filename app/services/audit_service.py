"""操作审计日志服务：记录关键用户/管理员操作，失败不影响主流程。

请求内的审计记录先放入 ContextVar 队列，由请求会话在事务提交/回滚后统一落库，
避免 SQLite 单连接池下多 session 并发写入导致记录丢失；非请求上下文（如调度器）
则退化为后台任务写入。
"""
from contextvars import ContextVar
from datetime import timedelta

from sqlalchemy import delete as sa_delete
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import AsyncSessionLocal
from app.db.models import AuditLog
from app.utils.log import get_logger
from app.utils.snowflake import gen_id
from app.utils.time import now_shanghai

log = get_logger("audit")

# 持有后台任务强引用，避免 asyncio 仅弱引用导致任务尚未执行即被 GC
_pending_tasks: set = set()
# 当前 HTTP 请求的待写审计队列
_pending_ctx: ContextVar[list | None] = ContextVar("audit_pending", default=None)


def _build_log(kwargs: dict) -> AuditLog:
    user_id = kwargs.get("user_id")
    return AuditLog(
        id=gen_id(),
        user_id=int(user_id) if user_id is not None else None,
        username=(kwargs.get("username") or "")[:64] or None,
        action=(kwargs.get("action") or "")[:64],
        target=(kwargs.get("target") or "")[:512],
        detail=(kwargs.get("detail") or "")[:4000],
        ip=(kwargs.get("ip") or "")[:64] or None,
        status=(kwargs.get("status") or "success")[:16],
        created_at=now_shanghai(),
    )


def begin_request() -> tuple:
    """请求入口调用：初始化当前请求的审计队列。"""
    entries: list = []
    token = _pending_ctx.set(entries)
    return token, entries


def end_request(token) -> None:
    """请求结束调用：恢复上一个上下文。"""
    try:
        _pending_ctx.reset(token)
    except Exception:
        pass


async def flush_entries(session: AsyncSession, entries: list) -> int:
    """把队列中的审计记录写入指定会话并提交（失败仅记日志）。"""
    batch = list(entries)
    entries.clear()
    if not batch:
        return 0
    try:
        for kw in batch:
            session.add(_build_log(kw))
        await session.commit()
    except Exception as e:  # 审计失败绝不影响业务请求
        log.warning("写入审计日志失败 count=%s error=%s", len(batch), e)
        try:
            await session.rollback()
        except Exception:
            pass
        return 0
    return len(batch)


async def flush_pending_for_session(session: AsyncSession) -> int:
    """在请求会话完成主事务后，把本请求挂起的审计记录落库。"""
    entries = _pending_ctx.get()
    if not entries:
        return 0
    return await flush_entries(session, entries)


async def flush_pending_standalone() -> int:
    """兜底：若请求未经过带会话的依赖，使用独立会话写入剩余记录。"""
    entries = _pending_ctx.get()
    if not entries:
        return 0
    try:
        async with AsyncSessionLocal() as s:
            return await flush_entries(s, entries)
    except Exception as e:
        log.warning("兜底写入审计日志失败 error=%s", e)
        return 0


async def record(
    *,
    user_id: int | None,
    username: str | None,
    action: str,
    target: str = "",
    detail: str = "",
    ip: str | None = None,
    status: str = "success",
) -> None:
    """直接写入一条审计日志（独立 session，best-effort，不影响调用方事务）。"""
    try:
        async with AsyncSessionLocal() as s:
            s.add(
                _build_log(
                    {
                        "user_id": user_id,
                        "username": username,
                        "action": action,
                        "target": target,
                        "detail": detail,
                        "ip": ip,
                        "status": status,
                    }
                )
            )
            await s.commit()
    except Exception as e:  # 审计失败绝不影响业务请求
        log.warning("写入审计日志失败 action=%s user=%s error=%s", action, username, e)


def record_async(**kwargs) -> None:
    """记录审计日志（不阻塞业务响应）。

    在 HTTP 请求上下文内先入队，由请求会话提交/回滚后统一落库；
    非请求上下文（如调度器）退化为后台任务写入。
    """
    entries = _pending_ctx.get()
    if entries is not None:
        entries.append(kwargs)
        return
    import asyncio

    try:
        task = asyncio.get_running_loop().create_task(record(**kwargs))
        _pending_tasks.add(task)
        task.add_done_callback(_pending_tasks.discard)
    except RuntimeError:
        try:
            asyncio.run(record(**kwargs))
        except Exception as e:  # 审计失败绝不影响业务请求
            log.warning("写入审计日志失败 action=%s error=%s", kwargs.get("action"), e)


async def list_logs(
    session: AsyncSession,
    *,
    page: int = 1,
    page_size: int = 20,
    action: str | None = None,
    username: str | None = None,
    keyword: str | None = None,
    status: str | None = None,
) -> tuple[list[AuditLog], int]:
    cond = []
    if action:
        cond.append(AuditLog.action == action.strip())
    if username:
        cond.append(AuditLog.username.like(f"%{username.strip()}%"))
    if status:
        cond.append(AuditLog.status == status.strip())
    if keyword:
        kw = f"%{keyword.strip()}%"
        cond.append(
            or_(
                AuditLog.target.like(kw),
                AuditLog.detail.like(kw),
                AuditLog.action.like(kw),
                AuditLog.username.like(kw),
            )
        )
    total = int(
        (await session.execute(select(func.count()).select_from(AuditLog).where(*cond))).scalar_one()
        or 0
    )
    page = max(1, int(page or 1))
    page_size = max(1, min(int(page_size or 20), 100))
    rows = (
        await session.execute(
            select(AuditLog)
            .where(*cond)
            .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
            .limit(page_size)
            .offset((page - 1) * page_size)
        )
    ).scalars().all()
    return list(rows), total


async def list_actions(session: AsyncSession) -> list[str]:
    res = await session.execute(select(AuditLog.action).distinct().order_by(AuditLog.action.asc()))
    return [r[0] for r in res.all() if r[0]]


async def cleanup_old(session: AsyncSession, days: int) -> int:
    if int(days or 0) <= 0:
        return 0
    cutoff = now_shanghai() - timedelta(days=int(days))
    res = await session.execute(sa_delete(AuditLog).where(AuditLog.created_at < cutoff))
    await session.commit()
    return int(res.rowcount or 0)
