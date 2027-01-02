"""定时同步调度器：进程内后台任务，按 cron 表达式周期性触发桶元数据同步。

设计要点：

1. 轻量轮询 —— 每 TICK 秒捞出 `next_run_at <= now` 的到期任务。
   触发时刻已预先落库，扫描只是一次带索引的简单比对，不做表达式解析，
   因此任务量增长也不会拖慢扫描。

2. 抢占式占位 —— 用「条件更新 running 0→1」领取任务，rowcount 为 1 才算成功。
   多实例（多 worker / 多容器）同时扫描到同一任务时只有一个节点能执行，
   上一轮尚未结束时也不会被重复触发。

3. 不补跑历史 —— 执行结束后以「当前时刻」为基准推算下次触发，
   服务停机一天恢复后只会补跑一次，不会积压出成百上千个历史任务。

4. 异常自愈 —— 扫描/执行中的任何异常都被捕获并记录，不会让调度循环退出；
   单个任务失败只影响自己，不波及其它任务。
"""

import asyncio
import time

from sqlalchemy import select, update

from app.clients import rustfs
from app.config import settings
from app.db.base import AsyncSessionLocal
from app.db.models import SyncTask
from app.services import (
    alert_service,
    file_service,
    file_sync_service,
    site_config,
    storage_config,
    sync_service,
    user_service,
)
from app.utils import cron
from app.utils.log import get_logger
from app.utils.time import now_shanghai

log = get_logger("scheduler")

_TICK_SECONDS = 20  # 到期扫描间隔（秒）；分钟级 cron 下 20s 足够精确
_MAX_CONCURRENT = 2  # 同时执行的同步任务数上限，避免打满数据库连接池
_MAX_MESSAGE_LEN = 500  # 任务最近一次执行结果的最大存储长度

_loop_task: asyncio.Task | None = None
_semaphore: asyncio.Semaphore | None = None


def _get_semaphore() -> asyncio.Semaphore:
    """惰性获取并发闸门：保证手动触发在未启动调度器时也能正常工作。"""
    global _semaphore
    if _semaphore is None:
        _semaphore = asyncio.Semaphore(_MAX_CONCURRENT)
    return _semaphore


# ----------------------------- 生命周期 ----------------------------- #


async def start() -> None:
    """启动调度循环（幂等）。"""
    global _loop_task
    if _loop_task and not _loop_task.done():
        return
    _get_semaphore()
    _loop_task = asyncio.create_task(_loop(), name="sync-scheduler")
    log.info(
        "定时同步调度器已启动：扫描间隔=%ds 并发上限=%d",
        _TICK_SECONDS, _MAX_CONCURRENT,
    )


async def stop() -> None:
    """停止调度循环（幂等）；已在运行的同步任务不受影响，由其自身跑完。"""
    global _loop_task
    if not _loop_task:
        return
    _loop_task.cancel()
    try:
        await _loop_task
    except asyncio.CancelledError:
        pass
    except Exception:
        log.exception("调度器退出时发生异常")
    _loop_task = None
    log.info("定时同步调度器已停止")


async def run_now(task_id: int) -> None:
    """立即执行一次指定任务（手动触发入口）。

    与自动调度共用同一套「占位 → 执行 → 复位」流程，因此手动执行同样
    受并发保护：任务正在运行时返回 False，调用方据此提示用户。
    """
    await _run(task_id)


async def _loop() -> None:
    # 启动时先补算缺失的 next_run_at（如任务在调度器停止期间被创建）
    await _repair_next_run()
    ticks = 0
    while True:
        await asyncio.sleep(_TICK_SECONDS)
        ticks += 1
        try:
            await _scan()
        except asyncio.CancelledError:
            raise
        except Exception:
            # 捕获一切异常：任一轮扫描失败都不能让调度循环退出
            log.exception("定时同步扫描异常")
        # 多实例配置刷新：定期检查站点/存储配置缓存是否过期并重新加载
        try:
            await storage_config.refresh_if_stale()
            await site_config.refresh_if_stale()
        except asyncio.CancelledError:
            raise
        except Exception:
            log.debug("配置缓存刷新检查异常", exc_info=True)
        # 顺带清理超时未收尾的多分片上传缓存（孤儿分片，内存/存储双释放）；
        # 失败只告警，不影响调度
        try:
            await rustfs.sweep_multipart_buffers()
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("孤儿多分片缓存清理异常")
        # 每 15 个 tick（约 5 分钟）做一次后台巡检：
        # 1) 回收站到期对象与缺失元数据的彻底清理；
        # 2) 派生版本补生成（兜底 BackgroundTasks 丢失/失败重试）。
        if ticks % 15 == 0:
            from app.db.base import AsyncSessionLocal
            from app.services import audit_service, image_service, lock_service

            # 以下巡检为单例任务：多实例通过数据库分布式锁互斥，避免重复清理
            try:
                async with lock_service.distributed_lock("maintenance:purge", ttl_seconds=120) as ok:
                    if ok:
                        async with AsyncSessionLocal() as session:
                            await file_service.purge_expired(session)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("回收站到期清理异常")
            try:
                async with lock_service.distributed_lock("maintenance:variants", ttl_seconds=300) as ok:
                    if ok:
                        await image_service.sweep_pending(limit=5)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("派生版本巡检异常")
            try:
                async with lock_service.distributed_lock("maintenance:audit", ttl_seconds=120) as ok:
                    if ok:
                        async with AsyncSessionLocal() as session:
                            await audit_service.cleanup_old(session, settings.AUDIT_RETENTION_DAYS)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("审计日志清理异常")


# ----------------------------- 扫描与执行 ----------------------------- #


