import time
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, Depends, Form, HTTPException, Query, Request, UploadFile
from fastapi import File as UploadFileDep
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients import rustfs
from app.config import settings
from app.db.base import get_session
from app.db.models import RustfsMetaData, User
from app.routers.auth import get_current_user
from app.routers.settings import require_admin
from app.schemas.file import (
    BatchDeleteIn,
    CheckIn,
    FileOut,
    FileQuery,
    FileUpdate,
    PaginatedFiles,
    SyncRequest,
)
from app.schemas.variant import VariantOut
from app.services import (
    audit_service,
    file_service,
    file_sync_service,
    image_service,
    short_link_service,
    storage_config,
    sync_service,
    upload_service,
    user_bucket_service,
)
from app.utils.http import parse_range
from app.utils.ip import client_ip
from app.utils.log import get_logger
from app.utils.url import validate_bucket_name

log = get_logger("files")

router = APIRouter(prefix="/api/files", tags=["files"])



def _owner_scope(user: User) -> int | None:
    """管理员查看/管理全平台图片（None 表示不限归属）；普通用户仅限自己的数据。"""
    return None if user.role == "admin" else user.id


def _can_access(user: User, rec) -> bool:
    return user.role == "admin" or rec.owner_id == user.id


async def _get_accessible(session: AsyncSession, id: str, user: User, *, status: int | None = None):
    """取文件并校验归属；普通用户越权与不存在统一返回 404，避免泄露他人文件是否存在。"""
    try:
        fid = int(id)
    except (TypeError, ValueError):
        raise HTTPException(status_code=404, detail="文件不存在")
    rec = await file_service.get(session, fid)
    if not rec or not _can_access(user, rec):
        raise HTTPException(status_code=404, detail="文件不存在")
    if status is not None and rec.status != status:
        raise HTTPException(status_code=404, detail="文件不存在")
    return rec


# 上传分块大小（1MB）：用于流式读取并即时做大小校验
_UPLOAD_CHUNK_SIZE = 1024 * 1024


