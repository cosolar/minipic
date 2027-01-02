from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, Field


# 雪花 ID 在 Python 中是 int，但 JS 的 Number 会丢失 >2^53 的精度，
# 故 API 一律以字符串返回；用 BeforeValidator 兼容 ORM 的 int 主键。
def _id_to_str(v):
    return str(v) if v is not None else None


class SyncLogOut(BaseModel):
    id: Annotated[str, BeforeValidator(_id_to_str)]
    sync_type: str = "rustfs"
    bucket: str = ""
    prefix: str = ""
    force: bool = False
    status: str = "running"  # running / success / failed
    task_id: Annotated[str | None, BeforeValidator(_id_to_str)] = None
    total: int = 0
    created: int = 0
    updated: int = 0
    skipped: int = 0
    error: str | None = None
    operator: str | None = None
    duration_ms: int | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None

    model_config = {"from_attributes": True}


class SyncLogQuery(BaseModel):
    page: int = 1
    page_size: int = 20
    status: str | None = None  # 可选过滤：running / success / failed


class PaginatedSyncLogs(BaseModel):
    items: list[SyncLogOut]
    total: int
    page: int
    page_size: int


# ----------------------------- 定时同步任务 ----------------------------- #


class SyncTaskIn(BaseModel):
    """新建定时任务。cron_expr 为 5 段标准表达式，服务端校验并推算下次执行时间。"""

    name: str = Field(min_length=1, max_length=64)
    bucket: str = Field(min_length=1, max_length=64)
    prefix: str = ""
    force: bool = False
    cron_expr: str = Field(min_length=1, max_length=64)
    enabled: bool = True


class SyncTaskUpdate(BaseModel):
    """更新定时任务：仅传需要变更的字段（None 表示不修改）。"""

    name: str | None = Field(default=None, min_length=1, max_length=64)
    bucket: str | None = Field(default=None, min_length=1, max_length=64)
    prefix: str | None = None
    force: bool | None = None
    cron_expr: str | None = Field(default=None, min_length=1, max_length=64)
    enabled: bool | None = None


class SyncTaskOut(BaseModel):
    id: Annotated[str, BeforeValidator(_id_to_str)]
    name: str
    bucket: str
    prefix: str = ""
    force: bool = False
    cron_expr: str
    cron_desc: str = ""  # 人类可读的周期描述（服务端统一生成）
    enabled: bool = True
    running: bool = False
    last_run_at: datetime | None = None
    next_run_at: datetime | None = None
    last_status: str | None = None  # success / failed
    last_message: str | None = None
    run_count: int = 0
    fail_count: int = 0
    created_by: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"from_attributes": True}


class SyncTaskQuery(BaseModel):
    page: int = 1
    page_size: int = 20
    enabled: bool | None = None  # 可选过滤：true 仅启用 / false 仅停用
    keyword: str | None = None  # 按任务名模糊搜索


class PaginatedSyncTasks(BaseModel):
    items: list[SyncTaskOut]
    total: int
    page: int
    page_size: int
