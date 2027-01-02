import hashlib
import threading
import time
from dataclasses import dataclass
from functools import lru_cache

import aioboto3
from botocore.config import Config
from botocore.exceptions import ClientError
from fastapi import HTTPException

from app.services import storage_config
from app.utils.log import get_logger

log = get_logger("rustfs")

# 各 S3 兼容实现在「对象不存在」时返回的错误码不统一：
# AWS 用 NoSuchKey/NotFound，MinIO 用 NoSuchKey，RustFS 会把 HTTP 状态码
# 直接当作 Code 返回（"404"）。逐一识别，避免把「对象不存在」当成服务端故障。
_NOT_FOUND_CODES = {"404", "NoSuchKey", "NoSuchBucket", "NotFound"}


def _is_not_found(exc: Exception) -> bool:
    """判断 ClientError 是否为「对象或桶不存在」（HTTP 404）。"""
    if not isinstance(exc, ClientError):
        return False
    resp = exc.response or {}
    code = str((resp.get("Error") or {}).get("Code", ""))
    status = (resp.get("ResponseMetadata") or {}).get("HTTPStatusCode")
    return status == 404 or code in _NOT_FOUND_CODES

_session = aioboto3.Session()

# 自建 RustFS / MinIO 等 S3 兼容存储没有 *.bucket.endpoint 的泛域名解析，
# 必须强制 path-style 寻址（请求发到 https://endpoint/bucket/key），
# 否则 boto3 默认 virtual-hosted-style 会请求 https://bucket.endpoint/... 导致 DNS 失败 500。
#
# 显式设置超时：botocore 默认 connect_timeout=60s 且失败自动重试，
# 存储端不可达时单次调用可能挂几分钟才报错——定时同步任务就会被长时间占住，
# 用户点了「立即执行」只能干等。这里把建连超时压到 10s，让故障快速暴露。
@lru_cache(maxsize=4)
def _s3_config(addressing_style: str) -> Config:
    return Config(
        s3={"addressing_style": addressing_style},
        connect_timeout=10,
        read_timeout=120,
        retries={"max_attempts": 3, "mode": "standard"},
    )


def _client(owner_id: int | None = None):
    """使用平台统一的对象存储配置创建 S3 客户端（owner_id 仅为兼容调用签名保留）。

    平台尚未配置存储时直接返回 503，提示管理员前往「存储配置」完成配置。
    """
    cfg = storage_config.get_storage_config(owner_id)
    if not cfg.endpoint_url or not cfg.access_key_id or not cfg.secret_access_key:
        raise HTTPException(
            status_code=503,
            detail="存储服务尚未配置，请管理员先在「存储配置 → 存储连接」中完成 S3 存储配置",
        )
    return _session.client(
        "s3",
        endpoint_url=cfg.endpoint_url,
        aws_access_key_id=cfg.access_key_id,
        aws_secret_access_key=cfg.secret_access_key,
        region_name=cfg.region_name or "us-east-1",
        config=_s3_config(cfg.addressing_style or "path"),
    )


async def upload_bytes(
    data: bytes, object_key: str, content_type: str | None = None, acl: str | None = None,
    bucket: str | None = None, owner_id: int | None = None,
    metadata: dict[str, str] | None = None,
) -> str:
    """上传字节到该租户的对象存储，返回 ETag（去掉引号）。

    metadata 会作为 x-amz-meta-* 自定义元数据随 PutObject 一次写入，不产生额外请求。
    """
    acl = acl or storage_config.get_storage_config(owner_id).acl
    if not bucket:
        raise HTTPException(status_code=400, detail="请指定存储桶")
    extra: dict = {"ACL": acl}
    if content_type:
        extra["ContentType"] = content_type
    if metadata:
        extra["Metadata"] = {str(k): str(v) for k, v in metadata.items()}
    try:
        async with _client(owner_id) as s3:
            resp = await s3.put_object(
                Bucket=bucket, Key=object_key, Body=data, **extra
            )
            etag = str(resp.get("ETag") or "").strip('"')
            if not etag:
                head = await s3.head_object(Bucket=bucket, Key=object_key)
                etag = head["ETag"].strip('"')
    except Exception:
        log.exception("RustFS 上传失败 object_key=%s", object_key)
        raise
    log.debug("RustFS 上传成功 object_key=%s etag=%s", object_key, etag)
    return etag


