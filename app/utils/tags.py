"""文件标签规范化工具：逗号/顿号/空白分隔，去重截断，统一为逗号分隔串。"""
MAX_TAGS = 20
MAX_TAG_LEN = 24


def normalize_tags(raw: str | None) -> str:
    if not raw:
        return ""
    text = str(raw).replace("，", ",").replace("、", ",").replace(";", ",").replace("；", ",")
    out: list[str] = []
    for part in text.split(","):
        tag = part.strip().strip("#")
        if not tag:
            continue
        tag = tag[:MAX_TAG_LEN]
        if tag not in out:
            out.append(tag)
        if len(out) >= MAX_TAGS:
            break
    return ",".join(out)


def split_tags(raw: str | None) -> list[str]:
    return [t for t in (raw or "").split(",") if t]
