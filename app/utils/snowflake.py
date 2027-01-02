import threading
import time

from app.config import settings

# 默认纪元：2024-01-01T00:00:00Z（毫秒）。仅用于压缩时间戳位数，可按需调整。
_EPOCH_MS = 1_704_067_200_000

_WORKER_BITS = 10
_SEQ_BITS = 12
_MAX_WORKER = (1 << _WORKER_BITS) - 1
_MAX_SEQ = (1 << _SEQ_BITS) - 1
_WORKER_SHIFT = _SEQ_BITS
_TS_SHIFT = _WORKER_BITS + _SEQ_BITS


class _SnowflakeGenerator:
    """标准 Snowflake 算法（线程安全）。

    位布局：41 位毫秒时间戳 | 10 位 worker_id | 12 位序列号。
    单进程内用锁保证序列号单调；跨进程/多实例部署需保证各节点 worker_id 不同。
    """

    def __init__(self, worker_id: int, epoch_ms: int = _EPOCH_MS):
        if not 0 <= worker_id <= _MAX_WORKER:
            raise ValueError(f"worker_id 必须在 0..{_MAX_WORKER} 之间")
        self._worker_id = worker_id
        self._epoch = epoch_ms
        self._lock = threading.Lock()
        self._last_ts = -1
        self._seq = 0

    def next_id(self) -> int:
        with self._lock:
            ts = self._now_ms()
            if ts < self._last_ts:
                # 时钟回拨：自旋等待追平上一时间戳
                ts = self._wait_until(self._last_ts)
            if ts == self._last_ts:
                self._seq = (self._seq + 1) & _MAX_SEQ
                if self._seq == 0:
                    # 当前毫秒序列号用尽，进入下一毫秒
                    ts = self._wait_until(self._last_ts)
            else:
                self._seq = 0
            self._last_ts = ts
            return (
                ((ts - self._epoch) << _TS_SHIFT)
                | (self._worker_id << _WORKER_SHIFT)
                | self._seq
            )

    @staticmethod
    def _now_ms() -> int:
        return int(time.time() * 1000)

    @staticmethod
    def _wait_until(last_ts: int) -> int:
        ts = _SnowflakeGenerator._now_ms()
        while ts <= last_ts:
            time.sleep(0.001)
            ts = _SnowflakeGenerator._now_ms()
        return ts


# 进程级单例：worker_id 取自配置。
_generator = _SnowflakeGenerator(settings.SNOWFLAKE_WORKER_ID)


def gen_id() -> int:
    """生成全局唯一的雪花 ID（Python int）。"""
    return _generator.next_id()
