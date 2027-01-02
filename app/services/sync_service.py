from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import SyncLog, SyncTask
from app.utils import cron
from app.utils.snowflake import gen_id
from app.utils.time import now_shanghai
from app.utils.url import validate_bucket_name


async def create_sync_log(
    session: AsyncSession,
    *,
    sync_type: str = "rustfs",
    bucket: str = "",
    prefix: str = "",
    force: bool = False,
    operator: str | None = None,
    task_id: int | None = None,
) -> SyncLog:
    """在同步开始前写入一条 running 状态的日志，返回记录用于结束后回填结果。"""
    rec = SyncLog(
        id=gen_id(),
        sync_type=sync_type,
        bucket=bucket,
        prefix=prefix,
        force=1 if force else 0,
        status="running",
        operator=operator,
        task_id=task_id,
        started_at=now_shanghai(),
    )
    session.add(rec)
    await session.commit()
    await session.refresh(rec)
    return rec


async def finish_sync_log(
    session: AsyncSession,
    log_id: int,
    status: str,
    counts: dict,
    error: str | None = None,
    duration_ms: int | None = None,
) -> None:
    """同步结束后回填状态与计数（total/created/updated/skipped）、耗时与错误信息。"""
    rec = await session.get(SyncLog, log_id)
    if not rec:
        return
    rec.status = status
    rec.total = counts.get("total", 0)
    rec.created = counts.get("created", 0)
    rec.updated = counts.get("updated", 0)
    rec.skipped = counts.get("skipped", 0)
    rec.error = error
    if duration_ms is not None:
        rec.duration_ms = duration_ms
    rec.finished_at = now_shanghai()
    await session.commit()


async def get_log(session: AsyncSession, log_id: int) -> SyncLog | None:
    return await session.get(SyncLog, log_id)


async def list_sync_logs(session: AsyncSession, q) -> tuple[list[SyncLog], int]:
    """分页查询同步日志，按开始时间倒序。"""
    stmt = select(SyncLog)
    if getattr(q, "status", None):
        stmt = stmt.where(SyncLog.status == q.status)

    total_res = await session.execute(select(func.count()).select_from(stmt.subquery()))
    total = total_res.scalar_one()

    stmt = stmt.order_by(SyncLog.started_at.desc())
    stmt = stmt.limit(q.page_size).offset((q.page - 1) * q.page_size)
    res = await session.execute(stmt)
    items = list(res.scalars().all())
    return items, total


async def stats(session: AsyncSession) -> dict:
    """同步概览：总次数、成功/失败/进行中计数，以及最近一次同步的时间与状态。"""
    total = await session.scalar(select(func.count()).select_from(SyncLog)) or 0
    success = (
        await session.scalar(
            select(func.count()).select_from(SyncLog).where(SyncLog.status == "success")
        )
        or 0
    )
    failed = (
        await session.scalar(
            select(func.count()).select_from(SyncLog).where(SyncLog.status == "failed")
        )
        or 0
    )
    running = (
        await session.scalar(
            select(func.count()).select_from(SyncLog).where(SyncLog.status == "running")
        )
        or 0
    )
    last = (
        await session.scalar(
            select(SyncLog).order_by(SyncLog.started_at.desc()).limit(1)
        )
    )
    return {
        "total": total,
        "success": success,
        "failed": failed,
        "running": running,
        "last_sync_at": last.started_at if last else None,
        "last_status": last.status if last else None,
    }


# ----------------------------- 定时同步任务 ----------------------------- #
# 说明：任务表只存「配置 + 上次执行情况」，真正的触发由 app.services.scheduler
# 后台轮询 next_run_at 完成，保证任务在接口进程内执行、且与请求生命周期解耦。


async def _reload(session: AsyncSession, rec: SyncTask) -> SyncTask:
    await session.commit()
    await session.refresh(rec)
    return rec


async def create_task(session: AsyncSession, **kwargs) -> SyncTask:
    """新建定时任务：校验桶名与 cron，并立即推算出首次执行时间。

    校验失败抛 ValueError，由路由层转成 400 并把原因返回给前端。
    """
    bucket = validate_bucket_name(kwargs.get("bucket"))
    expr = (kwargs.get("cron_expr") or "").strip()
    cron.validate(expr)
    # 先推算一次再落库：表达式不可满足时（如 0 0 30 2 *）立刻报错，
    # 不会留下一条永远不会被调度的脏任务
    next_run = cron.next_after(expr, now_shanghai())

    rec = SyncTask(
        id=gen_id(),
        name=(kwargs.get("name") or "").strip(),
        bucket=bucket,
        prefix=(kwargs.get("prefix") or "").strip(),
        force=1 if kwargs.get("force") else 0,
        cron_expr=expr,
        enabled=1 if kwargs.get("enabled", True) else 0,
        running=0,
        run_count=0,
        fail_count=0,
        created_by=kwargs.get("created_by"),
        next_run_at=next_run,
    )
    session.add(rec)
    return await _reload(session, rec)


