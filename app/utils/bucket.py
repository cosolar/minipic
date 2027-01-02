"""用户专属桶命名与别名归一化（纯函数，无外部依赖）。

约定：
- 用户唯一 ID（users.id）使用雪花算法生成；
- 物理桶名规范形式为 `u{雪花ID}`（小写 u）。因为后端 RustFS/MinIO 严格执行 S3
  桶命名规则，大写 `U` 会被存储端以 InvalidBucketName 拒绝；
- 平台入口（上传、S3 网关、图片代理）同时接受用户书写的 `U{雪花ID}` 别名，
  通过 normalize_bucket_alias 统一归一化为小写 `u{雪花ID}` 物理桶名。
"""
import re

_ALIAS_RE = re.compile(r"^[Uu](\d+)$")
_PERSONAL_RE = re.compile(r"^u\d+$")


def personal_bucket_name(user_id: int | str) -> str:
    """生成用户专属桶的规范物理桶名：`u{雪花ID}`。"""
    uid = int(user_id)
    if uid <= 0:
        raise ValueError(f"invalid user_id: {user_id}")
    return f"u{uid}"


def normalize_bucket_alias(name: str | None) -> str:
    """把 `U{雪花ID}` 或 `u{雪花ID}` 统一归一化为小写物理桶名 `u{雪花ID}`；其他桶名原样返回。"""
    value = (name or "").strip()
    m = _ALIAS_RE.match(value)
    if m:
        return f"u{int(m.group(1))}"
    return value


def is_personal_bucket_name(name: str | None) -> bool:
    """是否为规范形式的个人专属桶名 `u{雪花ID}`。"""
    return bool(_PERSONAL_RE.match((name or "").strip()))


def personal_bucket_owner_id(name: str | None) -> int | None:
    """从个人专属桶名 `u{雪花ID}` 反推归属用户 ID；非个人桶返回 None。"""
    v = normalize_bucket_alias(name)
    if not is_personal_bucket_name(v):
        return None
    try:
        uid = int(v[1:])
    except ValueError:
        return None
    return uid if uid > 0 else None
