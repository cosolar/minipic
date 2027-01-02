from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients import rustfs
from app.db.models import RustfsMetaData
from app.services import file_service
from app.utils.hash import md5_of_bytes
from app.utils.image import (
    dimension_metadata,
    dimensions_from_metadata,
    image_size,
    image_size_from_bytes,
)
from app.utils.log import get_logger
from app.utils.mime import normalize_content_type
from app.utils.url import build_output_url, get_ext

log = get_logger("s3")


def duplicate_error(
    rec: RustfsMetaData, detail: str = "file already exists"
) -> HTTPException:
    """「重复文件，报错不上传」的 409 错误，响应头携带已存在文件的信息。

    - X-MiniPic-Duplicate: true  标记重复
    - X-Object-Key / X-Object-URL / ETag：已存在文件的 key、访问 URL 与 ETag

    S3 客户端（如 halo-dev/plugin-s3）收到 409 即认为上传失败，
    不会创建新附件/新对象。
    """
    headers = {"X-MiniPic-Duplicate": "true"}
    if rec.url:
        headers["X-Object-URL"] = rec.url
    if rec.object_key:
        headers["X-Object-Key"] = rec.object_key
    if rec.etag:
        headers["ETag"] = f'"{rec.etag}"'
    return HTTPException(status_code=409, detail=detail, headers=headers)


def key_conflict_error(key: str) -> HTTPException:
    """目标 key 已存在但内容（MD5）不同：拒绝上传，绝不覆盖已有对象。"""
    return HTTPException(
        status_code=409,
        detail=f"object key already exists with different content: {key}",
        headers={"X-MiniPic-Key-Conflict": "true"},
    )


async def put_object(
    session: AsyncSession,
    bucket: str,
    key: str,
    body: bytes,
    content_type: str | None,
    owner_id: int,
) -> RustfsMetaData:
    """上传对象到平台统一对象存储并写入元数据（S3 网关路径）。

    owner_id 由网关按请求签名中的 Access Key 解析得到；普通用户写入自己的
    专属物理桶（u{雪花ID}），key 为纯对象路径（如 2026/xxx.png），桶名本身即
    完成物理隔离；元数据归属该用户，配额与去重均按该用户隔离。

    S3 语义硬性要求：PutObject 返回 200 后，请求的目标 key 下必须真实存在对象，
    客户端随即用同一 key 做 HeadObject / GetObject 必须命中（Halo、PicGo 等
    插件都是「上传 → 立即 Head 校验」的流程）。

    去重与冲突规则：
    - 目标 key 已存在且 MD5 不同 → 409 拒绝上传，不写入、不覆盖旧对象
      （回收站中的同名记录视为不占用，允许重新写入并恢复）
    - 目标 key 已存在且 MD5 相同 → 允许通过（直接复用已有对象返回 200；
      若记录在回收站则恢复为正常。底层存储开启合规保留锁时物理对象不可覆写，
      且同 MD5 内容完全一致，无需重写存储字节）
    - 内容（MD5）相同但 key 不同 → 409 去重报错，携带已存在文件信息（零写入）
    """
    md5 = md5_of_bytes(body)
    url = build_output_url(key, bucket, owner_id=owner_id)
    # MIME 以扩展名/魔数为准，不按客户端声明的 text/html 等类型入库
    content_type = normalize_content_type(get_ext(key, content_type), content_type, body)

    # 查重→写入窗口用 (owner, bucket, md5) 锁串行化：并发上传时第二个请求
    # 会等第一条记录落库后再判定冲突/覆盖，而不是各自全量传一份字节
    lock = await file_service.dedup_lock(f"{owner_id}:{bucket}", md5)
    async with lock:
        existing = await file_service.get_by_object_key(session, bucket, key, owner_id=owner_id)
        if existing and existing.md5 == md5 and (existing.etag or ""):
            # 同 key 同内容：允许通过，复用已有对象（回收站记录顺带恢复）
            if existing.status != 1:
                existing.status = 1
                existing.deleted_at = None
                existing.deleted_by = None
                await session.commit()
            log.info(
                "S3 上传同 key 同内容命中，直接成功 bucket=%s key=%s md5=%s id=%s",
                bucket, key, md5, existing.id,
            )
            return existing

        if existing and existing.status == 1 and existing.md5 != md5:
            log.info(
                "S3 上传拒绝（key 冲突且内容不同） bucket=%s key=%s old_md5=%s new_md5=%s",
                bucket, key, existing.md5, md5,
            )
            raise key_conflict_error(key)

        dup = await file_service.get_by_md5(session, md5, bucket=bucket, owner_id=owner_id)
        if dup and dup.object_key != key:
            # 重复文件报错不上传：不落库、不建对象，抛 409 并在响应头
            # 携带已存在文件的信息（URL/Key/ETag），调用方可定位到已有文件
            log.info(
                "S3 重复文件报错不上传 bucket=%s key=%s real=%s md5=%s",
                bucket, key, dup.object_key, md5,
            )
            raise duplicate_error(dup, detail=f"file already exists: {dup.object_key}")

        # 配额校验：新增对象按全额校验；覆盖同 key 仅对增量校验
        delta = len(body) - (existing.size if existing else 0)
        if delta > 0:
            await file_service.check_quota(session, delta, owner_id=owner_id)

        width, height = image_size(body, content_type)
        etag = await rustfs.upload_bytes(
            body, key, content_type, bucket=bucket, owner_id=owner_id,
            metadata=dimension_metadata(width, height) or None,
        )

        fields = dict(
            bucket=bucket,
            object_key=key,
            file_name=key.split("/")[-1],
            ext=get_ext(key, content_type),
            md5=md5,
            etag=etag,
            size=len(body),
            content_type=content_type,
            width=width,
            height=height,
            url=url,
            status=1,
            deleted_at=None,
            deleted_by=None,
        )

        if existing:
            return await file_service.overwrite_fields(session, existing, **fields)

        try:
            return await file_service.create(session, owner_id=owner_id, **fields)
        except Exception:
            # 落库失败：清理已上传的 RustFS 孤儿对象，避免跨系统不一致
            try:
                await rustfs.delete_object(key, bucket=bucket, owner_id=owner_id)
            except Exception as cleanup_err:
                log.warning("S3 上传落库失败且清理 RustFS 孤儿对象出错 key=%s error=%s", key, cleanup_err)
            raise


