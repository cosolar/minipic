"""S3 兼容存储协议配置的运行时服务（平台统一配置）。

配置存于数据库 `storage_settings` 表（平台级单行，由管理员在「存储配置」页面维护），
进程内维护只读缓存 `_current`：S3 客户端、URL 生成等热路径同步读取；保存后立即
刷新缓存，无需重启服务。

平台不部署对象存储：管理员绑定一个 S3 兼容存储（RustFS / MinIO / AWS S3 /
阿里云 OSS 等）作为全平台共用存储，所有用户的图片对象都写入这里，元数据按
用户归属隔离。未配置存储时上传等依赖存储的操作返回 503 并引导管理员完成配置。

首次启动若库中无配置，会用 .env 中的 RUSTFS_* 作为初始化种子落库，保证老部署
升级后配置不丢失；之后一律以数据库配置为准。
"""
import asyncio
import time
from dataclasses import asdict, dataclass
from urllib.parse import urlparse

import aioboto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import UPLOAD_PATH_PLACEHOLDERS, _unknown_placeholders, settings
from app.db.base import AsyncSessionLocal
from app.db.models import StorageSetting
from app.utils.log import get_logger
from app.utils.time import now_shanghai

log = get_logger("storage-config")

# 支持的 S3 寻址方式：自建 RustFS/MinIO 用 path；云厂商通常也兼容 path
ADDRESSING_STYLES = ("path", "virtual")
ACL_OPTIONS = ("public-read", "private", "public-read-write", "authenticated-read")


@dataclass
class StorageConfig:
    protocol: str = "s3"
    endpoint_url: str = ""
    access_key_id: str = ""
    secret_access_key: str = ""
    region_name: str = "us-east-1"
    acl: str = "public-read"
    addressing_style: str = "path"
    output_url_pattern: str = ""
    upload_path_pattern: str = "{year}/{stamp}.{extName}"
    quota_gb: int = 100
    max_upload_size_mb: int = 100


# 未配置存储时的空配置：endpoint 为空 → S3 客户端抛 503 引导配置
_UNCONFIGURED = StorageConfig(quota_gb=0, max_upload_size_mb=100, output_url_pattern="")

# 进程内只读缓存：平台统一存储配置
_current: StorageConfig | None = None
_platform_owner_id: int | None = None
_loaded = False
_loaded_at: float = 0.0
_fallback: StorageConfig | None = None


def _from_env() -> StorageConfig:
    """从 .env / 环境变量构造初始配置（仅首次落库种子与启动前兜底）。"""
    return StorageConfig(
        protocol="s3",
        endpoint_url=settings.RUSTFS_ENDPOINT_URL,
        access_key_id=settings.RUSTFS_ACCESS_KEY_ID,
        secret_access_key=settings.RUSTFS_SECRET_ACCESS_KEY,
        region_name=settings.RUSTFS_REGION_NAME,
        acl=settings.RUSTFS_ACL,
        addressing_style="path",
        output_url_pattern=settings.RUSTFS_OUTPUT_URL_PATTERN,
        upload_path_pattern=settings.RUSTFS_UPLOAD_PATH_PATTERN,
        quota_gb=settings.STORAGE_QUOTA_GB,
        max_upload_size_mb=settings.MAX_UPLOAD_SIZE_MB,
    )


def _from_row(row: StorageSetting) -> StorageConfig:
    return StorageConfig(
        protocol=row.protocol or "s3",
        endpoint_url=row.endpoint_url or "",
        access_key_id=row.access_key_id or "",
        secret_access_key=row.secret_access_key or "",
        region_name=row.region_name or "us-east-1",
        acl=row.acl or "public-read",
        addressing_style=row.addressing_style or "path",
        output_url_pattern=row.output_url_pattern or "",
        upload_path_pattern=row.upload_path_pattern or "{year}/{stamp}.{extName}",
        quota_gb=int(row.quota_gb if row.quota_gb is not None else 100),
        max_upload_size_mb=int(row.max_upload_size_mb or 100),
    )


def get_platform_owner_id() -> int | None:
    """平台管理员（最早创建的管理员）的用户 ID；启动加载后可用。"""
    return _platform_owner_id


def normalize_owner(owner_id: int | None) -> int | None:
    """owner_id 为空表示平台级作用域（归到平台管理员）。"""
    return owner_id if owner_id is not None else _platform_owner_id