@router.post(
    "/upload",
    response_model=FileOut,
    dependencies=[Depends(get_current_user)],
    summary="新增：上传文件到 RustFS 并写元数据",
)
async def upload_file(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = UploadFileDep(...),
    bucket: str | None = Form(None),
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    # 先解析并校验桶权限（普通用户限本人专属桶，管理员全桶可用），再读取 body
    target_bucket = await user_bucket_service.resolve_upload_bucket(
        session, current_user, bucket, allow_default=False
    )

    max_bytes, max_upload_mb = upload_service.max_upload_bytes(owner_id=current_user.id)
    # 流式读取并即时计数：超过上限立刻中断，避免把超大文件完整读进内存（DoS）。
    # 注意 UploadFile.file 是 SpooledTemporaryFile，分块读取不会撑爆内存。
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(_UPLOAD_CHUNK_SIZE)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            log.warning(
                "上传被拒：文件超过大小上限 operator=%s size>%d limit=%dMB",
                current_user.username, max_bytes, max_upload_mb,
            )
            raise HTTPException(
                status_code=413,
                detail=f"文件过大，最大支持 {max_upload_mb}MB",
            )
        chunks.append(chunk)

    data = b"".join(chunks)
    if not data:
        raise HTTPException(status_code=400, detail="文件为空")

    rec, duplicate = await upload_service.store_upload(
        session,
        data=data,
        filename=file.filename,
        content_type=file.content_type,
        bucket=target_bucket,
        operator=current_user.username,
        owner_id=current_user.id,
    )
    out = FileOut.model_validate(rec)
    out.duplicate = duplicate
    await file_service.attach_owner_names(session, [out])
    audit_service.record_async(
        user_id=current_user.id,
        username=current_user.username,
        action="file.upload",
        target=str(rec.id),
        detail=f"bucket={target_bucket} key={rec.object_key} size={rec.size} duplicate={duplicate}",
        ip=client_ip(request),
    )
    # 图片上传成功后后台生成缩略图/压缩版，不阻塞上传响应
    if not duplicate and image_service.is_processable(rec):
        background_tasks.add_task(image_service.generate_variants, rec.id)
    return out


@router.post(
    "/check",
    summary="秒传预检：按 md5+bucket 查重，命中则客户端无需再传文件字节",
)
async def check_duplicate(
    payload: CheckIn,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """先查后传的「秒传」入口。

    前端用 spark-md5 在本地算好文件 MD5 后先调这里：目标桶内已存在相同
    内容时直接返回该记录（附 URL），上传流程立即结束，全程不传文件字节，
    也不产生重复存储；未命中则返回 exists=false，客户端照常走上传。
    """
    md5 = (payload.md5 or "").strip().lower()
    if len(md5) != 32:
        raise HTTPException(status_code=400, detail="无效的 MD5 值")
    name = await user_bucket_service.resolve_upload_bucket(
        session, current_user, payload.bucket, allow_default=False
    )
    validate_bucket_name(name)
    rec = await file_service.get_by_md5(session, md5, bucket=name, owner_id=current_user.id)
    if not rec:
        log.info("秒传预检未命中 operator=%s bucket=%s md5=%s", current_user.username, name, md5)
        return {"exists": False, "file": None}
    log.info(
        "秒传预检命中 operator=%s bucket=%s md5=%s reuse_id=%s",
        current_user.username, name, md5, rec.id,
    )
    out = FileOut.model_validate(rec)
    out.duplicate = True
    await file_service.attach_owner_names(session, [out])
    return {"exists": True, "file": out}


@router.get(
    "",
    response_model=PaginatedFiles,
    dependencies=[Depends(get_current_user)],
    summary="多条件分页查询文件",
)
async def list_files(
    request: Request,
    q: FileQuery = Depends(),
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    items, total = await file_service.list_files(session, q, owner_id=_owner_scope(current_user))
    links = await short_link_service.latest_by_files(session, [i.id for i in items])
    base = str(request.base_url).rstrip("/")

    def _with_short(i):
        out = FileOut.model_validate(i)
        lk = links.get(i.id)
        if lk:
            out.short_token = lk.token
            out.short_url = f"{base}/view/{lk.token}"
        return out

    outs = [_with_short(i) for i in items]
    await file_service.attach_owner_names(session, outs)
    return PaginatedFiles(
        items=outs,
        total=total,
        page=max(1, int(q.page or 1)),
        page_size=min(max(1, int(q.page_size or 20)), 200),
    )


@router.get(
    "/stats",
    dependencies=[Depends(get_current_user)],
    summary="文件总体统计：总大小、总数量、存储配额",
)
async def files_stats(
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    scope = _owner_scope(current_user)
    result = await file_service.stats(session, owner_id=scope)
    cfg = storage_config.get_storage_config(current_user.id)
    return {
        "code": 0,
        "message": "ok",
        **result,
        "quota_gb": cfg.quota_gb,
        # 平台可选的用户个人配额，前端用于展示个人额度
        "user_quota_gb": current_user.quota_gb,
        # 下发上传上限，前端不再硬编码，避免前后端限制不一致
        "max_upload_size_mb": cfg.max_upload_size_mb,
    }


@router.get(
    "/buckets",
    dependencies=[Depends(get_current_user)],
    summary="列出所有桶及其文件数量",
)
async def list_buckets_endpoint(
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    rows = await file_service.list_buckets(session, owner_id=_owner_scope(current_user))
    return {"code": 0, "message": "ok", "buckets": rows}


@router.get(
    "/tags",
    dependencies=[Depends(get_current_user)],
    summary="列出当前用户图库中已使用的标签及数量",
)
async def list_file_tags(
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    from app.utils.tags import split_tags

    cond = [
        RustfsMetaData.status == 1,
        ~RustfsMetaData.object_key.like("derived/%"),
        RustfsMetaData.tags.is_not(None),
        RustfsMetaData.tags != "",
    ]
    if current_user.role != "admin":
        cond.append(RustfsMetaData.owner_id == current_user.id)
    rows = (await session.execute(select(RustfsMetaData.tags).where(*cond))).scalars().all()
    counts: dict[str, int] = {}
    for raw in rows:
        for tag in split_tags(raw):
            counts[tag] = counts.get(tag, 0) + 1
    tags = [{"tag": t, "count": c} for t, c in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]
    return {"code": 0, "message": "ok", "tags": tags}


@router.get(
    "/diff",
    dependencies=[Depends(require_admin)],
    summary="差异分析：对比数据库与本人对象存储文件清单（仅管理员）",
)
async def diff_with_rustfs(
    bucket: str | None = None,
    prefix: str = "",
    session: AsyncSession = Depends(get_session),
    current: User = Depends(require_admin),
):
    if not bucket:
        raise HTTPException(status_code=400, detail="请指定存储桶")
    result = await file_sync_service.diff_with_rustfs(session, bucket, prefix, owner_id=current.id)
    return {"code": 0, "message": "ok", **result}


@router.post(
    "/diff/repair",
    summary="一键修复差异：导入新增对象、更新不一致、标记缺失、清理派生误入库记录（仅管理员）",
)
async def repair_diff_with_rustfs(
    bucket: str = Query(...),
    prefix: str = "",
    session: AsyncSession = Depends(get_session),
    current: User = Depends(require_admin),
):
    result = await file_sync_service.repair_diff(
        session, bucket, prefix, operator=current.username, owner_id=current.id
    )
    return {"code": 0, "message": "repaired", **result}


def _variant_out(file_id: str, row) -> VariantOut:
    return VariantOut(
        variant=row.variant,
        url=row.url,
        proxy_url=f"/v/{file_id}/{row.variant}",
        format=row.format,
        width=row.width,
        height=row.height,
        size=row.size or 0,
        status=row.status,
        error=row.error,
        updated_at=row.updated_at,
    )


@router.post(
    "/process-variants",
    dependencies=[Depends(require_admin)],
    summary="批量为缺少缩略图的图片补生成派生版本（全平台，单次最多 50 张，仅管理员）",
)
async def process_variants(
    limit: int = 20,
    session: AsyncSession = Depends(get_session),
    current: User = Depends(require_admin),
):
    ids = await image_service.backfill_missing(session, limit=limit, owner_id=_owner_scope(current))
    return {"code": 0, "processed": [str(i) for i in ids], "count": len(ids)}


@router.get(
    "/{id}/variants",
    response_model=list[VariantOut],
    dependencies=[Depends(get_current_user)],
    summary="查看文件已生成的派生版本（缩略图/压缩版）",
)
async def list_file_variants(
    id: str,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    rec = await _get_accessible(session, id, current_user)
    rows = await image_service.list_variants(session, rec.id)
    return [_variant_out(str(rec.id), r) for r in rows]


@router.post(
    "/{id}/variants",
    response_model=list[VariantOut],
    dependencies=[Depends(get_current_user)],
    summary="重新生成指定文件的派生版本",
)
async def regenerate_file_variants(
    id: str,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    rec = await _get_accessible(session, id, current_user, status=1)
    if not image_service.is_processable(rec):
        raise HTTPException(status_code=400, detail="该文件不是可处理的图片格式")
    rows = await image_service.generate_variants(rec.id)
    # generate_variants 使用独立 session 写入，这里按库中最新记录返回
    rows = await image_service.list_variants(session, rec.id)
    return [_variant_out(str(id), r) for r in rows]


@router.get(
    "/trash",
    summary="回收站列表（普通用户仅自己的文件，管理员可见全平台）",
)
async def list_trash_files(
    page: int = 1,
    page_size: int = 24,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    items, total = await file_service.list_trash(
        session, _owner_scope(current_user), page, page_size
    )
    return {
        "items": [FileOut.model_validate(i).model_dump(mode="json") for i in items],
        "total": total,
        "page": max(1, page),
        "page_size": min(max(1, page_size), 100),
        "retention_days": int(settings.RECYCLE_RETENTION_DAYS or 0),
    }


@router.post("/trash/empty", summary="清空回收站（彻底删除，不可恢复）")
async def empty_trash(
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    result = await file_service.empty_trash(
        session, _owner_scope(current_user), operator=current_user.username
    )
    return {"code": 0, "message": "emptied", **result}


@router.get(
    "/{id}",
    response_model=FileOut,
    summary="获取单条文件详情",
)
async def get_file(
    id: str,
    request: Request,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    rec = await _get_accessible(session, id, current_user)
    out = FileOut.model_validate(rec)
    await file_service.attach_owner_names(session, [out])
    lk = await short_link_service.latest_for_file(session, rec.id)
    if lk:
        out.short_token = lk.token
        out.short_url = f"{str(request.base_url).rstrip('/')}/view/{lk.token}"
    return out


@router.get(
    "/{id}/trash-thumb",
    summary="回收站缩略图预览（仅登录本人/管理员可读，不对外公开、不计访问量）",
)
async def trash_thumb(
    id: str,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """回收站图片仅供后台辨认与恢复，需 Bearer 鉴权；公开直链仍为 404。"""
    rec = await _get_accessible(session, id, current_user, status=0)
    var = await image_service.get_variant(session, rec.id, "thumb")
    use_var = bool(var and var.status == "ready" and var.object_key)
    bucket = (var.bucket or rec.bucket) if use_var else rec.bucket
    object_key = var.object_key if use_var else rec.object_key
    media_type = "image/webp" if use_var else (rec.content_type or "application/octet-stream")

    meta = await rustfs.head_object(object_key, bucket=bucket, owner_id=rec.owner_id)
    size = int(meta.get("ContentLength") or (var.size if use_var else rec.size) or 0)
    return StreamingResponse(
        rustfs.iter_object(object_key, bucket=bucket, owner_id=rec.owner_id),
        media_type=media_type,
        headers={
            "Content-Length": str(size),
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/{id}/impact", summary="删除前查看引用影响（相册、收藏与保留天数）")
async def file_delete_impact(
    id: str,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    rec = await _get_accessible(session, id, current_user)
    refs = await file_service.references(session, rec)
    return {"code": 0, "message": "ok", "file_id": str(rec.id), **refs}


@router.get(
    "/{id}/download",
    summary="下载原始文件（流式拉取，支持 Range 断点续传）",
)
async def download_file(
    id: str,
    request: Request,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    rec = await _get_accessible(session, id, current_user, status=1)

    # 优先用 original_name，其次 file_name，兜底从 object_key 截取
    filename = rec.original_name or rec.file_name or rec.object_key.rsplit("/", 1)[-1]
    # RFC 5987 编码，兼容中文文件名
    safe_name = quote(filename)
    content_type = rec.content_type or "application/octet-stream"
    size = int(rec.size or 0)

    headers = {
        "Content-Disposition": f"attachment; filename=\"{safe_name}\"; filename*=UTF-8''{safe_name}",
        "Accept-Ranges": "bytes",
    }
    byte_range = None
    status_code = 200
    rng_state, byte_range = parse_range(request.headers.get("range"), size)
    if rng_state == "unsatisfiable":
        return Response(
            status_code=416,
            headers={"Content-Range": f"bytes */{size}", "Content-Length": "0"},
        )
    if rng_state == "ok" and byte_range is not None:
        start, end = byte_range
        status_code = 206
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
        headers["Content-Length"] = str(end - start + 1)
    else:
        byte_range = None
        headers["Content-Length"] = str(size)

    # 流式下载可能持续较久，先提交并归还数据库连接，避免占用连接池
    await session.commit()
    return StreamingResponse(
        rustfs.iter_object(
            object_key=rec.object_key, bucket=rec.bucket,
            byte_range=byte_range, owner_id=rec.owner_id,
        ),
        status_code=status_code,
        headers=headers,
        media_type=content_type,
    )


@router.put(
    "/{id}",
    response_model=FileOut,
    dependencies=[Depends(get_current_user)],
    summary="修改文件元数据信息（不动源文件）",
)
async def update_file(
    id: str,
    payload: FileUpdate,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    from app.utils.tags import normalize_tags

    rec = await _get_accessible(session, id, current_user, status=1)
    old_original = rec.original_name
    old_remark = rec.remark
    old_tags = rec.tags
    kwargs = {
        "original_name": payload.original_name,
        "remark": payload.remark,
    }
    if payload.tags is not None:
        kwargs["tags"] = normalize_tags(payload.tags)
    result = await file_service.update(session, rec, **kwargs)
    log.info(
        "更新元数据 operator=%s id=%s original_name=%r->%r remark=%r->%r tags=%r->%r",
        current_user.username, id, old_original, payload.original_name,
        old_remark, payload.remark, old_tags, result.tags,
    )
    audit_service.record_async(
        user_id=current_user.id,
        username=current_user.username,
        action="file.update",
        target=id,
        detail=f"original_name={old_original!r}->{payload.original_name!r} tags={old_tags!r}->{result.tags!r}",
    )
    return result


@router.delete(
    "/{id}",
    summary="移入回收站（软删除，可恢复；到期由巡检彻底清理）",
)
async def delete_file(
    id: str,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    rec = await _get_accessible(session, id, current_user)
    log.info(
        "移入回收站请求 id=%s object_key=%s operator=%s",
        id, rec.object_key, current_user.username,
    )
    if rec.status == 1:
        await file_service.recycle(session, rec, current_user.username)
    audit_service.record_async(
        user_id=current_user.id,
        username=current_user.username,
        action="file.recycle",
        target=id,
        detail=f"object_key={rec.object_key}",
    )
    return {"code": 0, "message": "moved to trash", "id": id}


@router.post(
    "/{id}/restore",
    response_model=FileOut,
    summary="从回收站恢复文件",
)
async def restore_file(
    id: str,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    rec = await _get_accessible(session, id, current_user)
    rec = await file_service.restore(session, rec, current_user.username)
    audit_service.record_async(
        user_id=current_user.id,
        username=current_user.username,
        action="file.restore",
        target=id,
        detail=f"object_key={rec.object_key}",
    )
    return rec


@router.delete(
    "/{id}/purge",
    summary="彻底删除（回收站内或正常文件均可，不可恢复）",
)
async def purge_file(
    id: str,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    rec = await _get_accessible(session, id, current_user)
    key = rec.object_key
    await file_service.purge(session, rec, current_user.username, strict=True)
    audit_service.record_async(
        user_id=current_user.id,
        username=current_user.username,
        action="file.purge",
        target=id,
        detail=f"object_key={key}",
    )
    return {"code": 0, "message": "purged", "id": id}


@router.post(
    "/batch-delete",
    summary="批量移入回收站（软删除，可恢复）",
)
async def batch_delete_files(
    payload: BatchDeleteIn,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    if not payload.ids:
        raise HTTPException(status_code=400, detail="请选择要操作的文件")
    ids = [int(i) for i in payload.ids]
    log.info(
        "批量移入回收站请求 count=%s ids=%s operator=%s",
        len(ids), ids, current_user.username,
    )
    # 仅允许操作有权限的记录（普通用户不能借批量接口删除他人文件）
    res = await session.execute(
        select(RustfsMetaData.id, RustfsMetaData.owner_id).where(RustfsMetaData.id.in_(ids))
    )
    allowed = [
        int(fid) for fid, owner in res.all()
        if current_user.role == "admin" or owner == current_user.id
    ]
    result = await file_service.bulk_recycle(session, allowed, current_user.username)
    log.info(
        "批量移入回收站完成 count=%s recycled=%s operator=%s",
        len(ids), len(result.get("deleted", [])), current_user.username,
    )
    audit_service.record_async(
        user_id=current_user.id,
        username=current_user.username,
        action="file.batch_recycle",
        target=",".join(str(i) for i in allowed[:50]),
        detail=f"requested={len(ids)} recycled={len(result.get('deleted', []))}",
    )
    return {"code": 0, "message": "moved to trash", **result}


@router.post(
    "/sync-from-rustfs",
    summary="全量同步：将本人对象存储指定桶的文件元数据同步到数据库（仅管理员）",
)
async def sync_from_rustfs(
    payload: SyncRequest,
    current: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    bucket = payload.bucket
    if not bucket:
        raise HTTPException(status_code=400, detail="请指定存储桶")
    log.info(
        "全量同步开始 bucket=%s prefix=%s force=%s fill_image_size=%s operator=%s",
        bucket, payload.prefix, payload.force, payload.fill_image_size, current.username,
    )
    # 先落一条 running 日志，结束后回填结果，供前端「数据同步」页展示历史。
    log_rec = await sync_service.create_sync_log(
        session,
        sync_type="rustfs",
        bucket=bucket,
        prefix=payload.prefix,
        force=payload.force,
        operator=current.username,
    )
    start = time.perf_counter()
    try:
        result = await file_sync_service.sync_from_rustfs(
            session, bucket, payload.prefix, payload.force,
            owner_id=current.id, fill_image_size=payload.fill_image_size,
        )
        duration = int((time.perf_counter() - start) * 1000)
        await sync_service.finish_sync_log(
            session, log_rec.id, "success", result, duration_ms=duration
        )
        log.info("全量同步完成 bucket=%s 结果=%s 耗时=%dms", bucket, result, duration)
        return {"code": 0, "message": "synced", "duration_ms": duration, **result}
    except HTTPException:
        # 下游（rustfs 客户端）已给出明确业务错误（如 400 bucket not found / bucket is required），原样透传
        raise
    except Exception as e:
        duration = int((time.perf_counter() - start) * 1000)
        await sync_service.finish_sync_log(
            session,
            log_rec.id,
            "failed",
            {"total": 0, "created": 0, "updated": 0, "skipped": 0},
            error=str(e),
            duration_ms=duration,
        )
        log.error("全量同步失败 bucket=%s 耗时=%dms error=%s", bucket, duration, e)
        raise HTTPException(status_code=500, detail=f"同步失败：{e}")
