"""极简 cron 表达式支持：5 段标准格式「分 时 日 月 周」。

    分(0-59) 时(0-23) 日(1-31) 月(1-12) 周(0-7，0 和 7 均为周日)

仅实现定时同步所需的分钟级周期触发，不引入 APScheduler 等调度框架：
自实现可统一走上海时间（与库内 datetime 语义一致，避免 UTC/本地混用导致
触发时刻偏移），也省掉一条运行时依赖。

语法支持：
    *       任意值
    */n     每 n 个单位
    a-b     区间
    a,b,c   枚举
    1-5/2   区间 + 步长

「日」与「周」同时受限时取并集（Vixie cron 语义）：
`0 3 1 * 1` 表示每月 1 日 **或** 每周一的 03:00，而非二者交集。
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import NamedTuple

__all__ = ["validate", "next_after", "describe"]

# 各字段名称与取值范围，顺序即 cron 表达式的段序
_FIELD_SPECS: tuple[tuple[str, int, int], ...] = (
    ("分钟", 0, 59),
    ("小时", 0, 23),
    ("日", 1, 31),
    ("月", 1, 12),
    ("周", 0, 7),
)

# 最长向后搜索 2 年：足以覆盖 2 月 29 日等闰日边界，
# 同时避免表达式永不可满足时陷入死循环（如 `0 0 30 2 *`）。
_MAX_SCAN_DAYS = 366 * 2

_WEEKDAY_NAMES = ("日", "一", "二", "三", "四", "五", "六")


class _Field(NamedTuple):
    values: frozenset[int]
    star: bool  # 该字段是否为 `*`，用于「日/周」并集判定


def _parse_field(text: str, low: int, high: int, name: str) -> _Field:
    """解析单个字段，返回取值集合；非法输入抛 ValueError。"""
    text = text.strip()
    if not text:
        raise ValueError(f"cron 字段「{name}」不能为空")

    values: set[int] = set()
    for part in text.split(","):
        part = part.strip()
        if not part:
            raise ValueError(f"cron 字段「{name}」含空片段")

        step = 1
        base = part
        if "/" in part:
            base, _, step_text = part.partition("/")
            base, step_text = base.strip(), step_text.strip()
            if not step_text.isdigit() or int(step_text) < 1:
                raise ValueError(f"cron 字段「{name}」步长非法：{step_text}")
            step = int(step_text)

        if base == "*":
            start, end = low, high
        elif "-" in base:
            lo_text, _, hi_text = base.partition("-")
            lo_text, hi_text = lo_text.strip(), hi_text.strip()
            if not (lo_text.isdigit() and hi_text.isdigit()):
                raise ValueError(f"cron 字段「{name}」范围非法：{base}")
            start, end = int(lo_text), int(hi_text)
        elif base.isdigit():
            start = end = int(base)
        else:
            raise ValueError(f"cron 字段「{name}」取值非法：{base}")

        if start < low or end > high or start > end:
            raise ValueError(
                f"cron 字段「{name}」超出取值范围 [{low},{high}]：{base}"
            )
        values.update(range(start, end + 1, step))

    if not values:
        raise ValueError(f"cron 字段「{name}」未匹配到任何取值")
    return _Field(frozenset(values), text == "*")


def _parse(expr: str) -> tuple[_Field, _Field, _Field, _Field, _Field]:
    parts = (expr or "").split()
    if len(parts) != 5:
        raise ValueError(
            "cron 表达式需为 5 段：「分 时 日 月 周」，例如每天 03:00 写作 0 3 * * *"
        )

    fields: list[_Field] = []
    for (name, low, high), text in zip(_FIELD_SPECS, parts):
        field = _parse_field(text, low, high, name)
        if name == "周":
            # 7 与 0 同为周日，统一归一到 0
            field = _Field(frozenset(v % 7 for v in field.values), field.star)
        fields.append(field)
    return fields[0], fields[1], fields[2], fields[3], fields[4]


def validate(expr: str) -> None:
    """校验 cron 表达式；非法时抛 ValueError（含具体字段与原因）。"""
    _parse(expr)


def _day_matches(dt: datetime, dom: _Field, dow: _Field) -> bool:
    """判定日期是否命中「日/周」字段。

    两者都是 `*` 时恒命中；只有其一受限时取该字段；
    两者都受限时取并集（Vixie cron 标准语义）。
    """
    if dom.star and dow.star:
        return True
    dom_hit = dt.day in dom.values
    # Python weekday(): 周一=0 … 周日=6；cron 周：周日=0 … 周六=6
    dow_hit = (dt.weekday() + 1) % 7 in dow.values
    if dom.star:
        return dow_hit
    if dow.star:
        return dom_hit
    return dom_hit or dow_hit


def _next_at_least(values: tuple[int, ...], current: int) -> int | None:
    """返回集合中 >= current 的最小值；没有则返回 None（需进位到下一周期）。"""
    for v in values:
        if v >= current:
            return v
    return None


def next_after(expr: str, after: datetime) -> datetime:
    """返回表达式在 after（不含）之后的下一个触发时刻，分钟精度。

    采用「月 → 日 → 时 → 分」逐级快进，而非逐分钟穷举，
    即便搜索跨度长达一年也只需数百次迭代。
    """
    minute_f, hour_f, dom_f, month_f, dow_f = _parse(expr)
    minute_sorted = tuple(sorted(minute_f.values))
    hour_sorted = tuple(sorted(hour_f.values))

    # 秒/微秒归零后前进一分钟，保证结果严格晚于 after
    cur = after.replace(second=0, microsecond=0) + timedelta(minutes=1)

    for _ in range(_MAX_SCAN_DAYS):
        if cur.month not in month_f.values:
            # 跳到下个月 1 日 00:00（当前日期加 32 天必然跨月，再归一到 1 号）
            cur = (cur.replace(day=1, hour=0, minute=0) + timedelta(days=32)).replace(day=1)
            continue
        if not _day_matches(cur, dom_f, dow_f):
            cur = (cur + timedelta(days=1)).replace(hour=0, minute=0)
            continue
        if cur.hour not in hour_f.values:
            nxt = _next_at_least(hour_sorted, cur.hour + 1)
            cur = (
                cur.replace(hour=nxt, minute=0)
                if nxt is not None
                else (cur + timedelta(days=1)).replace(hour=0, minute=0)
            )
            continue
        if cur.minute not in minute_f.values:
            nxt = _next_at_least(minute_sorted, cur.minute + 1)
            cur = (
                cur.replace(minute=nxt)
                if nxt is not None
                else (cur + timedelta(hours=1)).replace(minute=0)
            )
            continue
        return cur

    raise ValueError(f"cron 表达式在两年内没有可触发的时刻：{expr}")


def _fmt_time(minute: int, hour: int) -> str:
    return f"{hour:02d}:{minute:02d}"


def describe(expr: str) -> str:
    """把 cron 表达式翻译成中文简述；无法识别时原样返回表达式。

    放在服务端统一实现，避免前后端各写一套解析导致理解不一致。
    """
    try:
        minute_f, hour_f, dom_f, month_f, dow_f = _parse(expr)
    except ValueError:
        return expr

    minute_sorted = sorted(minute_f.values)
    hour_sorted = sorted(hour_f.values)

    # 每 n 分钟（小时不限，且分钟是等差序列）
    if hour_f.star and dom_f.star and month_f.star and dow_f.star:
        span = minute_sorted
        if len(span) > 1:
            step = span[1] - span[0]
            if all(b - a == step for a, b in zip(span, span[1:])):
                return f"每 {step} 分钟"

    # 固定某分钟、小时不限 → 每小时的第 M 分
    if (
        len(minute_sorted) == 1
        and hour_f.star
        and dom_f.star
        and month_f.star
        and dow_f.star
    ):
        m = minute_sorted[0]
        return "每小时整点" if m == 0 else f"每小时第 {m} 分"

    if len(minute_sorted) != 1 or len(hour_sorted) != 1:
        return expr
    minute, hour = minute_sorted[0], hour_sorted[0]
    clock = _fmt_time(minute, hour)

    # 每周（日/月不限，周受限）
    if dom_f.star and month_f.star and not dow_f.star:
        days = "、".join(f"周{_WEEKDAY_NAMES[d]}" for d in sorted(dow_f.values))
        return f"每{days} {clock}"

    # 每月（周不限、日受限、月不限）
    if not dom_f.star and month_f.star and dow_f.star:
        days = "、".join(str(d) for d in sorted(dom_f.values))
        return f"每月{days}日 {clock}"

    # 每年（月受限，日与周不限 → 该月每天）
    if not month_f.star and dom_f.star and dow_f.star:
        months = "、".join(str(m) for m in sorted(month_f.values))
        return f"每年{months}月每天 {clock}"

    # 每年（月与日同时受限）
    if not month_f.star and not dom_f.star and dow_f.star:
        months = "、".join(str(m) for m in sorted(month_f.values))
        days = "、".join(str(d) for d in sorted(dom_f.values))
        return f"每年{months}月{days}日 {clock}"

    # 每天
    if dom_f.star and month_f.star and dow_f.star:
        return f"每天 {clock}"

    return expr