def is_platform_scope(owner_id: int | None) -> bool:
    key = normalize_owner(owner_id)
    return key is None or key == _platform_owner_id


def get_storage_config(owner_id: int | None = None) -> StorageConfig:
    """读取平台统一生效的存储配置（同步，热路径调用）。

    所有用户共用管理员配置的同一个对象存储；owner_id 参数保留用于兼容
    既有调用签名，不再按租户区分配置。
    """
    global _fallback
    if not _loaded and _platform_owner_id is None:
        if _fallback is None:
            _fallback = _from_env()
        return _fallback
    return _current or _UNCONFIGURED


def validate_storage_config(cfg: StorageConfig) -> list[str]:
    """校验配置完整性，返回错误说明列表（空列表表示合法）。"""
    errors: list[str] = []

    endpoint = (cfg.endpoint_url or "").strip()
    if not endpoint:
        errors.append("Endpoint 地址不能为空")
    else:
        parsed = urlparse(endpoint)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            errors.append("Endpoint 地址必须是合法的 http(s):// 地址")

    if not (cfg.access_key_id or "").strip():
        errors.append("Access Key ID 不能为空")
    if not (cfg.secret_access_key or "").strip():
        errors.append("Secret Access Key 不能为空")

    if not (cfg.region_name or "").strip():
        errors.append("Region 不能为空")
    if cfg.addressing_style not in ADDRESSING_STYLES:
        errors.append("寻址方式仅支持 path 或 virtual")

    # 输出 URL 模板为选填项：留空则统一走 /proxy/plain/{桶名}/{key} 默认规则
    pattern = (cfg.output_url_pattern or "").strip()
    if pattern:
        if "{path}" not in pattern:
            errors.append("输出 URL 模板必须包含 {path} 占位符")
        else:
            try:
                pattern.format(RUSTFS_BUCKET_NAME="bucket", path="demo/key")
            except Exception:
                errors.append("输出 URL 模板格式非法")

    upload_pattern = (cfg.upload_path_pattern or "").strip()
    if not upload_pattern:
        errors.append("上传路径模板不能为空")
    else:
        unknown = _unknown_placeholders(upload_pattern)
        if unknown:
            errors.append(
                "上传路径模板包含未知占位符 {"
                + "},{".join(unknown)
                + "}，可用："
                + ", ".join("{" + p + "}" for p in UPLOAD_PATH_PLACEHOLDERS)
            )

    if int(cfg.quota_gb or 0) <= 0:
        errors.append("存储配额必须大于 0")
    if int(cfg.max_upload_size_mb or 0) <= 0:
        errors.append("单文件上传上限必须大于 0")

    return errors


def is_storage_configured(cfg: StorageConfig | None = None) -> bool:
    return not validate_storage_config(cfg or get_storage_config())


async def load_storage_configs() -> StorageConfig:
    """启动时加载平台存储配置；无配置时用 .env 初始化一条。"""
    global _current, _platform_owner_id, _loaded, _loaded_at
    from app.services import user_service

    async with AsyncSessionLocal() as session:
        admin_id = await user_service.platform_owner_id(session)
        _platform_owner_id = admin_id
        rows = list((await session.execute(select(StorageSetting).order_by(StorageSetting.id.asc()))).scalars().all())
        if not rows:
            seed = _from_env()
            row = StorageSetting(
                owner_id=admin_id,
                **asdict(seed),
                updated_by="env",
                updated_at=now_shanghai(),
            )
            session.add(row)
            await session.commit()
            rows = [row]
            log.info("已用 .env 配置初始化平台存储设置（后续请在存储配置页面维护）")
        elif admin_id is not None and rows[0].owner_id is None:
            # 老部署：历史单行配置归到平台管理员
            rows[0].owner_id = admin_id
            rows[0].updated_at = now_shanghai()
            await session.commit()
            log.info("历史存储配置已归属到平台管理员 owner_id=%s", admin_id)
        _current = _from_row(rows[0])
    _loaded = True
    _loaded_at = time.monotonic()
    return _current