async def get_task(session: AsyncSession, task_id: int) -> SyncTask | None:
    return await session.get(SyncTask, task_id)


async def get_task_by_name(session: AsyncSession, name: str) -> SyncTask | None:
    res = await session.execute(select(SyncTask).where(SyncTask.name == name))
    return res.scalar_one_or_none()


async def update_task(session: AsyncSession, rec: SyncTask, **kwargs) -> SyncTask:
    """局部更新任务配置。

    只处理显式传入（非 None）的字段；修改 cron 表达式或重新启用任务时
    重算 next_run_at，否则沿用原计划，避免误改触发节奏。
    """
    if "name" in kwargs and kwargs["name"] is not None:
        rec.name = kwargs["name"].strip()
    if "bucket" in kwargs and kwargs["bucket"] is not None:
        rec.bucket = validate_bucket_name(kwargs["bucket"])
    if "prefix" in kwargs and kwargs["prefix"] is not None:
        rec.prefix = kwargs["prefix"].strip()
    if "force" in kwargs and kwargs["force"] is not None:
        rec.force = 1 if kwargs["force"] else 0
    if "enabled" in kwargs and kwargs["enabled"] is not None:
        rec.enabled = 1 if kwargs["enabled"] else 0

    need_reschedule = False
    if "cron_expr" in kwargs and kwargs["cron_expr"] is not None:
        expr = kwargs["cron_expr"].strip()
        cron.validate(expr)
        if expr != rec.cron_expr:
            rec.cron_expr = expr
            need_reschedule = True
    # 任务从停用改为启用时，原 next_run_at 可能已过期（停留在停用时刻），
    # 必须重新推算，否则会被调度器判定为「立即到期」而补跑一次历史任务。
    if "enabled" in kwargs and kwargs["enabled"] and not rec.next_run_at:
        need_reschedule = True
    if need_reschedule:
        rec.next_run_at = cron.next_after(rec.cron_expr, now_shanghai())

    rec.updated_at = now_shanghai()
    return await _reload(session, rec)


async def delete_task(session: AsyncSession, rec: SyncTask) -> None:
    await session.delete(rec)
    await session.commit()


async def list_tasks(session: AsyncSession, q) -> tuple[list[SyncTask], int]:
    """分页查询定时任务：启用状态可过滤，默认按创建时间倒序。"""
    stmt = select(SyncTask)
    if getattr(q, "enabled", None) is not None:
        stmt = stmt.where(SyncTask.enabled == (1 if q.enabled else 0))
    keyword = (getattr(q, "keyword", None) or "").strip()
    if keyword:
        stmt = stmt.where(SyncTask.name.contains(keyword))

    total_res = await session.execute(select(func.count()).select_from(stmt.subquery()))
    total = total_res.scalar_one()

    stmt = stmt.order_by(SyncTask.created_at.desc())
    stmt = stmt.limit(q.page_size).offset((q.page - 1) * q.page_size)
    res = await session.execute(stmt)
    return list(res.scalars().all()), total


async def task_stats(session: AsyncSession) -> dict:
    """定时任务概览：任务总数、启用数、执行中数、失败任务数、今日执行次数与最近执行时间。"""
    total = await session.scalar(select(func.count()).select_from(SyncTask)) or 0
    enabled = (
        await session.scalar(
            select(func.count()).select_from(SyncTask).where(SyncTask.enabled == 1)
        )
        or 0
    )
    running = (
        await session.scalar(
            select(func.count()).select_from(SyncTask).where(SyncTask.running == 1)
        )
        or 0
    )
    failed_tasks = (
        await session.scalar(
            select(func.count())
            .select_from(SyncTask)
            .where(SyncTask.last_status == "failed")
        )
        or 0
    )
    last_run_at = await session.scalar(
        select(func.max(SyncTask.last_run_at))
    )

    # 今日 00:00（上海时间）起、由定时任务触发的同步次数
    today_start = now_shanghai().replace(hour=0, minute=0, second=0, microsecond=0)
    runs_today = (
        await session.scalar(
            select(func.count())
            .select_from(SyncLog)
            .where(SyncLog.task_id.is_not(None), SyncLog.started_at >= today_start)
        )
        or 0
    )
    return {
        "total": total,
        "enabled": enabled,
        "running": running,
        "failed_tasks": failed_tasks,
        "runs_today": runs_today,
        "last_run_at": last_run_at,
    }
