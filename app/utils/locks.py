"""按 key 复用的引用计数异步锁：用完自动从字典移除，避免键无限累积造成内存泄漏。

典型场景：按内容 MD5 / 文件 ID 串行化同一资源的并发操作。调用方通过
``get_refcounted_lock(store, key)`` 取得句柄后立刻 ``async with`` 使用；
最后一个持有者释放时自动从 store 删除该 key（下次重新创建即可）。
"""
import asyncio


class _Entry:
    __slots__ = ("lock", "refs")

    def __init__(self) -> None:
        self.lock = asyncio.Lock()
        self.refs = 0


class _LockHandle:
    __slots__ = ("_entry", "_store", "_key")

    def __init__(self, entry: _Entry, store: dict, key) -> None:
        self._entry = entry
        self._store = store
        self._key = key

    async def __aenter__(self) -> "_LockHandle":
        await self._entry.lock.acquire()
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        self._entry.lock.release()
        self._entry.refs -= 1
        if self._entry.refs <= 0 and self._store.get(self._key) is self._entry:
            self._store.pop(self._key, None)


def get_refcounted_lock(store: dict, key):
    """从 store 取得（或创建）key 对应的锁句柄，并增加一次引用计数。"""
    entry = store.get(key)
    if entry is None:
        entry = _Entry()
        store[key] = entry
    entry.refs += 1
    return _LockHandle(entry, store, key)
