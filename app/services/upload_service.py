"""上传核心逻辑：桶校验、内容去重（秒传）、写入存储与元数据。

被内部上传接口（/api/files/upload）与开放上传 API（/openapi/minipic/upload）共用，
保证两条入口的去重语义、错误处理与清理逻辑完全一致。
"""
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients import rustfs
from app.db.base import AsyncSessionLocal
from app.db.models import RustfsMetaData
from app.services import bucket_service, file_service, storage_config
from app.utils.hash import md5_of_bytes
from app.utils.image import dimension_metadata, image_size
from app.utils.log import get_logger
from app.utils.mime import (
    ALLOWED_IMAGE_EXTS,
    ext_of,
    normalize_content_type,
)
from app.utils.url import build_output_url, get_ext, render_upload_path, validate_bucket_name

log = get_logger("upload")


def _require_configured(owner_id: int | None = None) -> None:
    """平台尚未配置对象存储时拒绝上传（由管理员在存储配置中统一设置）。"""
    cfg = storage_config.get_storage_config(owner_id)
    if not storage_config.is_storage_configured(cfg):
        raise HTTPException(
            status_code=503,
            detail="平台尚未配置对象存储，请联系管理员在「存储配置 → 存储连接」中完成 S3 存储配置",
        )


async def resolve_bucket(bucket: str | None, owner_id: int | None = None) -> str:
    """解析并校验上传目标存储桶：必须显式指定，不再回退默认桶；校验命名与存在性。

    多租户：桶的启用配置与存在性校验都在上传者自己的对象存储内进行。
    """
    _require_configured(owner_id)
    from app.utils.bucket import is_personal_bucket_name, normalize_bucket_alias

    raw_bucket = bucket
    bucket = normalize_bucket_alias(bucket)
    try:
        name = validate_bucket_name(bucket)
    except ValueError as e:
        log.warning("上传被拒：非法存储桶名 bucket=%r", raw_bucket)
        raise HTTPException(status_code=400, detail=str(e))
    # 本地配置显式停用的桶拒绝上传（多桶管理中的「允许上传」开关）
    async with AsyncSessionLocal() as session:
        if not await bucket_service.is_upload_enabled(session, name, owner_id=owner_id):
            log.warning("上传被拒：存储桶已停用 bucket=%s", name)
            raise HTTPException(status_code=400, detail=f"存储桶已禁用上传：{name}")
    # 校验桶在 RustFS 中真实存在（best-effort：列举失败则跳过，交由上传环节判定）
    try:
        buckets = await rustfs.list_buckets(owner_id=owner_id)
        names = {b.get("name") for b in buckets}
        if name not in names and is_personal_bucket_name(name):
            # 个人专属桶自愈：注册时若存储暂不可达导致未建成功，首次上传时自动补建
            try:
                await rustfs.create_bucket(name, owner_id=owner_id)
                names.add(name)
                log.info("上传前自动补建个人专属桶 bucket=%s", name)
            except HTTPException as e:
                if e.status_code == 409:
                    names.add(name)
                else:
                    raise
        if name not in names:
            log.warning("上传被拒：存储桶不存在 bucket=%s", name)
            raise HTTPException(status_code=400, detail=f"存储桶不存在：{name}")
    except HTTPException:
        raise
    except Exception as e:
        log.warning("校验存储桶存在性失败，跳过校验 bucket=%s error=%s", name, e)
    return name


async def resolve_default_bucket(owner_id: int | None = None) -> str:
    """开放 API 未显式指定桶时：优先使用该租户存储配置里的默认桶，否则取存储端第一个可用桶。"""
    _require_configured(owner_id)
    try:
        async with AsyncSessionLocal() as session:
            default = await bucket_service.get_default_name(session, owner_id=owner_id)
        if default:
            return default
    except Exception as e:
        log.warning("读取默认存储桶配置失败，回退存储端第一个桶：%s", e)
    try:
        buckets = await rustfs.list_buckets(owner_id=owner_id)
    except Exception as e:
        log.warning("获取默认存储桶失败：%s", e)
        raise HTTPException(status_code=503, detail="无法获取存储桶列表，请检查存储配置")
    names = [b.get("name") for b in buckets if b.get("name")]
    if not names:
        raise HTTPException(status_code=400, detail="存储中尚无可用存储桶，请先创建存储桶")
    return names[0]


