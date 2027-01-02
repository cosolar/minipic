from datetime import datetime

import arrow

# 上海时区（Asia/Shanghai，跟随官方时区数据库）
SHANGHAI_TZ = "Asia/Shanghai"


def now_shanghai() -> datetime:
    """返回上海本地时间（naive，无时区信息），用于入库存储。

    MySQL DATETIME 不携带时区，统一以上海本地时刻的墙钟值入库，
    避免连接会话时区导致 UTC / 上海时间混用、显示错乱。
    """
    return arrow.now(SHANGHAI_TZ).naive


def to_shanghai(dt: datetime | None) -> datetime | None:
    """将 datetime 转为上海本地墙钟（naive）。

    - None 原样返回
    - 带时区（如 RustFS 返回的 UTC LastModified）：转为上海后去掉时区
    - 已为 naive：原样返回（视为已是上海本地时间）
    """
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt
    return arrow.get(dt).to(SHANGHAI_TZ).naive
