import asyncio

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import get_session
from app.db.models import User
from app.routers.settings import require_admin
from app.schemas.sync import (
    PaginatedSyncLogs,
    PaginatedSyncTasks,
    SyncLogOut,
    SyncLogQuery,
    SyncTaskIn,
    SyncTaskOut,
    SyncTaskQuery,
    SyncTaskUpdate,
)
from app.services import scheduler, sync_service
from app.utils import cron
from app.utils.log import get_logger
from app.utils.time import now_shanghai

log = get_logger("sync")

router = APIRouter(prefix="/api/sync", tags=["sync"])


def _to_int(id_: str) -> int:
    """把路径参数转成 int；ID 一律以字符串传输（JS 大整数精度问题）。"""
    try:
        return int(id_)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="无效的任务 ID")


def _task_out(task) -> SyncTaskOut:
    """ORM 对象 → 出参模型，并附带 cron 的人类可读描述。"""
    out = SyncTaskOut.model_validate(task)
    out.cron_desc = cron.describe(task.cron_expr)
    return out


@router.get(
    "/logs",
    response_model=PaginatedSyncLogs,
    dependencies=[Depends(require_admin)],
    summary="同步日志列表（分页，按开始时间倒序）",
)
async def list_logs(
    q: SyncLogQuery = Depends(),
    session: AsyncSession = Depends(get_session),
):
    items, total = await sync_service.list_sync_logs(session, q)
    return PaginatedSyncLogs(
        items=[SyncLogOut.model_validate(i) for i in items],
        total=total,
        page=q.page,
        page_size=q.page_size,
    )


@router.get(
    "/stats",
    dependencies=[Depends(require_admin)],
    summary="同步统计概览：总次数、成功/失败/进行中、最近一次同步",
)
async def sync_stats(session: AsyncSession = Depends(get_session)):
    data = await sync_service.stats(session)
    return {"code": 0, "message": "ok", **data}


# ----------------------------- 定时同步任务 ----------------------------- #


@router.get(
    "/tasks/stats",
    dependencies=[Depends(require_admin)],
    summary="定时任务概览：任务数、启用数、执行中、失败任务、今日执行次数",
)
async def task_stats(session: AsyncSession = Depends(get_session)):
    data = await sync_service.task_stats(session)
    return {"code": 0, "message": "ok", **data}


@router.get(
    "/tasks",
    response_model=PaginatedSyncTasks,
    dependencies=[Depends(require_admin)],
    summary="定时任务列表（分页，按创建时间倒序）",
)
async def list_tasks(
    q: SyncTaskQuery = Depends(),
    session: AsyncSession = Depends(get_session),
):
    items, total = await sync_service.list_tasks(session, q)
    return PaginatedSyncTasks(
        items=[_task_out(i) for i in items],
        total=total,
        page=q.page,
        page_size=q.page_size,
    )


@router.post(
    "/tasks",
    response_model=SyncTaskOut,
    summary="新建定时任务",
)
async def create_task(
    payload: SyncTaskIn,
    current: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    if await sync_service.get_task_by_name(session, payload.name.strip()):
        log.warning("新建定时任务被拒：名称已存在 name=%s operator=%s", payload.name, current.username)
        raise HTTPException(status_code=400, detail="任务名称已存在")
    try:
        rec = await sync_service.create_task(
            session,
            name=payload.name,
            bucket=payload.bucket,
            prefix=payload.prefix,
            force=payload.force,
            cron_expr=payload.cron_expr,
            enabled=payload.enabled,
            created_by=current.username,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    log.info(
        "新建定时任务 name=%s bucket=%s cron=%s operator=%s",
        rec.name, rec.bucket, rec.cron_expr, current.username,
    )
    return _task_out(rec)


@router.get(
    "/tasks/{id}",
    response_model=SyncTaskOut,
    dependencies=[Depends(require_admin)],
    summary="获取单个定时任务详情",
)
async def get_task(id: str, session: AsyncSession = Depends(get_session)):
    rec = await sync_service.get_task(session, _to_int(id))
    if not rec:
        raise HTTPException(status_code=404, detail="任务不存在")
    return _task_out(rec)


@router.put(
    "/tasks/{id}",
    response_model=SyncTaskOut,
    summary="修改定时任务配置",
)
async def update_task(
    id: str,
    payload: SyncTaskUpdate,
    current: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    task_id = _to_int(id)
    rec = await sync_service.get_task(session, task_id)
    if not rec:
        raise HTTPException(status_code=404, detail="任务不存在")

    data = payload.model_dump(exclude_unset=True)
    if "name" in data and data["name"] and data["name"].strip() != rec.name:
        dup = await sync_service.get_task_by_name(session, data["name"].strip())
        if dup and dup.id != task_id:
            raise HTTPException(status_code=400, detail="任务名称已存在")
    if not data:
        return _task_out(rec)

    try:
        rec = await sync_service.update_task(session, rec, **data)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    log.info("修改定时任务 id=%s 字段=%s operator=%s", task_id, list(data), current.username)
    return _task_out(rec)


@router.delete(
    "/tasks/{id}",
    summary="删除定时任务",
)
async def delete_task(
    id: str,
    current: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    task_id = _to_int(id)
    rec = await sync_service.get_task(session, task_id)
    if not rec:
        raise HTTPException(status_code=404, detail="任务不存在")
    if rec.running:
        # 正在执行时删除会让收尾逻辑写不回记录，也会打断进行中的同步
        raise HTTPException(status_code=409, detail="任务正在执行中，请稍后再试")
    name = rec.name
    await sync_service.delete_task(session, rec)
    log.info("删除定时任务 id=%s name=%s operator=%s", task_id, name, current.username)
    return {"code": 0, "message": "deleted", "id": id}


@router.post(
    "/tasks/{id}/run",
    summary="立即执行一次定时任务（不影响其启用状态与后续排程）",
)
async def run_task(
    id: str,
    current: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    task_id = _to_int(id)
    rec = await sync_service.get_task(session, task_id)
    if not rec:
        raise HTTPException(status_code=404, detail="任务不存在")
    if rec.running:
        raise HTTPException(status_code=409, detail="任务正在执行中")

    # 已停用的任务也允许手动执行：用户显式点击即表示要立刻跑一次。
    # 派发到后台执行，同步大桶可能耗时较久，不能阻塞请求。
    asyncio.create_task(scheduler.run_now(task_id), name=f"manual-sync-{task_id}")
    log.info("手动触发定时任务 id=%s name=%s operator=%s", task_id, rec.name, current.username)
    return {"code": 0, "message": "任务已触发", "id": id}


@router.post(
    "/tasks/{id}/reschedule",
    response_model=SyncTaskOut,
    summary="按当前时刻重算任务的下次执行时间（丢弃已过期的排程）",
)
async def reschedule_task(
    id: str,
    current: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    task_id = _to_int(id)
    rec = await sync_service.get_task(session, task_id)
    if not rec:
        raise HTTPException(status_code=404, detail="任务不存在")
    try:
        next_run = cron.next_after(rec.cron_expr, now_shanghai())
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    rec.next_run_at = next_run
    rec.updated_at = now_shanghai()
    await session.commit()
    await session.refresh(rec)
    log.info(
        "重算定时任务排程 id=%s name=%s next_run_at=%s operator=%s",
        task_id, rec.name, next_run, current.username,
    )
    return _task_out(rec)
