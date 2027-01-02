"""访问统计服务：记录公开访问与图片代理请求的次数、独立访客与流量，按天聚合。

- 所有对外读取出口（/f、/v、/proxy）统一调用 record_access；
- 访问事件先写入进程内缓冲，由后台协程定时批量落库（单事务 + 原子 upsert），
  避免每次访问都开事务写数据库，高并发热点图片下不会把连接池与行锁打满；
- 独立访客（UV）按 (文件, 天, IP 摘要) 去重，同一访客一天内多次访问只计 1 次；
- 记录 owner_id 便于多租户下按用户维度聚合，无需 join 已删除文件。
"""
import asyncio
import hashlib
from datetime import timedelta

from sqlalchemy import case, func, select
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.base import AsyncSessionLocal
from app.db.models import AccessStatDaily, AccessVisitorDaily
from app.utils.log import get_logger
from app.utils.snowflake import gen_id
from app.utils.time import now_shanghai

log = get_logger("visit")

# 缓冲落库周期（秒）与条目上限：达到上限时立即触发落库，防止突发流量撑大内存
FLUSH_INTERVAL_SECONDS = 1.5
MAX_PENDING_ENTRIES = 20000

# (file_id, day, owner_id) -> [views, bytes_served]
_pending_stats: dict[tuple[int, str, int | None], list[int]] = {}
# 待登记独立访客：(file_id, day, ip_hash)
_pending_visitors: set[tuple[int, str, str]] = set()
# 后台落库协程与落库锁按事件循环隔离（测试/多循环环境下互不干扰）
_flush_tasks: dict[int, asyncio.Task] = {}
_flush_locks: dict[int, asyncio.Lock] = {}


def _ip_hash(ip: str | None, day: str) -> str:
    """IP 摘要：加盐哈希后仅用于当天去重，不落库明文 IP。"""
    raw = f"{settings.JWT_SECRET}:{day}:{(ip or '').strip()}".encode()
    return hashlib.sha256(raw).hexdigest()


def _flush_lock() -> asyncio.Lock:
    lid = id(asyncio.get_running_loop())
    lock = _flush_locks.get(lid)
    if lock is None:
        lock = asyncio.Lock()
        _flush_locks[lid] = lock
    return lock


def _ensure_flusher() -> None:
    """确保当前事件循环里有一个后台落库协程在运行。"""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    lid = id(loop)
    task = _flush_tasks.get(lid)
    if task is None or task.done():
        _flush_tasks[lid] = loop.create_task(_flush_loop())


async def _flush_loop() -> None:
    try:
        while True:
            await asyncio.sleep(FLUSH_INTERVAL_SECONDS)
            await flush_pending()
    except asyncio.CancelledError:
        pass
    except Exception as e:  # noqa: BLE001 - 落库协程异常不应静默消失
        log.warning("访问统计落库协程异常退出：%s", e)


async def _insert_visitors(
    session: AsyncSession, visitors: set[tuple[int, str, str]]
) -> dict[tuple[int, str], int]:
    """批量登记独立访客（忽略重复），返回每个 (file_id, day) 本次新增的 UV 数。"""
    new_unique: dict[tuple[int, str], int] = {}
    if not visitors:
        return new_unique
    dialect = session.bind.dialect.name if session.bind is not None else "mysql"
    grouped: dict[tuple[int, str], set[str]] = {}
    for fid, day, ip_hash in visitors:
        grouped.setdefault((fid, day), set()).add(ip_hash)
    for (fid, day), hashes in grouped.items():
        rows = [{"id": gen_id(), "file_id": fid, "day": day, "ip_hash": h} for h in hashes]
        added = 0
        for i in range(0, len(rows), 500):
            chunk = rows[i:i + 500]
            if dialect == "sqlite":
                stmt = sqlite_insert(AccessVisitorDaily).values(chunk).on_conflict_do_nothing(
                    index_elements=["file_id", "day", "ip_hash"]
                )
            else:
                stmt = mysql_insert(AccessVisitorDaily).values(chunk).prefix_with("IGNORE")
            res = await session.execute(stmt)
            added += max(0, int(res.rowcount or 0))
        if added:
            new_unique[(fid, day)] = added
    return new_unique


async def _upsert_daily(
    session: AsyncSession,
    file_id: int,
    day: str,
    views: int,
    nbytes: int,
    owner_id: int | None,
    unique_views: int,
) -> None:
    """原子累加日聚合：INSERT ... ON DUPLICATE KEY UPDATE / ON CONFLICT DO UPDATE。"""
    dialect = session.bind.dialect.name if session.bind is not None else "mysql"
    owner_val = int(owner_id or 0)
    owner_keep = case(
        (func.coalesce(AccessStatDaily.owner_id, 0) == 0, owner_val),
        else_=AccessStatDaily.owner_id,
    )
    values = dict(
        id=gen_id(),
        link_id=0,
        file_id=file_id,
        day=day,
        views=int(views or 0),
        unique_views=int(unique_views or 0),
        bytes_served=int(nbytes or 0),
        owner_id=owner_val,
    )
    if dialect == "sqlite":
        stmt = sqlite_insert(AccessStatDaily).values(**values)
        stmt = stmt.on_conflict_do_update(
            index_elements=["link_id", "file_id", "day"],
            set_={
                "views": AccessStatDaily.views + stmt.excluded.views,
                "unique_views": AccessStatDaily.unique_views + stmt.excluded.unique_views,
                "bytes_served": AccessStatDaily.bytes_served + stmt.excluded.bytes_served,
                "owner_id": owner_keep,
            },
        )
    else:
        stmt = mysql_insert(AccessStatDaily).values(**values)
        stmt = stmt.on_duplicate_key_update(
            views=AccessStatDaily.views + stmt.inserted.views,
            unique_views=AccessStatDaily.unique_views + stmt.inserted.unique_views,
            bytes_served=AccessStatDaily.bytes_served + stmt.inserted.bytes_served,
            owner_id=owner_keep,
        )
    await session.execute(stmt)