async def _scan() -> None:
    """捞出所有到期任务并派发执行。"""
    now = now_shanghai()
    async with AsyncSessionLocal() as session:
        rows = (
            await session.execute(
                select(SyncTask.id).where(
                    SyncTask.enabled == 1,
                    SyncTask.running == 0,
                    SyncTask.next_run_at.is_not(None),
                    SyncTask.next_run_at <= now,
                )
            )
        ).scalars().all()

    for task_id in rows:
        asyncio.create_task(_run(task_id), name=f"sync-task-{task_id}")


async def _run(task_id: int) -> bool:
    """领取并执行一次任务；返回是否真正执行（未领取到则不执行）。"""
    if not await _claim(task_id):
        return False
    try:
        async with _get_semaphore():
            await _execute(task_id)
    except Exception:
        log.exception("定时同步任务执行异常 task_id=%s", task_id)
    finally:
        # 无论成功/失败/被取消都要释放占位，否则任务将永久无法再次触发
        await _release(task_id)
    return True


async def _claim(task_id: int) -> bool:
    """抢占式占位：条件更新保证同一任务同一时刻只被一个执行者领取。"""
    async with AsyncSessionLocal() as session:
        res = await session.execute(
            update(SyncTask)
            .where(SyncTask.id == task_id, SyncTask.running == 0)
            .values(running=1)
        )
        await session.commit()
        return (res.rowcount or 0) == 1


async def _release(task_id: int) -> None:
    async with AsyncSessionLocal() as session:
        await session.execute(
            update(SyncTask).where(SyncTask.id == task_id).values(running=0)
        )
        await session.commit()


async def _execute(task_id: int) -> None:
    """执行同步、写同步日志，并回填任务的执行情况与下次触发时间。"""
    async with AsyncSessionLocal() as session:
        task = await session.get(SyncTask, task_id)
        if not task:
            return

        started = now_shanghai()
        begin = time.perf_counter()
        log_rec = await sync_service.create_sync_log(
            session,
            bucket=task.bucket,
            prefix=task.prefix,
            force=bool(task.force),
            operator=f"schedule:{task.name}",
            task_id=task.id,
        )
        try:
            # 定时同步任务属于平台级维护，只同步平台管理员自己的对象存储
            owner_id = await user_service.platform_owner_id(session)
            result = await file_sync_service.sync_from_rustfs(
                session, task.bucket, task.prefix, bool(task.force), owner_id=owner_id
            )
            duration = int((time.perf_counter() - begin) * 1000)
            await sync_service.finish_sync_log(
                session, log_rec.id, "success", result, duration_ms=duration
            )
            status = "success"
            message = (
                f"扫描 {result.get('total', 0)}，新增 {result.get('created', 0)}，"
                f"更新 {result.get('updated', 0)}，跳过 {result.get('skipped', 0)}"
            )
            log.info(
                "定时同步完成 task=%s bucket=%s 耗时=%dms %s",
                task.name, task.bucket, duration, message,
            )
        except Exception as e:
            duration = int((time.perf_counter() - begin) * 1000)
            await sync_service.finish_sync_log(
                session,
                log_rec.id,
                "failed",
                {"total": 0, "created": 0, "updated": 0, "skipped": 0},
                error=str(e),
                duration_ms=duration,
            )
            status = "failed"
            message = str(e)
            log.error(
                "定时同步失败 task=%s bucket=%s 耗时=%dms error=%s",
                task.name, task.bucket, duration, e,
            )
            if site_config.get_site_config().alert_sync_fail_enabled:
                alert_service.notify_async(
                    "sync_failed",
                    "定时同步任务失败",
                    f"任务「{task.name}」同步桶 {task.bucket} 失败：{str(e)[:500]}",
                    key=f"sync_failed:{task.id}",
                    level="error",
                    extra={"task_id": task.id, "task": task.name, "bucket": task.bucket},
                )

        task.last_run_at = started
        task.last_status = status
        task.last_message = (message or "")[:_MAX_MESSAGE_LEN]
        task.run_count = (task.run_count or 0) + 1
        if status == "failed":
            task.fail_count = (task.fail_count or 0) + 1

        # 以「当前时刻」而非上次计划时间推算：服务长期停机后只补跑一次
        try:
            task.next_run_at = cron.next_after(task.cron_expr, now_shanghai())
        except Exception as e:
            # 表达式理论上已在创建/更新时校验过；真出问题时停用任务并留下原因，
            # 好过让它以异常状态反复触发
            task.next_run_at = None
            task.enabled = 0
            task.last_status = "failed"
            task.last_message = f"cron 表达式无效，任务已停用：{e}"[:_MAX_MESSAGE_LEN]
            log.error("定时任务 cron 表达式无效，已停用 task=%s expr=%s", task.name, task.cron_expr)

        task.updated_at = now_shanghai()
        await session.commit()


async def _repair_next_run() -> None:
    """补齐缺失下次触发时间的启用任务（正常流程不会缺失，属兜底修复）。"""
    async with AsyncSessionLocal() as session:
        rows = (
            await session.execute(
                select(SyncTask).where(
                    SyncTask.enabled == 1,
                    SyncTask.running == 0,
                    SyncTask.next_run_at.is_(None),
                )
            )
        ).scalars().all()
        if not rows:
            return
        now = now_shanghai()
        for task in rows:
            try:
                task.next_run_at = cron.next_after(task.cron_expr, now)
            except Exception as e:
                task.enabled = 0
                task.last_status = "failed"
                task.last_message = f"cron 表达式无效，任务已停用：{e}"[:_MAX_MESSAGE_LEN]
                log.error(
                    "定时任务 cron 表达式无效，已停用 task=%s expr=%s",
                    task.name, task.cron_expr,
                )
        await session.commit()
        log.info("启动时补齐 %d 个定时任务的下次执行时间", len(rows))