async def refresh_if_stale() -> None:
    """多实例配置刷新：超过 CONFIG_CACHE_TTL_SECONDS 后从数据库重新加载。

    加锁单飞：TTL 过期瞬间只允许一个请求回源数据库，避免并发击穿。
    """
    global _current, _loaded_at
    if not _loaded:
        return
    ttl = float(getattr(settings, "CONFIG_CACHE_TTL_SECONDS", 5) or 0)
    if ttl <= 0 or time.monotonic() - _loaded_at < ttl:
        return
    lid = id(asyncio.get_running_loop())
    lock = _refresh_locks.get(lid)
    if lock is None:
        lock = asyncio.Lock()
        _refresh_locks[lid] = lock
    async with lock:
        if time.monotonic() - _loaded_at < ttl:
            return
        try:
            async with AsyncSessionLocal() as session:
                res = await session.execute(
                    select(StorageSetting).order_by(StorageSetting.id.asc()).limit(1)
                )
                row = res.scalars().first()
                if row is not None:
                    _current = _from_row(row)
            _loaded_at = time.monotonic()
        except Exception as e:
            log.debug("刷新存储配置缓存失败：%s", e)


_refresh_locks: dict[int, asyncio.Lock] = {}


async def get_storage_row(session: AsyncSession, owner_id: int | None = None) -> StorageSetting | None:
    res = await session.execute(select(StorageSetting).order_by(StorageSetting.id.asc()).limit(1))
    return res.scalars().first()


async def update_storage_config(
    session: AsyncSession,
    owner_id: int | None,
    cfg: StorageConfig,
    operator: str,
) -> StorageSetting:
    """保存平台存储配置到数据库并刷新缓存。调用前应已完成 validate_storage_config。"""
    global _current, _loaded_at
    row = await get_storage_row(session)
    if row is None:
        row = StorageSetting(owner_id=owner_id or _platform_owner_id)
        session.add(row)
    for key, value in asdict(cfg).items():
        setattr(row, key, value)
    row.updated_by = operator
    row.updated_at = now_shanghai()
    await session.commit()
    await session.refresh(row)
    _current = _from_row(row)
    _loaded_at = time.monotonic()
    log.info(
        "存储配置已更新 operator=%s endpoint=%s region=%s addressing=%s",
        operator, cfg.endpoint_url, cfg.region_name, cfg.addressing_style,
    )
    return row


async def test_storage_connection(cfg: StorageConfig) -> dict:
    """用给定配置尝试连接存储端并列出桶，返回 {ok, latency_ms, buckets, error}。"""
    s3_config = Config(
        s3={"addressing_style": cfg.addressing_style or "path"},
        connect_timeout=8,
        read_timeout=15,
        retries={"max_attempts": 1, "mode": "standard"},
    )
    session = aioboto3.Session()
    start = time.perf_counter()
    try:
        async with session.client(
            "s3",
            endpoint_url=cfg.endpoint_url.strip(),
            aws_access_key_id=cfg.access_key_id.strip(),
            aws_secret_access_key=cfg.secret_access_key,
            region_name=(cfg.region_name or "us-east-1").strip(),
            config=s3_config,
        ) as s3:
            resp = await s3.list_buckets()
    except ClientError as e:
        err = e.response.get("Error") or {}
        code = err.get("Code", "")
        message = err.get("Message", "") or str(e)
        log.warning("存储连接测试失败 endpoint=%s code=%s message=%s", cfg.endpoint_url, code, message)
        return {
            "ok": False,
            "latency_ms": int((time.perf_counter() - start) * 1000),
            "buckets": [],
            "error": f"{code}: {message}" if code else message,
        }
    except BotoCoreError as e:
        log.warning("存储连接测试失败 endpoint=%s error=%s", cfg.endpoint_url, e)
        return {
            "ok": False,
            "latency_ms": int((time.perf_counter() - start) * 1000),
            "buckets": [],
            "error": str(e),
        }
    except Exception as e:
        log.warning("存储连接测试异常 endpoint=%s error=%s", cfg.endpoint_url, e)
        return {
            "ok": False,
            "latency_ms": int((time.perf_counter() - start) * 1000),
            "buckets": [],
            "error": str(e),
        }
    buckets = [b.get("Name", "") for b in resp.get("Buckets", []) if b.get("Name")]
    return {
        "ok": True,
        "latency_ms": int((time.perf_counter() - start) * 1000),
        "buckets": buckets,
        "error": None,
    }