async def store_upload(
    session: AsyncSession,
    *,
    data: bytes,
    filename: str | None,
    content_type: str | None,
    bucket: str,
    operator: str,
    owner_id: int | None = None,
) -> tuple[RustfsMetaData, bool]:
    """把已读入内存的文件写入存储并落元数据，返回 (记录, 是否命中重复)。

    - 内容去重：相同 md5 仅在同一归属用户、同一桶内复用已有记录（秒传）；
    - 配额：未命中重复时在写入对象前校验平台配额与个人配额，超限抛 413；
    - 查重→写入窗口用 (bucket, md5) 锁串行化，并发上传同一文件时只产生一份记录。
    """
    _require_configured(owner_id)
    md5 = md5_of_bytes(data)
    lock = await file_service.dedup_lock(bucket, md5)
    async with lock:
        existing = await file_service.get_by_md5(
            session, md5, bucket=bucket, owner_id=owner_id
        )
        if existing:
            log.info(
                "上传命中重复内容 operator=%s bucket=%s md5=%s reuse_id=%s",
                operator, bucket, md5, existing.id,
            )
            return existing, True

        # 只接受图片类文件：扩展名白名单校验，MIME 以扩展名为准（不信任客户端声明），
        # 避免上传 HTML / SVG 等可执行内容经公开直链同源回放造成存储型 XSS。
        ext = get_ext(filename, content_type)
        raw_ext = ext_of(filename) or ext
        if raw_ext not in ALLOWED_IMAGE_EXTS:
            raise HTTPException(
                status_code=415,
                detail=(
                    "不支持的文件类型，仅支持图片："
                    + ", ".join(sorted(ALLOWED_IMAGE_EXTS))
                ),
            )
        content_type = normalize_content_type(raw_ext, content_type, data)

        # 配额校验放在去重之后：命中秒传不新增字节，不应被配额拒绝
        await file_service.check_quota(session, len(data), owner_id=owner_id)

        object_key = render_upload_path(md5, ext, bucket=bucket, owner_id=owner_id)
        log.info(
            "上传开始 operator=%s bucket=%s object_key=%s size=%d type=%s",
            operator, bucket, object_key, len(data), content_type,
        )
        width, height = image_size(data, content_type)
        etag = await rustfs.upload_bytes(
            data, object_key, content_type, bucket=bucket, owner_id=owner_id,
            metadata=dimension_metadata(width, height) or None,
        )
        url = build_output_url(object_key, bucket, owner_id=owner_id)

        try:
            rec = await file_service.create(
                session,
                bucket=bucket,
                object_key=object_key,
                file_name=object_key.split("/")[-1],
                original_name=filename,
                ext=ext,
                md5=md5,
                etag=etag,
                size=len(data),
                content_type=content_type,
                width=width,
                height=height,
                url=url,
                owner_id=owner_id,
                status=1,
            )
        except Exception as e:
            # 落库失败：清理已上传的存储端孤儿对象，避免跨系统不一致
            try:
                await rustfs.delete_object(object_key, bucket=bucket, owner_id=owner_id)
            except Exception as cleanup_err:
                log.warning(
                    "上传落库失败且清理存储孤儿对象出错 object_key=%s error=%s",
                    object_key, cleanup_err,
                )
            log.error("上传落库失败 operator=%s object_key=%s error=%s", operator, object_key, e)
            raise HTTPException(status_code=500, detail=f"保存元数据失败：{e}")
        log.info(
            "上传完成 operator=%s bucket=%s object_key=%s id=%s etag=%s",
            operator, bucket, object_key, rec.id, etag,
        )
        return rec, False


def max_upload_bytes(owner_id: int | None = None) -> tuple[int, int]:
    """返回 (上限字节数, 上限 MB)，读取该租户自己的存储配置。"""
    mb = storage_config.get_storage_config(owner_id).max_upload_size_mb
    return mb * 1024 * 1024, mb