async def delete_object(
    object_key: str, bucket: str | None = None, owner_id: int | None = None
) -> None:
    if not bucket:
        raise HTTPException(status_code=400, detail="请指定存储桶")
    async with _client(owner_id) as s3:
        await s3.delete_object(Bucket=bucket, Key=object_key)
    log.debug("RustFS 删除成功 object_key=%s", object_key)


async def head_object(
    object_key: str, bucket: str | None = None, owner_id: int | None = None
) -> dict:
    """读取对象元信息。

    对象/桶不存在 → 404（S3 客户端依赖该状态码判断存在性，绝不能冒泡成 500）；
    其余上游故障 → 502，便于网关层返回明确错误而不是内部异常堆栈。
    """
    if not bucket:
        raise HTTPException(status_code=400, detail="请指定存储桶")
    try:
        async with _client(owner_id) as s3:
            return await s3.head_object(Bucket=bucket, Key=object_key)
    except ClientError as e:
        if _is_not_found(e):
            log.info("RustFS 对象不存在 bucket=%s key=%s", bucket, object_key)
            raise HTTPException(status_code=404, detail="资源不存在")
        log.exception("RustFS head_object 失败 bucket=%s key=%s", bucket, object_key)
        raise HTTPException(status_code=502, detail=f"对象存储服务异常：{e}")


async def copy_object(
    src_key: str,
    dst_key: str,
    bucket: str | None = None,
    content_type: str | None = None,
    acl: str | None = None,
    owner_id: int | None = None,
    metadata: dict[str, str] | None = None,
) -> str:
    """服务端拷贝对象（同一桶内），返回新对象 ETag（去引号）。

    用于「秒传」：命中相同内容时不必重传字节，由存储端直接复制，
    从而在目标 key 下真实创建对象，保证后续 HeadObject/GetObject 命中。
    触发 REPLACE 时会合并源对象已有的自定义元数据，避免覆盖丢失 width/height 等。
    """
    if not bucket:
        raise HTTPException(status_code=400, detail="请指定存储桶")
    extra: dict = {"ACL": acl or storage_config.get_storage_config(owner_id).acl}
    if content_type:
        extra["ContentType"] = content_type
    if content_type or metadata:
        extra["MetadataDirective"] = "REPLACE"
    try:
        async with _client(owner_id) as s3:
            if extra.get("MetadataDirective") == "REPLACE":
                merged_meta: dict = {}
                try:
                    src_head = await s3.head_object(Bucket=bucket, Key=src_key)
                    merged_meta.update(src_head.get("Metadata") or {})
                except Exception:
                    pass
                merged_meta.update({str(k): str(v) for k, v in (metadata or {}).items()})
                if merged_meta:
                    extra["Metadata"] = merged_meta
            resp = await s3.copy_object(
                Bucket=bucket,
                Key=dst_key,
                CopySource={"Bucket": bucket, "Key": src_key},
                **extra,
            )
    except Exception:
        log.exception(
            "RustFS 服务端拷贝失败 bucket=%s from=%s to=%s", bucket, src_key, dst_key
        )
        raise
    result = resp.get("CopyObjectResult") or {}
    log.debug("RustFS 拷贝成功 bucket=%s from=%s to=%s", bucket, src_key, dst_key)
    return str(result.get("ETag", "")).strip('"')


