"""HTTP 工具：单段 Range 头解析（供 /f、/v、下载等流式读取共用）。"""


def parse_range(header: str | None, size: int) -> tuple[str, tuple[int, int] | None]:
    """解析单段 Range 头。

    返回 (状态, (start, end))：
    - "none"：无 Range / 格式非法 / 多段，按整文件返回；
    - "ok"：有效范围（闭区间，已按 size 截断）；
    - "unsatisfiable"：范围越界，应返回 416。
    size<=0 时不计算范围，按整文件处理。
    """
    if not header or size <= 0:
        return "none", None
    value = header.strip()
    if not value.lower().startswith("bytes="):
        return "none", None
    specs = [p.strip() for p in value[6:].split(",") if p.strip()]
    if len(specs) != 1:  # 多段范围不支持，降级整文件
        return "none", None
    spec = specs[0]
    if "-" not in spec:
        return "none", None
    start_s, end_s = spec.split("-", 1)
    try:
        if start_s == "":
            # 后缀范围：最后 N 字节
            suffix = int(end_s)
            if suffix <= 0:
                return "unsatisfiable", None
            start = max(0, size - suffix)
            end = size - 1
        else:
            start = int(start_s)
            end = int(end_s) if end_s else size - 1
            if start < 0 or start >= size:
                return "unsatisfiable", None
            end = min(end, size - 1)
            if end < start:
                return "unsatisfiable", None
    except ValueError:
        return "none", None
    return "ok", (start, end)