async def _write_batch(
    session: AsyncSession,
    stats: dict[tuple[int, str, int | None], list[int]],
    visitors: set[tuple[int, str, str]],
) -> None:
    new_unique = await _insert_visitors(session, visitors)
    for (fid, day, owner_id), (views, nbytes) in stats.items():
        await _upsert_daily(
            session, fid, day, views, nbytes, owner_id, new_unique.get((fid, day), 0)
        )


async def flush_pending(session: AsyncSession | None = None) -> None:
    """把内存缓冲的访问事件批量写入数据库（单事务，best-effort）。

    传入 session 时复用调用方会话（读取统计前调用可让结果立即包含刚发生的访问，
    也兼容 SQLite 单连接）；不传时使用独立会话（后台定时落库）。
    """
    if not _pending_stats and not _pending_visitors:
        return
    async with _flush_lock():
        if not _pending_stats and not _pending_visitors:
            return
        stats = dict(_pending_stats)
        visitors = set(_pending_visitors)
        _pending_stats.clear()
        _pending_visitors.clear()
    try:
        if session is not None:
            await _write_batch(session, stats, visitors)
            await session.commit()
        else:
            async with AsyncSessionLocal() as s:
                await _write_batch(s, stats, visitors)
                await s.commit()
    except Exception as e:  # noqa: BLE001 - 统计失败绝不影响文件访问
        log.warning(
            "批量写入访问统计失败 stats=%d visitors=%d error=%s",
            len(stats),
            len(visitors),
            e,
        )


async def record_access(
    file_id: int | None,
    nbytes: int,
    *,
    owner_id: int | None = None,
    ip: str | None = None,
) -> None:
    """记录一次成功访问（写入内存缓冲，由后台批量落库）。best-effort，失败只记日志。"""
    try:
        fid = int(file_id or 0)
        day = now_shanghai().strftime("%Y-%m-%d")
        key = (fid, day, owner_id)
        stat = _pending_stats.get(key)
        if stat is None:
            stat = [0, 0]
            _pending_stats[key] = stat
        stat[0] += 1
        stat[1] += int(nbytes or 0)
        if ip:
            _pending_visitors.add((fid, day, _ip_hash(ip, day)))
        if len(_pending_stats) + len(_pending_visitors) >= MAX_PENDING_ENTRIES:
            await flush_pending()
        else:
            _ensure_flusher()
    except Exception as e:  # 统计失败绝不影响文件访问
        log.warning("记录访问统计失败 file_id=%s error=%s", file_id, e)


def _owner_cond(owner_id: int | None):
    return [AccessStatDaily.owner_id == owner_id] if owner_id is not None else []


async def today_stats(session: AsyncSession, owner_id: int | None = None) -> dict:
    await flush_pending(session)
    day = now_shanghai().strftime("%Y-%m-%d")
    res = await session.execute(
        select(
            func.coalesce(func.sum(AccessStatDaily.views), 0),
            func.coalesce(func.sum(AccessStatDaily.unique_views), 0),
            func.coalesce(func.sum(AccessStatDaily.bytes_served), 0),
        ).where(AccessStatDaily.day == day, *_owner_cond(owner_id))
    )
    views, unique_views, nbytes = res.one()
    return {"views": int(views or 0), "unique_views": int(unique_views or 0), "bytes": int(nbytes or 0)}


async def total_stats(session: AsyncSession, owner_id: int | None = None) -> dict:
    """累计访问次数、独立访客与流量（全部历史）。"""
    await flush_pending(session)
    res = await session.execute(
        select(
            func.coalesce(func.sum(AccessStatDaily.views), 0),
            func.coalesce(func.sum(AccessStatDaily.unique_views), 0),
            func.coalesce(func.sum(AccessStatDaily.bytes_served), 0),
        ).where(*_owner_cond(owner_id))
    )
    views, unique_views, nbytes = res.one()
    return {"views": int(views or 0), "unique_views": int(unique_views or 0), "bytes": int(nbytes or 0)}


async def daily_stats(session: AsyncSession, days: int = 7, owner_id: int | None = None) -> list[dict]:
    """最近 days 天（含今天）按天聚合的访问次数、独立访客与流量。"""
    await flush_pending(session)
    days = max(1, min(int(days or 7), 90))
    today = now_shanghai().date()
    # 查询窗口需完整覆盖结果列表的 days 天（今天往前 days-1 天），否则最早几天会恒为 0
    start = (today - timedelta(days=days - 1)).strftime("%Y-%m-%d")
    stmt = (
        select(
            AccessStatDaily.day,
            func.coalesce(func.sum(AccessStatDaily.views), 0),
            func.coalesce(func.sum(AccessStatDaily.unique_views), 0),
            func.coalesce(func.sum(AccessStatDaily.bytes_served), 0),
        )
        .where(AccessStatDaily.day >= start, *_owner_cond(owner_id))
        .group_by(AccessStatDaily.day)
    )
    rows = {
        d: (int(v or 0), int(u or 0), int(b or 0))
        for d, v, u, b in (await session.execute(stmt)).all()
    }
    result = []
    for i in range(days):
        d = (today - timedelta(days=days - 1 - i)).strftime("%Y-%m-%d")
        views, unique_views, nbytes = rows.get(d, (0, 0, 0))
        result.append({"day": d, "views": views, "unique_views": unique_views, "bytes": nbytes})
    return result