def _raise_upstream(e: Exception, action: str, bucket: str, object_key: str) -> None:
    """把上游异常翻译成对外可理解的状态码。

    - 对象/分片上传不存在 → 404：客户端靠它判断状态，不能冒泡成 500
    - 其余上游故障 → 502：网关自身没错，错在存储端
    """
    if _is_not_found(e):
        log.info("RustFS %s 目标不存在 bucket=%s key=%s", action, bucket, object_key)
        raise HTTPException(status_code=404, detail="资源不存在")
    log.exception("RustFS %s 失败 bucket=%s key=%s", action, bucket, object_key)
    raise HTTPException(status_code=502, detail=f"对象存储服务异常：{e}")


# ------------------------- 多分片上传（multipart） ------------------------- #
# PicGo / MiniPic 等客户端默认走多分片流程：
#   POST ?uploads → CreateMultipartUpload
#   PUT  ?partNumber=N&uploadId=X → UploadPart（可并发）
#   POST ?uploadId=X → CompleteMultipartUpload
# 缺任一环节都会 405/404，导致「上传成功但文件不存在」。

# 多分片内容去重：完整对象的 MD5 只能在「所有分片字节到齐后」算出，
# 但分片是客户端逐片并发推来的，网关在 UploadPart 阶段就需要把每片字节
# 暂存下来，待 Complete 时按 PartNumber 顺序拼接还原整文件 MD5。
#
# 这里用进程内字典缓存（uploadId -> 分片缓冲），并做三层内存防护，
# 避免「客户端开传后崩溃/断网、既不 Complete 也不 Abort」导致内存泄漏：
#   * TTL：超过 _MULTIPART_TTL_SECONDS 未收尾的 uploadId 视为孤儿，
#     由 sweep_multipart_buffers 定期清理（同时 best-effort 中止存储端对应
#     上传，释放已传分片）；_buffer_part 顺带做一次廉价的内存侧清理。
#   * 单次上传上限：缓冲总量超过 MAX_UPLOAD_SIZE_MB 后停止缓冲该 uploadId，
#     去重降级为「只填回 md5 不秒传」，不影响上传本身。
#   * 全网关总字节上限：超过后新上传一律不缓冲（同上降级），
#     防止并发大文件分片上传把网关内存打爆。
#
# 注意：仅网关单实例/单进程生效；多实例部署时各节点只持有自己收到的分片，
# 无法跨节点还原，此时去重同样降级为「只填回 md5 不秒传」，属可接受降级。
_MULTIPART_TTL_SECONDS = 24 * 3600  # 分片缓存孤儿判定阈值（秒）
_MAX_MULTIPART_BUFFER_BYTES = 512 * 1024 * 1024  # 全网关分片缓存总字节上限
_MAX_LAZY_SWEEP_ENTRIES = 64  # 惰性清理触发阈值（缓存条目数）

_mp_lock = threading.Lock()
_multipart_buffers: dict[str, "_PartBuffer"] = {}
_total_buffered_bytes = 0


@dataclass
class _PartBuffer:
    """单次多分片上传的分片字节暂存（uploadId 粒度）。"""

    parts: dict[int, bytes]
    created_at: float
    bucket: str
    object_key: str
    total_bytes: int = 0
    accepting: bool = True  # False = 已超限，不再缓冲（去重降级）
    content_type: str | None = None  # CreateMultipartUpload 时的真实类型
    owner_id: int | None = None  # 发起上传的租户（网关为平台管理员）


def remember_multipart_meta(
    upload_id: str, bucket: str, object_key: str, content_type: str | None,
    owner_id: int | None = None,
) -> None:
    """CreateMultipartUpload 时记录上传元信息（含 Content-Type）。

    分片缓冲条目本在第一次 UploadPart 才创建，而 Complete 阶段需要 Create
    请求的 Content-Type——存储端可能以 Complete 请求的类型为准（XML 请求体
    即 application/xml），导致对象类型错误。这里提前建条目并记录类型。
    """
    with _mp_lock:
        entry = _multipart_buffers.get(upload_id)
        if entry is None:
            entry = _PartBuffer(
                parts={},
                created_at=time.time(),
                bucket=bucket,
                object_key=object_key,
                content_type=content_type,
                owner_id=owner_id,
                # 全局超限时仍保留条目（用于类型记录），但不接收分片（去重降级）
                accepting=_total_buffered_bytes < _MAX_MULTIPART_BUFFER_BYTES,
            )
            _multipart_buffers[upload_id] = entry
        else:
            if content_type:
                entry.content_type = content_type
            if owner_id is not None:
                entry.owner_id = owner_id