async def copy_object(
    session: AsyncSession,
    bucket: str,
    src_rec: RustfsMetaData,
    dst_key: str,
    owner_id: int,
) -> tuple[RustfsMetaData, bool]:
    """同桶服务端拷贝：为 CopyObject 在目标 key 生成独立元数据记录。

    返回 (记录, 是否命中已存在的同内容记录)。目标 key 已有不同内容记录时抛 409，
    与 PutObject 的 key 冲突语义保持一致；配额按新增字节数校验。
    """
    existing = await file_service.get_by_object_key(session, bucket, dst_key, owner_id=owner_id)
    if existing and existing.md5 and src_rec.md5 and existing.md5 != src_rec.md5:
        raise key_conflict_error(dst_key)
    if existing and existing.status == 1 and existing.md5 == src_rec.md5:
        return existing, True

    delta = int(src_rec.size or 0) - (int(existing.size or 0) if existing else 0)
    if delta > 0:
        await file_service.check_quota(session, delta, owner_id=owner_id)

    etag = await rustfs.copy_object(
        src_rec.object_key, dst_key, bucket=bucket,
        content_type=src_rec.content_type, owner_id=owner_id,
    )
    fields = dict(
        bucket=bucket,
        object_key=dst_key,
        file_name=dst_key.split("/")[-1],
        ext=get_ext(dst_key, src_rec.content_type),
        md5=src_rec.md5,
        etag=etag,
        size=int(src_rec.size or 0),
        content_type=src_rec.content_type,
        width=src_rec.width,
        height=src_rec.height,
        url=build_output_url(dst_key, bucket, owner_id=owner_id),
        status=1,
        deleted_at=None,
        deleted_by=None,
    )
    if existing:
        return await file_service.overwrite_fields(session, existing, **fields), False
    try:
        return await file_service.create(session, owner_id=owner_id, **fields), False
    except Exception:
        try:
            await rustfs.delete_object(dst_key, bucket=bucket, owner_id=owner_id)
        except Exception as cleanup_err:
            log.warning(
                "S3 拷贝落库失败且清理孤儿对象出错 key=%s error=%s", dst_key, cleanup_err
            )
        raise


