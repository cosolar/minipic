"""基于数据库的轻量分布式锁：多实例部署时保证后台巡检等单例任务互斥执行。

实现：`distributed_locks` 表以 name 为主键，抢占时尝试插入唯一行（owner 令牌 +
过期时间）；主键冲突说明其他实例持有锁。过期锁可被删除后重新抢占。
"""
import secrets
from contextlib import asynccontextmanager
from datetime import timedelta

from sqlalchemy import delete as sa_delete
from sqlalchemy.exc import IntegrityError

from app.db.base import AsyncSessionLocal
from app.db.models import DistributedLock
from app.utils.log import get_logger
from app.utils.time import now_shanghai

log = get_logger("lock")


async def try_acquire(name: str, ttl_seconds: int = 60) -> str | None:
    """尝试获取锁，成功返回 owner 令牌，失败返回 None。"""
    owner = secrets.token_hex(12)
    now = now_shanghai()
    async with AsyncSessionLocal() as session:
        # 先清理已过期的同名锁
        await session.execute(
            sa_delete(DistributedLock).where(
                DistributedLock.name == name, DistributedLock.expires_at < now
            )
        )
        session.add(
            DistributedLock(
                name=name[:128],
                owner=owner,
                expires_at=now + timedelta(seconds=max(5, int(ttl_seconds))),
                updated_at=now,
            )
        )
        try:
            await session.commit()
            return owner
        except IntegrityError:
            await session.rollback()
            return None


async def release(name: str, owner: str) -> None:
    """释放自己持有的锁（owner 不匹配则忽略）。"""
    async with AsyncSessionLocal() as session:
        await session.execute(
            sa_delete(DistributedLock).where(
                DistributedLock.name == name[:128], DistributedLock.owner == owner
            )
        )
        await session.commit()


@asynccontextmanager
async def distributed_lock(name: str, ttl_seconds: int = 120):
    """上下文管理器：yield 是否成功获取锁；仅持有者退出时释放。"""
    token = await try_acquire(name, ttl_seconds)
    try:
        yield token is not None
    finally:
        if token:
            await release(name, token)