def get_multipart_content_type(upload_id: str) -> str | None:
    """读取 CreateMultipartUpload 时记录的 Content-Type（未记录则 None）。"""
    with _mp_lock:
        entry = _multipart_buffers.get(upload_id)
        return entry.content_type if entry else None


def multipart_matches(
    upload_id: str, bucket: str, object_key: str, owner_id: int | None = None
) -> bool:
    """校验 uploadId 是否属于当前用户的这个目标物理键，防止跨用户操作分片。

    进程内找不到记录时不拦截（如服务重启后由存储端自行判定）。
    """
    with _mp_lock:
        entry = _multipart_buffers.get(upload_id)
        if entry is None:
            return True
        return (
            entry.bucket == bucket
            and entry.object_key == object_key
            and (entry.owner_id is None or owner_id is None or entry.owner_id == owner_id)
        )


def _multipart_owner(upload_id: str, owner_id: int | None = None) -> int | None:
    """解析多分片上传所属租户：显式传入优先，其次取 Create 阶段记录的值。"""
    if owner_id is not None:
        return owner_id
    with _mp_lock:
        entry = _multipart_buffers.get(upload_id)
        return entry.owner_id if entry else None


def _drop_expired_locked(now: float) -> int:
    """删除超过 TTL 的孤儿缓存（仅内存侧，不触发存储端 abort）。"""
    global _total_buffered_bytes
    expired = [
        uid
        for uid, e in _multipart_buffers.items()
        if now - e.created_at > _MULTIPART_TTL_SECONDS
    ]
    for uid in expired:
        _total_buffered_bytes -= _multipart_buffers.pop(uid).total_bytes
    return len(expired)


def _buffer_part(
    upload_id: str, part_number: int, body: bytes, bucket: str, object_key: str,
    owner_id: int | None = None,
) -> None:
    """记录分片字节，供 Complete 阶段还原整文件 MD5。

    超限（全网关总字节 / 单次上传上限）时静默放弃缓冲：去重降级，
    绝不影响 UploadPart 本身成功。
    """
    global _total_buffered_bytes
    with _mp_lock:
        # 顺带廉价清理孤儿：条目多了才扫，避免热路径无谓开销
        if len(_multipart_buffers) >= _MAX_LAZY_SWEEP_ENTRIES:
            _drop_expired_locked(time.time())
        entry = _multipart_buffers.get(upload_id)
        if entry is None:
            if _total_buffered_bytes + len(body) > _MAX_MULTIPART_BUFFER_BYTES:
                return  # 全网关超限：本次上传不缓冲（去重降级）
            entry = _PartBuffer(
                parts={}, created_at=time.time(), bucket=bucket, object_key=object_key,
                owner_id=owner_id,
            )
            _multipart_buffers[upload_id] = entry
        if not entry.accepting:
            return
        limit = storage_config.get_storage_config(entry.owner_id).max_upload_size_mb * 1024 * 1024
        if entry.total_bytes + len(body) > limit:
            # 单次上传超过大小上限：放弃缓冲并释放已缓存字节
            entry.accepting = False
            _total_buffered_bytes -= entry.total_bytes
            entry.parts.clear()
            entry.total_bytes = 0
            return
        old = entry.parts.get(part_number)
        if old is not None:  # 客户端重试同分片：替换引用并回退字节计数
            _total_buffered_bytes -= len(old)
            entry.total_bytes -= len(old)
        entry.parts[part_number] = body
        entry.total_bytes += len(body)
        _total_buffered_bytes += len(body)