async def dedup_check(
    session: AsyncSession, bucket: str, key: str, content_md5: str | None, owner_id: int
) -> RustfsMetaData | None:
    """多分片上传完成前的跨 key 内容去重判定。

    返回「其他 key 上的相同内容记录」（调用方应清理分片并抛 409），无则返回 None。
    同 key 场景由调用方单独判定：MD5 不同抛 key 冲突 409，MD5 相同则正常合并覆盖。
    """
    if not content_md5:
        log.info("S3 多分片去重：无法还原整体 MD5，跳过去重 bucket=%s key=%s", bucket, key)
        return None
    # 同 key 且 MD5 相同：返回该记录本身，调用方走「直接复用成功」分支（不写存储端）
    existing = await file_service.get_by_object_key(session, bucket, key, owner_id=owner_id)
    if existing and existing.md5 == content_md5 and (existing.etag or ""):
        return existing
    dup = await file_service.get_by_md5(session, content_md5, bucket=bucket, owner_id=owner_id)
    if dup:
        log.info(
            "S3 多分片去重：命中其他 key 的相同内容 bucket=%s key=%s md5=%s dup_key=%s id=%s",
            bucket, key, content_md5, dup.object_key, dup.id,
        )
    else:
        log.info(
            "S3 多分片去重：未命中跨 key 重复 bucket=%s key=%s md5=%s",
            bucket, key, content_md5,
        )
    return dup if (dup and (dup.etag or "")) else None


async def finalize_multipart(
    session: AsyncSession, bucket: str, key: str,
    content_type: str | None = None, content_md5: str | None = None,
    *, owner_id: int, head_bytes: bytes | None = None,
) -> RustfsMetaData | None:
    """多分片上传合并完成后补写元数据（best-effort）。

    content_type 为 CreateMultipartUpload 时客户端声明的真实类型：存储端可能
    没把它落到对象上（例如以 Complete 请求的类型为准，那是 XML 请求体的
    application/xml），这里校验并在不匹配时用服务端自拷贝 REPLACE 修正。

    图片宽高优先读对象元数据，其次用网关内存里暂存的分片头部 head_bytes 解析，
    全程不下载对象字节；解析出宽高后 best-effort 自拷贝写入对象元数据，失败（如
    桶开启合规保留锁）只告警，不影响 width/height 正常落库与上传返回成功。

    若能在 Complete 前还原出整体内容 MD5（content_md5 非空），则回填到
    md5 字段，使该记录重新参与内容去重；算不出 MD5（分片未到齐/多实例
    缓存不在本节点）时 md5 留空——去重只是省流量，不影响上传成功与可访问性。
    落库失败只告警：对象已在 RustFS 真实存在，不能因此让客户端重试。
    """
    try:
        head = await rustfs.head_object(key, bucket=bucket, owner_id=owner_id)
    except Exception as e:
        log.warning("多分片合并后读取元信息失败，跳过落库 bucket=%s key=%s error=%s", bucket, key, e)
        return None

    # 统一按扩展名归一化对象类型，避免客户端在 Create 阶段声明 text/html 等类型被原样入库
    content_type = normalize_content_type(
        get_ext(key, content_type), content_type or head.get("ContentType")
    )

    obj_meta = dict(head.get("Metadata") or {})
    width, height = dimensions_from_metadata(obj_meta)
    if not (width and height) and head_bytes:
        width, height = image_size_from_bytes(head_bytes)
    dim_meta = dimension_metadata(width, height)

    # Content-Type 不一致或对象缺少宽高元数据 → 合并为一次服务端自拷贝 REPLACE；
    # 失败只告警，不影响落库（宽高与类型仍写入数据库记录）
    ctype_fix = bool(content_type and head.get("ContentType") != content_type)
    meta_missing = bool(dim_meta and not dimensions_from_metadata(obj_meta)[0])
    if ctype_fix or meta_missing:
        want_ctype = content_type or head.get("ContentType")
        try:
            await rustfs.copy_object(
                key, key, bucket=bucket, content_type=want_ctype,
                owner_id=owner_id, metadata=dim_meta or None,
            )
            if want_ctype:
                head["ContentType"] = want_ctype
            if dim_meta:
                head["Metadata"] = {**obj_meta, **dim_meta}
        except Exception as e:
            log.warning(
                "多分片合并后修正对象元数据失败 bucket=%s key=%s error=%s",
                bucket, key, e,
            )

    existing = await file_service.get_by_object_key(session, bucket, key, owner_id=owner_id)
    fields = dict(
        bucket=bucket,
        object_key=key,
        file_name=key.split("/")[-1],
        ext=get_ext(key, head.get("ContentType")),
        md5=content_md5,
        etag=str(head.get("ETag", "")).strip('"'),
        size=int(head.get("ContentLength", 0)),
        content_type=head.get("ContentType") or content_type,
        width=width,
        height=height,
        url=build_output_url(key, bucket, owner_id=owner_id),
    )
    try:
        if existing:
            return await file_service.overwrite_fields(session, existing, **fields, status=1)
        return await file_service.create(session, owner_id=owner_id, **fields)
    except Exception as e:
        log.warning("多分片上传落库失败 bucket=%s key=%s error=%s", bucket, key, e)
        return None