def peek_multipart_md5(upload_id: str) -> str | None:
    """按 PartNumber 升序拼接所有已收分片，返回整文件 MD5（十六进制）。

    分片未到齐（数量 < 最大 PartNumber，或出现空洞）、或该上传被超限
    降级未缓冲时返回 None，调用方不得据此误判去重。
    """
    with _mp_lock:
        entry = _multipart_buffers.get(upload_id)
        if not entry or not entry.accepting:
            return None
        parts = entry.parts
        if not parts:
            return None
        ordered = [parts[i] for i in sorted(parts) if i in parts]
        # 空洞检测：序号必须 1..N 连续
        if list(sorted(parts)) != list(range(1, len(parts) + 1)):
            return None
    h = hashlib.md5()
    for chunk in ordered:
        h.update(chunk)
    return h.hexdigest()


def peek_multipart_head(upload_id: str, max_bytes: int = 65536) -> bytes:
    """从内存分片缓冲读取文件前 max_bytes 字节（零网络请求）。

    按 PartNumber 从 1 开始连续拼接；未缓冲或第 1 片缺失时返回空字节。
    """
    with _mp_lock:
        entry = _multipart_buffers.get(upload_id)
        if not entry or not entry.accepting or 1 not in entry.parts:
            return b""
        parts = entry.parts
        buf = bytearray()
        idx = 1
        while idx in parts and len(buf) < max_bytes:
            chunk = parts[idx]
            remain = max_bytes - len(buf)
            buf.extend(chunk[:remain] if len(chunk) > remain else chunk)
            idx += 1
        return bytes(buf)


def discard_multipart(upload_id: str) -> None:
    """释放 uploadId 对应的分片缓存（合并完成/中止/超时调用）。"""
    global _total_buffered_bytes
    with _mp_lock:
        entry = _multipart_buffers.pop(upload_id, None)
        if entry:
            _total_buffered_bytes -= entry.total_bytes


async def sweep_multipart_buffers(
    max_age_seconds: int = _MULTIPART_TTL_SECONDS,
) -> int:
    """清理超时未收尾的孤儿分片缓存，并 best-effort 中止存储端对应上传。

    返回清理的 uploadId 数量。调用方（调度器循环）周期性调用；
    存储端 abort 失败只告警，不影响后续清理与上传流程。
    """
    global _total_buffered_bytes
    with _mp_lock:
        now = time.time()
        expired = [
            (uid, e)
            for uid, e in _multipart_buffers.items()
            if now - e.created_at > max_age_seconds
        ]
        for uid, e in expired:
            _multipart_buffers.pop(uid, None)
            _total_buffered_bytes -= e.total_bytes
    for uid, e in expired:
        try:
            await abort_multipart_upload(e.object_key, uid, bucket=e.bucket, owner_id=e.owner_id)
        except Exception as err:
            log.warning(
                "清理孤儿分片：存储端中止失败 upload_id=%s key=%s error=%s",
                uid, e.object_key, err,
            )
    if expired:
        log.info("已清理 %d 个超时未收尾的多分片上传", len(expired))
    return len(expired)


async def create_multipart_upload(
    object_key: str,
    bucket: str | None = None,
    content_type: str | None = None,
    acl: str | None = None,
    owner_id: int | None = None,
) -> str:
    """开启一次多分片上传，返回 UploadId。"""
    if not bucket:
        raise HTTPException(status_code=400, detail="请指定存储桶")
    extra: dict = {"ACL": acl or storage_config.get_storage_config(owner_id).acl}
    if content_type:
        extra["ContentType"] = content_type
    try:
        async with _client(owner_id) as s3:
            resp = await s3.create_multipart_upload(
                Bucket=bucket, Key=object_key, **extra
            )
    except Exception as e:
        _raise_upstream(e, "create_multipart_upload", bucket, object_key)
    log.debug("RustFS 开启多分片上传 bucket=%s key=%s", bucket, object_key)
    upload_id = resp["UploadId"]
    remember_multipart_meta(upload_id, bucket, object_key, content_type, owner_id=owner_id)
    return upload_id


async def upload_part(
    object_key: str,
    upload_id: str,
    part_number: int,
    body: bytes,
    bucket: str | None = None,
    owner_id: int | None = None,
) -> str:
    """上传单个分片，返回带引号的 ETag（客户端会原样回传给 Complete）。"""
    if not bucket:
        raise HTTPException(status_code=400, detail="请指定存储桶")
    owner = _multipart_owner(upload_id, owner_id)
    # 暂存分片字节用于内容去重（按 PartNumber 还原整文件 MD5）
    _buffer_part(upload_id, part_number, body, bucket, object_key, owner_id=owner)
    try:
        async with _client(owner) as s3:
            resp = await s3.upload_part(
                Bucket=bucket,
                Key=object_key,
                UploadId=upload_id,
                PartNumber=part_number,
                Body=body,
            )
    except Exception as e:
        _raise_upstream(e, "upload_part", bucket, object_key)
    return resp["ETag"]


async def list_parts(
    object_key: str, upload_id: str, bucket: str | None = None, owner_id: int | None = None
) -> list[dict]:
    """列举已上传的分片（[{"PartNumber": n, "ETag": "..."}]）。

    作为客户端上报分片清单的兜底：请求体为空或解析不出分片时，以存储端为准。
    """
    if not bucket:
        raise HTTPException(status_code=400, detail="请指定存储桶")
    parts: list[dict] = []
    owner = _multipart_owner(upload_id, owner_id)
    try:
        async with _client(owner) as s3:
            paginator = s3.get_paginator("list_parts")
            async for page in paginator.paginate(
                Bucket=bucket, Key=object_key, UploadId=upload_id
            ):
                for p in page.get("Parts", []):
                    parts.append(
                        {"PartNumber": p["PartNumber"], "ETag": p["ETag"]}
                    )
    except Exception as e:
        _raise_upstream(e, "list_parts", bucket, object_key)
    return parts


async def complete_multipart_upload(
    object_key: str,
    upload_id: str,
    parts: list[dict],
    bucket: str | None = None,
    owner_id: int | None = None,
) -> dict:
    """合并分片，返回 {"etag": 去引号, "location": 对象访问地址}。"""
    if not bucket:
        raise HTTPException(status_code=400, detail="请指定存储桶")
    if not parts:
        raise HTTPException(status_code=400, detail="没有待合并的分片")
    # 必须按 PartNumber 升序，否则存储端按序拼接出的内容与原始文件不符
    ordered = sorted(parts, key=lambda p: p["PartNumber"])
    owner = _multipart_owner(upload_id, owner_id)
    try:
        async with _client(owner) as s3:
            resp = await s3.complete_multipart_upload(
                Bucket=bucket,
                Key=object_key,
                UploadId=upload_id,
                MultipartUpload={"Parts": ordered},
            )
    except Exception as e:
        _raise_upstream(e, "complete_multipart_upload", bucket, object_key)
    log.debug("RustFS 合并分片完成 bucket=%s key=%s parts=%d", bucket, object_key, len(ordered))
    return {
        "etag": str(resp.get("ETag", "")).strip('"'),
        "location": resp.get("Location", ""),
    }


async def abort_multipart_upload(
    object_key: str, upload_id: str, bucket: str | None = None, owner_id: int | None = None
) -> None:
    """中止多分片上传，清理已上传的分片（否则存储端会一直保留并计费）。"""
    if not bucket:
        raise HTTPException(status_code=400, detail="请指定存储桶")
    owner = _multipart_owner(upload_id, owner_id)
    try:
        async with _client(owner) as s3:
            await s3.abort_multipart_upload(
                Bucket=bucket, Key=object_key, UploadId=upload_id
            )
    except Exception as e:
        _raise_upstream(e, "abort_multipart_upload", bucket, object_key)
    finally:
        # 中止即放弃本次上传，分片缓存不再需要
        discard_multipart(upload_id)
    log.debug("RustFS 已中止多分片上传 bucket=%s key=%s", bucket, object_key)


async def get_object(
    object_key: str, bucket: str | None = None, owner_id: int | None = None
) -> dict:
    if not bucket:
        raise HTTPException(status_code=400, detail="请指定存储桶")
    async with _client(owner_id) as s3:
        return await s3.get_object(Bucket=bucket, Key=object_key)


async def iter_object(
    object_key: str,
    bucket: str | None = None,
    byte_range: tuple[int, int] | None = None,
    owner_id: int | None = None,
):
    """异步迭代 RustFS 对象内容（用于流式下载 / 断点续传）。

    byte_range=(start, end) 为闭区间字节范围，透传为 S3 GetObject 的 Range 头，
    由存储端只返回所需片段，避免整对象拉取。
    """
    if not bucket:
        raise HTTPException(status_code=400, detail="请指定存储桶")
    kwargs: dict = {"Bucket": bucket, "Key": object_key}
    if byte_range is not None:
        start, end = byte_range
        kwargs["Range"] = f"bytes={start}-{end}"
    async with _client(owner_id) as s3:
        obj = await s3.get_object(**kwargs)
        async for chunk in obj["Body"]:
            yield chunk


async def iter_objects(
    bucket: str | None = None, prefix: str = "", page_size: int = 1000,
    owner_id: int | None = None,
):
    """流式列举桶内对象（异步生成器，按页 yield）。

    list_objects_v2 的 Contents 自带 Size/ETag/LastModified，无需逐个 head，适合全量同步/差异分析。
    网络层已分页（每页 page_size），调用方逐条消费，避免一次性把十万/百万级对象载入内存。

    用法：
        async for obj in rustfs.iter_objects(bucket, prefix):
            ...
    """
    if not bucket:
        raise HTTPException(status_code=400, detail="请指定存储桶")
    async with _client(owner_id) as s3:
        paginator = s3.get_paginator("list_objects_v2")
        async for page in paginator.paginate(
            Bucket=bucket, Prefix=prefix, PaginationConfig={"PageSize": page_size}
        ):
            for obj in page.get("Contents", []):
                yield {
                    "key": obj["Key"],
                    "size": obj.get("Size", 0),
                    "etag": obj.get("ETag", "").strip('"'),
                    "last_modified": obj.get("LastModified"),
                }


async def list_objects(
    bucket: str | None = None, prefix: str = "", max_keys: int = 1000,
    owner_id: int | None = None,
) -> list[dict]:
    """列举桶内全部对象，返回完整 [{key, size, etag, last_modified}] 列表。

    为兼容需要全量结果的调用（如差异比对 diff_with_rustfs），此处收集流式生成器返回完整列表。
    若仅需边拉边处理，请直接使用 iter_objects 以降低内存占用。
    """
    return [o async for o in iter_objects(bucket, prefix, page_size=max_keys, owner_id=owner_id)]


async def list_buckets(owner_id: int | None = None) -> list[dict]:
    """列出 RustFS 上的全部桶，返回 [{name, creation_date}]。

    以 RustFS 为权威来源获取真实桶信息（区别于本地元数据的聚合统计）。
    """
    async with _client(owner_id) as s3:
        resp = await s3.list_buckets()
    return [
        {"name": b["Name"], "creation_date": b.get("CreationDate")}
        for b in resp.get("Buckets", [])
    ]


async def create_bucket(name: str, owner_id: int | None = None) -> None:
    """在该租户的存储端创建桶（幂等：桶已存在时由调用方按已存在处理）。"""
    try:
        async with _client(owner_id) as s3:
            await s3.create_bucket(Bucket=name)
    except ClientError as e:
        resp = e.response or {}
        code = str((resp.get("Error") or {}).get("Code", ""))
        if code in ("BucketAlreadyOwnedByYou", "BucketAlreadyExists"):
            raise HTTPException(status_code=409, detail=f"存储桶已存在：{name}")
        _raise_upstream(e, "create_bucket", name, "")
    log.info("RustFS 创建存储桶成功 bucket=%s", name)
