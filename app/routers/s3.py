import base64
import uuid
import xml.etree.ElementTree as ET
from urllib.parse import unquote

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from fastapi.exception_handlers import http_exception_handler as _default_http_exception_handler
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import sigv4
from app.clients import rustfs
from app.db.base import get_session
from app.db.models import User
from app.services import (
    bucket_service,
    file_service,
    gateway_service,
    image_service,
    s3_service,
    storage_config,
    upload_service,
    user_bucket_service,
)
from app.utils.bucket import is_personal_bucket_name, normalize_bucket_alias
from app.utils.log import get_logger
from app.utils.time import now_shanghai
from app.utils.url import build_output_url

log = get_logger("s3")

router = APIRouter(prefix="/s3", tags=["s3"])


async def verify_s3(
    request: Request, session: AsyncSession = Depends(get_session)
) -> int:
    """校验 S3 网关协议的 SigV4 签名，返回归属用户 ID；失败直接 401/403。

    这里的密钥是 MiniPic 中间层签发的「协议接入密钥」，不是后端真实对象存储的密钥：
    客户端把请求发到本平台的 /s3 网关，网关用 Access Key 找到对应用户并校验账号状态；
    验签通过后由后端用管理员配置的真实存储凭据写入平台统一对象存储，元数据归属该用户。
    """
    auth = request.headers.get("authorization")
    if not auth:
        log.warning("S3 鉴权失败：缺少 Authorization 头 %s %s", request.method, request.url.path)
        raise HTTPException(status_code=401, detail="Missing authorization")

    # 计算用于签名校验的候选路径。SigV4 签名按「客户端发出的原始路径」计算，
    # 而 Nginx 反代常会把 /s3 前缀加上，导致后端看到的路径与客户端签名的不一致。
    # 策略：优先用反代透传的 X-Original-URI；否则用后端实际路径，并额外尝试「剥掉 /s3 前缀」
    # 的版本，从而兼容 s3.towao.com 根路径场景（无需 Nginx 额外配置头也能通过校验）。
    orig_uri = request.headers.get("x-original-uri")
    candidates: list[str] = []
    if orig_uri:
        # 去掉可能混入的 query 串（部分 Nginx 变量会带上 ?x-id=...），只保留路径
        candidates.append(orig_uri.split("?", 1)[0])

    rp = request.scope.get("raw_path")
    if rp is None:
        actual = request.url.path
    elif isinstance(rp, bytes):
        actual = rp.decode("latin-1")
    else:
        actual = rp
    candidates.append(actual)
    # 网关固定前缀为 /s3，剥掉后再试一次，兼容根路径反代
    if actual.startswith("/s3/"):
        candidates.append(actual[3:])  # 去掉 "/s3"，保留前导 "/"

    query = request.url.query
    body = await request.body()
    headers = {k.lower(): v for k, v in request.headers.items()}

    ok = False
    tried: list[str] = []
    for cand in candidates:
        if cand in tried:
            continue
        tried.append(cand)
        if sigv4.verify_signature(request.method, cand, query, headers, body, auth):
            ok = True
            break

    if not ok:
        ak = (auth.split("Credential=")[-1].split("/")[0] if "Credential=" in auth else "?")
        log.warning(
            "S3 鉴权失败：签名不匹配 ak=%s %s 候选路径=%s",
            ak, request.method, tried,
        )
        raise HTTPException(status_code=403, detail="Signature mismatch")

    cred = gateway_service.get_cred_for_key(sigv4.access_key_from_header(auth) or "")
    if cred is None or cred.owner_id is None:
        log.warning("S3 鉴权失败：Access Key 不是有效的平台协议密钥")
        raise HTTPException(status_code=403, detail="Unknown access key")
    user = await session.get(User, cred.owner_id)
    if user is None or user.status != 1:
        log.warning("S3 鉴权失败：密钥所属用户不存在或已被禁用 owner_id=%s", cred.owner_id)
        raise HTTPException(status_code=403, detail="用户不存在或已被禁用")
    return user.id


def _phys_key(key: str, owner_id: int) -> str:
    """对象物理键：普通用户已拥有独立专属物理桶（u{雪花ID}），无需再拼 u/{uid}/ 前缀。

    因此桶内路径即 `{文件路径}`，对外链接为 `域名/proxy/plain/{桶名}/{文件路径}`。
    """
    return key.lstrip("/")


async def _lookup_rec(session: AsyncSession, bucket: str, key: str, owner_id: int):
    """按本人归属 + 桶 + 对象键查元数据；兼容历史带 u/{uid}/ 前缀的旧记录。"""
    clean = key.lstrip("/")
    rec = await file_service.get_by_object_key(session, bucket, clean, owner_id=owner_id)
    if rec is None and not is_personal_bucket_name(bucket):
        legacy = f"u/{owner_id}/" + clean
        if legacy != clean:
            rec = await file_service.get_by_object_key(session, bucket, legacy, owner_id=owner_id)
    return rec


async def _bucket_exists_in_storage(name: str, owner_id: int | None) -> bool:
    """存储端是否真实存在名为 name 的桶；读取失败时返回 False（继续走默认桶回退）。"""
    try:
        buckets = await rustfs.list_buckets(owner_id=owner_id)
    except Exception as e:
        log.warning("S3 网关读取存储端桶列表失败：%s", e)
        return False
    return any((b.get("name") or "").strip() == name for b in buckets)


async def _resolve_bucket_name(raw_bucket: str, user: User | None = None) -> str:
    """解析并校验 S3 路径中的 bucket：

    - 普通用户：只能使用自己的专属桶 `u{雪花ID}`（兼容大写 `U{雪花ID}` 写法），
      使用其他桶名一律 403 AccessDenied；
    - 管理员：已登记并启用的桶、个人专属桶、存储端真实存在的桶均可直接使用；
      只有平台与存储端都不存在的桶名才容错回退到平台默认桶（并记录告警日志）。
    """
    from app.db.base import AsyncSessionLocal

    name = (raw_bucket or "").strip()
    if user is not None and user.role != "admin":
        async with AsyncSessionLocal() as session:
            row = await user_bucket_service.ensure_personal_bucket(session, user.id)
        if not row.enabled:
            raise HTTPException(status_code=403, detail=f"存储桶已停用：{row.name}")
        if normalize_bucket_alias(name) != row.name:
            log.warning(
                "S3 普通用户越权访问其他桶被拒 owner_id=%s requested=%s own=%s",
                user.id, name, row.name,
            )
            raise HTTPException(
                status_code=403, detail=f"AccessDenied: 没有使用桶 {name} 的权限，请使用专属桶 {row.name}"
            )
        # 物理桶懒创建：个人桶在首次 S3 访问时落地，避免注册即刷出一堆空桶
        await user_bucket_service.ensure_remote_bucket(row.name)
        return row.name

    norm = normalize_bucket_alias(name)
    async with AsyncSessionLocal() as session:
        default = await bucket_service.get_default_name(session=session)
        row = await bucket_service.get_config(session, norm) if norm else None
        if row is not None:
            if not row.enabled:
                raise HTTPException(status_code=403, detail=f"存储桶已停用：{name}")
            return row.name
        if is_personal_bucket_name(norm):
            # 管理员可以使用所有存储桶（含各用户的专属桶）
            return norm
    # 存储端真实存在的桶（如 img、logo）即使尚未在「存储桶」页登记，也按客户端填写的
    # 桶名原样写入；否则会被当成未知桶名静默落到默认桶，导致「填 img 却传到 cover」
    if norm and await _bucket_exists_in_storage(norm, user.id if user is not None else None):
        return norm
    if default:
        if name and name != default:
            log.warning(
                "S3 桶名在平台与存储端均不存在，回退到平台默认桶：requested=%s default=%s",
                name, default,
            )
        return default
    fallback = await upload_service.resolve_default_bucket()
    if name and name != fallback:
        log.warning(
            "S3 桶名在平台与存储端均不存在，回退到存储端首个桶：requested=%s fallback=%s",
            name, fallback,
        )
    return fallback


def _require_configured(owner_id: int) -> None:
    """平台尚未配置对象存储时直接 503，引导管理员完成配置。"""
    cfg = storage_config.get_storage_config(owner_id)
    if not storage_config.is_storage_configured(cfg):
        raise HTTPException(
            status_code=503,
            detail="平台尚未配置对象存储，请联系管理员在「存储配置 → 存储连接」中完成 S3 存储配置",
        )


def _is_virtual_host_request(request: Request) -> bool:
    """当前请求是否来自 S3 Virtual Hosted Style（Host 为 {bucket}.s3.example.com）。"""
    return bool(getattr(request.state, "s3_virtual_host", None))


def _public_base_url(request: Request) -> str | None:
    """生成外链时使用的平台主域名。

    Virtual Hosted Style 的 Host 是桶子域名，不能拿来拼 /proxy/plain 链接，
    否则会得到 https://{bucket}.s3.example.com/proxy/plain/... 这种不可用地址；
    此时返回 None，让外链保持相对路径。
    """
    if _is_virtual_host_request(request):
        return None
    return str(request.base_url)


def _abs_url(request: Request, url: str) -> str:
    """把 /proxy/plain/... 相对外链按当前请求来源补成绝对 URL。"""
    u = (url or "").strip()
    if u.startswith("/") and not _is_virtual_host_request(request):
        return str(request.base_url).rstrip("/") + u
    return u


def _has_sigv4(request: Request) -> bool:
    """请求是否携带了 SigV4 签名（Header 或预签名 URL 参数）。"""
    q = request.query_params
    return bool(request.headers.get("authorization")) or any(
        k.lower() == "x-amz-signature" for k in q.keys()
    )


async def _authorize_read(
    request: Request, bucket: str, key: str, session: AsyncSession
) -> tuple[str, object, int]:
    """S3 对象读/HEAD 鉴权：

    - 携带 SigV4 签名：严格验签并校验归属（普通用户读他人对象返回 404）；
    - 未携带签名（浏览器/PicGo 外链直接打开）：按 public-read 语义公开读取
      status=1 的有效对象，无需登录（与 /proxy/plain、/view 外链一致），
      但不能列桶、写、删、HEAD 桶。

    返回 (解析后的桶名, 元数据记录, 用于访问后端存储的归属用户ID)。
    """
    clean_key = key.lstrip("/")
    if _has_sigv4(request):
        owner_id = await verify_s3(request, session=session)
        user = await session.get(User, owner_id)
        real_bucket = await _resolve_bucket_name(bucket, user)
        rec = await _lookup_rec(session, real_bucket, clean_key, owner_id)
        if not rec or rec.status != 1:
            raise HTTPException(status_code=404, detail="NoSuchKey")
        return real_bucket, rec, owner_id

    # 匿名公开读：按 URL 中精确的桶名查找（兼容 U 别名归一化），不做「未知桶名→默认桶」容错映射
    norm = normalize_bucket_alias(bucket)
    if not norm:
        raise HTTPException(status_code=404, detail="NoSuchBucket")
    row = await bucket_service.get_config(session, norm)
    if row is not None and not row.enabled:
        raise HTTPException(status_code=403, detail="AccessDenied")
    rec = await file_service.get_by_object_key(session, norm, clean_key)
    if not rec or rec.status != 1:
        raise HTTPException(status_code=404, detail="NoSuchKey")
    return norm, rec, rec.owner_id


def _encode_list_token(key: str) -> str:
    return base64.urlsafe_b64encode(key.encode("utf-8")).decode("ascii").rstrip("=")


def _decode_list_token(token: str) -> str:
    try:
        pad = "=" * (-len(token) % 4)
        return base64.urlsafe_b64decode(token + pad).decode("utf-8")
    except Exception:
        return token


def _xml_list(
    items,
    bucket: str,
    prefix: str = "",
    *,
    max_keys: int = 1000,
    truncated: bool = False,
    next_token: str | None = None,
    continuation_token: str | None = None,
    start_after: str | None = None,
) -> str:
    ns = "http://s3.amazonaws.com/doc/2006-03-01/"
    root = ET.Element("ListBucketResult", xmlns=ns)
    ET.SubElement(root, "Name").text = bucket
    ET.SubElement(root, "Prefix").text = prefix
    ET.SubElement(root, "KeyCount").text = str(len(items))
    ET.SubElement(root, "MaxKeys").text = str(max_keys)
    ET.SubElement(root, "IsTruncated").text = "true" if truncated else "false"
    if continuation_token:
        ET.SubElement(root, "ContinuationToken").text = continuation_token
    if next_token:
        ET.SubElement(root, "NextContinuationToken").text = next_token
    if start_after:
        ET.SubElement(root, "StartAfter").text = start_after
    for it in items:
        c = ET.SubElement(root, "Contents")
        ET.SubElement(c, "Key").text = it.object_key
        ET.SubElement(c, "Size").text = str(it.size)
        ET.SubElement(c, "ETag").text = f'"{it.etag}"'
        ET.SubElement(c, "LastModified").text = (
            it.created_at.isoformat() if it.created_at else ""
        )
        ET.SubElement(c, "StorageClass").text = "STANDARD"
    return '<?xml version="1.0" encoding="UTF-8"?>' + ET.tostring(root, encoding="unicode")


# ----------------------------- 对象操作 ----------------------------- #

_NS = "http://s3.amazonaws.com/doc/2006-03-01/"


def _xml(tag: str, headers: dict | None = None, **fields) -> Response:
    """构造 S3 风格的 XML 响应；None 值不输出。

    headers 用于下发非标准扩展头（如 X-Object-URL），S3 客户端会忽略。
    """
    root = ET.Element(tag, xmlns=_NS)
    for name, value in fields.items():
        if value is not None:
            ET.SubElement(root, name).text = str(value)
    body = '<?xml version="1.0" encoding="UTF-8"?>' + ET.tostring(root, encoding="unicode")
    return Response(content=body, media_type="application/xml", headers=headers)


# HTTP 状态码 → S3 标准错误码（无标准码的用贴近语义的自定义码）
_S3_ERROR_CODES = {
    400: "BadRequest",
    401: "AccessDenied",
    403: "AccessDenied",
    404: "NoSuchKey",
    405: "MethodNotAllowed",
    409: "DuplicateFile",
    413: "EntityTooLarge",
    429: "SlowDown",
    500: "InternalError",
    501: "NotImplemented",
    502: "ServiceUnavailable",
    503: "ServiceUnavailable",
}


def s3_xml_error(
    status_code: int,
    message: str,
    code: str | None = None,
    headers: dict | None = None,
    request: Request | None = None,
) -> Response:
    """构造 S3 标准 XML 错误响应（`<Error><Code/><Message/><RequestId/></Error>`）。

    AWS SDK（PicGo 的 aws-s3 插件、boto3、rclone 等）一律按 XML 解析错误响应体；
    若网关返回 FastAPI 默认的 JSON `{"detail": ...}`，SDK 反序列化会直接崩
    （"char '{' is not expected."），把真实错误原因吞掉。S3 网关的每个错误
    （401/403/409/413/404/502…）都必须走这里转成 XML。

    headers 保留调用方携带的扩展头（如 409 重复文件的 X-Object-URL/ETag）。
    HEAD 请求按 HTTP 语义不返回 body，只带状态码与错误头。
    """
    code = code or _S3_ERROR_CODES.get(status_code, "InternalError")
    req_id = uuid.uuid4().hex
    resp_headers = {"X-Amz-Request-Id": req_id}
    if headers:
        resp_headers.update(headers)
    if request is not None and request.method == "HEAD":
        return Response(status_code=status_code, headers=resp_headers)

    root = ET.Element("Error")
    ET.SubElement(root, "Code").text = code
    ET.SubElement(root, "Message").text = message
    ET.SubElement(root, "RequestId").text = req_id
    body = '<?xml version="1.0" encoding="UTF-8"?>' + ET.tostring(root, encoding="unicode")
    return Response(
        content=body,
        media_type="application/xml",
        status_code=status_code,
        headers=resp_headers,
    )


async def s3_http_exception_handler(request: Request, exc: HTTPException) -> Response:
    """/s3 路径的 HTTPException 一律渲染成 S3 XML 错误，其余路径维持默认 JSON。"""
    if not request.url.path.startswith("/s3"):
        return await _default_http_exception_handler(request, exc)
    log.warning("S3 请求失败 status=%d path=%s detail=%s", exc.status_code, request.url.path, exc.detail)
    return s3_xml_error(
        exc.status_code,
        str(exc.detail or ""),
        headers=dict(exc.headers or {}),
        request=request,
    )


async def s3_server_exception_handler(request: Request, exc: Exception) -> Response:
    """/s3 路径未捕获的异常返回 500 XML（而非 Starlette 默认 500），其余路径原样抛出。"""
    if not request.url.path.startswith("/s3"):
        raise exc  # 交给外层 ServerErrorMiddleware，保持非 S3 路径原有行为不变
    log.exception("S3 网关未捕获异常 %s %s", request.method, request.url.path)
    return s3_xml_error(500, "Internal Server Error", request=request)


def _local_tag(elem) -> str:
    """去掉 XML 命名空间，返回本地标签名（客户端可能带也可能不带 xmlns）。"""
    return elem.tag.split("}", 1)[-1]


def _parse_parts(body: bytes) -> list[dict]:
    """解析 CompleteMultipartUpload 请求体中的分片清单。

    解析失败/为空时返回空列表，由调用方回退到存储端的 list_parts，
    绝不因此中断合并——客户端已传完所有分片，中断即等于白传。
    """
    if not body:
        return []
    try:
        root = ET.fromstring(body)
    except ET.ParseError:
        return []
    parts: list[dict] = []
    for elem in root.iter():
        if _local_tag(elem) != "Part":
            continue
        number = etag = None
        for child in elem:
            tag = _local_tag(child)
            if tag == "PartNumber":
                number = (child.text or "").strip()
            elif tag == "ETag":
                etag = (child.text or "").strip()
        if number and etag:
            try:
                # ETag 保留客户端原样（含引号）：与存储端 list_parts 返回值格式一致，
                # 混用带引号/不带引号会在部分 S3 实现上导致 InvalidPart
                parts.append({"PartNumber": int(number), "ETag": etag})
            except ValueError:
                continue
    return parts


@router.put("/{bucket}/{key:path}")
async def put_object(
    bucket: str, key: str, request: Request,
    background_tasks: BackgroundTasks,
    owner_id: int = Depends(verify_s3),
    session: AsyncSession = Depends(get_session),
):
    bucket = await _resolve_bucket_name(bucket, await session.get(User, owner_id))
    params = request.query_params
    # 多分片上传的分片请求与整对象上传共用 PUT + 同一路径，靠查询参数区分
    if "uploadId" in params and "partNumber" in params:
        return await _upload_part(bucket, key, request, params, session, owner_id)
    # CopyObject：PUT + x-amz-copy-source 头（请求体为空），服务端拷贝并生成新记录
    copy_source = request.headers.get("x-amz-copy-source")
    if copy_source:
        return await _copy_object(
            bucket, key, copy_source, session, owner_id,
            background_tasks=background_tasks,
        )

    body = await request.body()
    ctype = request.headers.get("content-type")
    if (request.headers.get("x-amz-content-sha256") or "").startswith("STREAMING"):
        body = sigv4.decode_chunked(body)
    _require_configured(owner_id)
    max_upload_mb = storage_config.get_storage_config(owner_id).max_upload_size_mb
    max_bytes = max_upload_mb * 1024 * 1024
    if len(body) > max_bytes:
        log.warning("S3 上传被拒：文件超过大小上限 key=%s size=%d", key, len(body))
        raise HTTPException(
            status_code=413,
            detail=f"file too large, limit {max_upload_mb}MB",
        )
    phys_key = _phys_key(key, owner_id)
    log.info("S3 上传对象 bucket=%s key=%s phys=%s size=%d owner=%s", bucket, key, phys_key, len(body), owner_id)
    try:
        rec = await s3_service.put_object(
            session, bucket, phys_key, body, ctype, owner_id=owner_id
        )
    except HTTPException as e:
        # 网关自身错误（如重复文件 409）原样透出，不转 502；相对外链头补全为当前源绝对地址
        if e.headers and e.headers.get("X-Object-URL"):
            e.headers["X-Object-URL"] = _abs_url(request, e.headers["X-Object-URL"])
        raise
    except Exception as e:
        log.exception("S3 上传失败 bucket=%s key=%s: %s", bucket, key, e)
        raise HTTPException(status_code=502, detail=f"upstream storage error: {e}")
    log.info("S3 上传完成 bucket=%s key=%s etag=%s", bucket, key, rec.etag)
    # 通过 S3 协议（PicGo / Halo / rclone 等）上传的图片同样生成缩略图等派生版本
    background_tasks.add_task(image_service.generate_variants, rec.id)
    # 始终按当前规则 + 本次请求来源实时生成外链，不用库中可能过期的旧域名 url
    out_url = build_output_url(
        rec.object_key, bucket, owner_id=owner_id, base_url=_public_base_url(request)
    )
    headers = {"ETag": f'"{rec.etag}"', "X-Object-URL": out_url}
    return Response(content="", headers=headers)


async def _copy_object(
    bucket: str,
    key: str,
    copy_source: str,
    session: AsyncSession,
    owner_id: int,
    *,
    background_tasks: BackgroundTasks | None = None,
) -> Response:
    """CopyObject：源对象与本请求同桶、同归属；不同内容的目标 key 冲突返回 409。"""
    src = unquote(copy_source or "").strip().split("?", 1)[0].lstrip("/")
    if "/" not in src:
        raise HTTPException(status_code=400, detail="InvalidArgument: invalid x-amz-copy-source")
    src_bucket, src_key = src.split("/", 1)
    src_bucket = normalize_bucket_alias(src_bucket)
    if src_bucket != bucket:
        raise HTTPException(
            status_code=501,
            detail="NotImplemented: cross-bucket CopyObject is not supported",
        )
    src_rec = await _lookup_rec(session, bucket, src_key, owner_id)
    if not src_rec or src_rec.status != 1:
        raise HTTPException(status_code=404, detail="NoSuchKey")

    phys_key = _phys_key(key, owner_id)
    rec, reused = await s3_service.copy_object(
        session, bucket, src_rec, phys_key, owner_id
    )
    log.info(
        "S3 拷贝对象 bucket=%s src=%s dst=%s reused=%s owner=%s",
        bucket, src_rec.object_key, phys_key, reused, owner_id,
    )
    if not reused and background_tasks is not None:
        background_tasks.add_task(image_service.generate_variants, rec.id)
    out_url = build_output_url(rec.object_key, bucket, owner_id=owner_id)
    ns = "http://s3.amazonaws.com/doc/2006-03-01/"
    root = ET.Element("CopyObjectResult", xmlns=ns)
    ET.SubElement(root, "ETag").text = f'"{rec.etag}"'
    ET.SubElement(root, "LastModified").text = (
        rec.updated_at or now_shanghai()
    ).isoformat()
    return Response(
        content='<?xml version="1.0" encoding="UTF-8"?>' + ET.tostring(root, encoding="unicode"),
        media_type="application/xml",
        headers={"X-Object-URL": out_url},
    )


async def _upload_part(
    bucket: str, key: str, request: Request, params, session: AsyncSession, owner_id: int
) -> Response:
    """UploadPart：上传单个分片并回传 ETag。"""
    try:
        part_number = int(params["partNumber"])
    except ValueError:
        raise HTTPException(status_code=400, detail="invalid partNumber")
    if part_number < 1 or part_number > 10_000:
        raise HTTPException(status_code=400, detail="invalid partNumber")

    body = await request.body()
    if (request.headers.get("x-amz-content-sha256") or "").startswith("STREAMING"):
        body = sigv4.decode_chunked(body)
    _require_configured(owner_id)
    max_upload_mb = storage_config.get_storage_config(owner_id).max_upload_size_mb
    max_bytes = max_upload_mb * 1024 * 1024
    if len(body) > max_bytes:
        log.warning("S3 分片上传被拒：分片超过大小上限 key=%s part=%d", key, part_number)
        raise HTTPException(
            status_code=413,
            detail=f"part too large, limit {max_upload_mb}MB",
        )

    phys_key = _phys_key(key, owner_id)
    if not rustfs.multipart_matches(params["uploadId"], bucket, phys_key, owner_id):
        raise HTTPException(status_code=403, detail="uploadId 不属于当前用户或目标对象")
    etag = await rustfs.upload_part(
        phys_key, params["uploadId"], part_number, body, bucket=bucket, owner_id=owner_id
    )
    log.info("S3 上传分片 bucket=%s key=%s part=%d size=%d", bucket, key, part_number, len(body))
    # ETag 必须原样带引号回传：客户端会把该值放进 Complete 的分片清单里
    return Response(headers={"ETag": etag})


@router.post("/{bucket}/{key:path}")
async def post_object(
    bucket: str, key: str, request: Request,
    background_tasks: BackgroundTasks,
    owner_id: int = Depends(verify_s3),
    session: AsyncSession = Depends(get_session),
):
    """多分片的开启（?uploads）与合并（?uploadId=）入口。"""
    bucket = await _resolve_bucket_name(bucket, await session.get(User, owner_id))
    params = request.query_params
    _require_configured(owner_id)
    if "uploads" in params or "uploadId" not in params:
        return await _create_multipart_upload(bucket, key, request, owner_id=owner_id)
    return await _complete_multipart_upload(
        bucket, key, request, session, params["uploadId"],
        background_tasks=background_tasks, owner_id=owner_id,
    )


async def _create_multipart_upload(
    bucket: str, key: str, request: Request, *, owner_id: int | None = None
) -> Response:
    """CreateMultipartUpload：返回 UploadId，客户端随后按分片上传。"""
    from app.utils.mime import normalize_content_type
    from app.utils.url import get_ext

    raw_ctype = request.headers.get("content-type")
    upload_id = await rustfs.create_multipart_upload(
        _phys_key(key, owner_id), bucket=bucket,
        content_type=normalize_content_type(get_ext(key, raw_ctype), raw_ctype),
        owner_id=owner_id,
    )
    log.info("S3 开启多分片上传 bucket=%s key=%s upload_id=%s", bucket, key, upload_id)
    return _xml(
        "InitiateMultipartUploadResult",
        Bucket=bucket,
        Key=key,
        UploadId=upload_id,
    )


async def _complete_multipart_upload(
    bucket: str, key: str, request: Request,
    session: AsyncSession, upload_id: str,
    *,
    background_tasks: BackgroundTasks | None = None,
    owner_id: int | None = None,
) -> Response:
    """CompleteMultipartUpload：合并分片，随后补写元数据。

    合并前先尝试内容去重：网关在 UploadPart 阶段已按 PartNumber 暂存分片字节，
    此处还原出整体 MD5 后比对——命中相同内容则放弃本次已传分片，改为服务端
    拷贝或复用已有对象，真正省流量；否则正常合并并把 MD5 回填元数据。
    """
    phys_key = _phys_key(key, owner_id)
    if not rustfs.multipart_matches(upload_id, bucket, phys_key, owner_id):
        raise HTTPException(status_code=403, detail="uploadId 不属于当前用户或目标对象")
    body = await request.body()
    parts = _parse_parts(body)
    if not parts:
        # 客户端未上报（或上报体解析失败）：以存储端实际收到的分片为准
        parts = await rustfs.list_parts(phys_key, upload_id, bucket=bucket, owner_id=owner_id)
        log.warning(
            "S3 合并分片：客户端分片清单为空，改用存储端清单 bucket=%s key=%s parts=%d",
            bucket, key, len(parts),
        )
    if not parts:
        rustfs.discard_multipart(upload_id)
        raise HTTPException(status_code=400, detail="no parts uploaded")

    content_md5 = rustfs.peek_multipart_md5(upload_id)
    # Create 阶段记录的 Content-Type 才是对象应有的类型；Complete 请求体是
    # XML，其 Content-Type（application/xml）绝不能当对象类型用
    content_type = rustfs.get_multipart_content_type(upload_id) or request.headers.get("content-type")
    if content_md5:
        existing = await file_service.get_by_object_key(
            session, bucket, phys_key, owner_id=owner_id
        )
        if existing and existing.status == 1 and existing.md5 != content_md5:
            try:
                await rustfs.abort_multipart_upload(
                    phys_key, upload_id, bucket=bucket, owner_id=owner_id
                )
            except Exception as e:
                log.warning(
                    "S3 多分片 key 冲突：清理已传分片失败 key=%s error=%s", key, e,
                )
            finally:
                rustfs.discard_multipart(upload_id)
            raise s3_service.key_conflict_error(key)

    dup = await s3_service.dedup_check(
        session, bucket, phys_key, content_md5, owner_id=owner_id
    )

    if dup is not None and dup.object_key == phys_key:
        # 同 key 同内容：允许通过，复用已有对象（避免覆盖受合规保留保护的对象）
        if dup.status != 1:
            dup.status = 1
            dup.deleted_at = None
            dup.deleted_by = None
            await session.commit()
        try:
            await rustfs.abort_multipart_upload(
                phys_key, upload_id, bucket=bucket, owner_id=owner_id
            )
        except Exception as e:
            log.warning(
                "S3 多分片同内容命中：清理已传分片失败 key=%s error=%s", key, e,
            )
        finally:
            rustfs.discard_multipart(upload_id)
        dup_url = build_output_url(
            dup.object_key, bucket, owner_id=owner_id, base_url=_public_base_url(request)
        )
        return _xml(
            "CompleteMultipartUploadResult",
            headers={"X-Object-URL": dup_url},
            Location=dup_url,
            Bucket=bucket,
            Key=key,
            ETag=f'"{dup.etag}"',
        )

    if dup is not None:
        # 其他 key 存在相同内容 → 重复文件报错不上传：不落库、不建对象，
        # abort 清理本次已传分片后抛 409，响应头携带已存在文件的信息
        # （URL/Key/ETag），调用方可据此定位到已有文件。
        try:
            await rustfs.abort_multipart_upload(
                phys_key, upload_id, bucket=bucket, owner_id=owner_id
            )
        except Exception as e:
            log.warning(
                "S3 多分片去重：清理已传分片失败 key=%s upload_id=%s error=%s",
                key, upload_id, e,
            )
        finally:
            rustfs.discard_multipart(upload_id)
        log.info(
            "S3 重复文件报错不上传 bucket=%s key=%s real=%s md5=%s",
            bucket, key, dup.object_key, content_md5,
        )
        dup_err = s3_service.duplicate_error(dup, detail=f"file already exists: {dup.object_key}")
        if dup_err.headers and dup_err.headers.get("X-Object-URL"):
            dup_err.headers["X-Object-URL"] = _abs_url(request, dup_err.headers["X-Object-URL"])
        raise dup_err

    result = await rustfs.complete_multipart_upload(
        phys_key, upload_id, parts, bucket=bucket, owner_id=owner_id
    )
    log.info(
        "S3 合并分片完成 bucket=%s key=%s parts=%d etag=%s",
        bucket, key, len(parts), result["etag"],
    )

    # 合并后、释放分片缓冲前直接从内存取文件头，用于零网络开销解析图片宽高
    mp_head = rustfs.peek_multipart_head(upload_id)
    final = await s3_service.finalize_multipart(
        session, bucket, phys_key,
        content_type=content_type,
        content_md5=content_md5,
        owner_id=owner_id,
        head_bytes=mp_head or None,
    )
    if final is not None and background_tasks is not None:
        background_tasks.add_task(image_service.generate_variants, final.id)
    rustfs.discard_multipart(upload_id)
    out_url = build_output_url(
        phys_key, bucket, owner_id=owner_id, base_url=_public_base_url(request)
    )
    return _xml(
        "CompleteMultipartUploadResult",
        headers={"X-Object-URL": out_url},
        Location=out_url,
        Bucket=bucket,
        Key=key,
        ETag=f'"{result["etag"]}"',
    )


@router.get("/{bucket}/{key:path}")
async def get_object(
    bucket: str, key: str, request: Request,
    session: AsyncSession = Depends(get_session),
):
    bucket, rec, storage_owner = await _authorize_read(request, bucket, key, session)
    obj_key = rec.object_key
    head = await rustfs.head_object(obj_key, bucket=bucket, owner_id=storage_owner)
    log.info("S3 下载对象 bucket=%s key=%s storage_owner=%s", bucket, obj_key, storage_owner)

    async def gen():
        async for chunk in rustfs.iter_object(obj_key, bucket=bucket, owner_id=storage_owner):
            yield chunk

    media_type = (
        rec.content_type
        or head.get("ContentType")
        or "application/octet-stream"
    )
    etag = str(head.get("ETag", "")).strip('"') or rec.etag
    from app.utils.mime import s3_object_headers

    safe_headers = s3_object_headers(media_type, rec.ext)
    media_type = safe_headers.pop("Content-Type")
    response_headers = {
        "Content-Length": str(head.get("ContentLength", rec.size)),
        "ETag": f'"{etag}"',
        **safe_headers,
    }
    return StreamingResponse(
        gen(),
        media_type=media_type,
        headers=response_headers,
    )


@router.head("/{bucket}/{key:path}")
async def head_object(
    bucket: str, key: str, request: Request,
    session: AsyncSession = Depends(get_session),
):
    bucket, rec, storage_owner = await _authorize_read(request, bucket, key, session)
    head = await rustfs.head_object(rec.object_key, bucket=bucket, owner_id=storage_owner)
    etag = str(head.get("ETag", "")).strip('"')
    last_modified = head.get("LastModified")
    from app.utils.mime import s3_object_headers

    safe_headers = s3_object_headers(
        head.get("ContentType") or rec.content_type, rec.ext
    )
    headers = {
        "Content-Length": str(head.get("ContentLength", 0)),
        "Content-Type": safe_headers.pop("Content-Type"),
        **safe_headers,
        "ETag": f'"{etag}"',
    }
    # 缺失时不下发空头：空 Last-Modified 是非法 HTTP 头，部分客户端会解析失败
    if last_modified:
        headers["Last-Modified"] = last_modified.strftime("%a, %d %b %Y %H:%M:%S GMT")
    return Response(headers=headers)


@router.delete("/{bucket}/{key:path}")
async def delete_object(
    bucket: str, key: str, request: Request,
    owner_id: int = Depends(verify_s3),
    session: AsyncSession = Depends(get_session),
):
    bucket = await _resolve_bucket_name(bucket, await session.get(User, owner_id))
    params = request.query_params
    # AbortMultipartUpload：与删对象同路径，靠 uploadId 区分，
    # 只清理已上传分片，绝不能连带删除同名对象（该 key 可能早已存在旧版本）
    if "uploadId" in params:
        phys_key = _phys_key(key, owner_id)
        if not rustfs.multipart_matches(params["uploadId"], bucket, phys_key, owner_id):
            raise HTTPException(status_code=403, detail="uploadId 不属于当前用户或目标对象")
        await rustfs.abort_multipart_upload(
            phys_key, params["uploadId"], bucket=bucket, owner_id=owner_id
        )
        log.info("S3 中止多分片上传 bucket=%s key=%s upload_id=%s", bucket, key, params["uploadId"])
        return Response(status_code=204)

    rec = await _lookup_rec(session, bucket, key, owner_id)
    log.info("S3 删除对象 bucket=%s key=%s owner=%s", bucket, key, owner_id)
    if rec is None:
        # 管理员可删除共享桶内他人名下的记录；兼容无元数据、仅存储端存在的对象
        rec = await file_service.get_by_object_key(
            session, bucket, key.lstrip("/")
        )
    if rec is not None:
        # 统一生命周期：S3 DeleteObject 语义为立即彻底删除，连带清理派生版本、
        # 相册/收藏引用与元数据；不再只删元数据留下孤儿派生对象
        await file_service.purge(session, rec, operator="s3-gateway", strict=True)
    else:
        # 元数据缺失但对象确实在存储端：按 S3 语义删除物理对象（幂等）
        phys_key = _phys_key(key, owner_id)
        exists = True
        try:
            await rustfs.head_object(phys_key, bucket=bucket, owner_id=owner_id)
        except Exception:
            exists = False
        if exists:
            await rustfs.delete_object(phys_key, bucket=bucket, owner_id=owner_id)
            log.info(
                "S3 删除无元数据对象（仅存储端） bucket=%s key=%s", bucket, phys_key
            )
    # 非本人对象/不存在：按 S3 语义幂等返回 204
    return Response(status_code=204)


@router.post("/{bucket}")
async def delete_objects(
    bucket: str,
    request: Request,
    owner_id: int = Depends(verify_s3),
    session: AsyncSession = Depends(get_session),
):
    """DeleteObjects 批量删除：POST /s3/{bucket}?delete，请求体为 Delete XML。"""
    bucket = await _resolve_bucket_name(bucket, await session.get(User, owner_id))
    body = await request.body()
    try:
        root = ET.fromstring(body)
    except ET.ParseError:
        raise HTTPException(status_code=400, detail="MalformedXML")

    keys: list[str] = []
    quiet = False
    for child in root:
        tag = _local_tag(child)
        if tag == "Object":
            for c in child:
                if _local_tag(c) == "Key":
                    keys.append((c.text or "").strip().lstrip("/"))
        elif tag == "Quiet":
            quiet = (child.text or "").strip().lower() == "true"
    keys = [k for k in keys if k]
    if len(keys) > 1000:
        raise HTTPException(status_code=400, detail="MalformedXML: too many keys (max 1000)")

    ns = "http://s3.amazonaws.com/doc/2006-03-01/"
    res_root = ET.Element("DeleteResult", xmlns=ns)
    for key in keys:
        try:
            rec = await _lookup_rec(session, bucket, key, owner_id)
            if rec is None:
                rec = await file_service.get_by_object_key(session, bucket, key)
            if rec is not None:
                await file_service.purge(session, rec, operator="s3-gateway", strict=True)
            else:
                phys_key = _phys_key(key, owner_id)
                try:
                    await rustfs.head_object(phys_key, bucket=bucket, owner_id=owner_id)
                    await rustfs.delete_object(phys_key, bucket=bucket, owner_id=owner_id)
                except HTTPException:
                    pass
            if not quiet:
                el = ET.SubElement(res_root, "Deleted")
                ET.SubElement(el, "Key").text = key
        except Exception as e:
            log.warning("S3 批量删除失败 bucket=%s key=%s error=%s", bucket, key, e)
            el = ET.SubElement(res_root, "Error")
            ET.SubElement(el, "Key").text = key
            ET.SubElement(el, "Code").text = "InternalError"
            ET.SubElement(el, "Message").text = str(e)[:200]
    log.info("S3 批量删除完成 bucket=%s requested=%d owner=%s", bucket, len(keys), owner_id)
    xml = '<?xml version="1.0" encoding="UTF-8"?>' + ET.tostring(res_root, encoding="unicode")
    return Response(content=xml, media_type="application/xml")


# ----------------------------- 桶操作 ----------------------------- #

@router.get("")
@router.get("/")
async def list_buckets_s3(
    owner_id: int = Depends(verify_s3),
    session: AsyncSession = Depends(get_session),
):
    """ListBuckets：普通用户只列本人专属桶；管理员列出平台全部可用桶。"""
    user = await session.get(User, owner_id)
    if user is not None and user.role != "admin":
        row = await user_bucket_service.ensure_personal_bucket(session, user.id)
        if row.enabled:
            await user_bucket_service.ensure_remote_bucket(row.name)
        names = [row.name] if row.enabled else []
    else:
        configs = [c for c in await bucket_service.list_configs(session) if c.enabled]
        if configs:
            names = [c.name for c in configs]
        else:
            # 尚未在「存储桶」页登记配置时，列出存储端真实存在的桶供客户端发现（与接入页一致）
            try:
                names = [
                    b["name"] for b in await rustfs.list_buckets(owner_id=owner_id) if b.get("name")
                ]
            except Exception as e:
                log.warning("S3 ListBuckets 读取存储端桶列表失败：%s", e)
                names = []
            if not names:
                names = [await upload_service.resolve_default_bucket()]
    ns = "http://s3.amazonaws.com/doc/2006-03-01/"
    root = ET.Element("ListAllMyBucketsResult", xmlns=ns)
    owner_el = ET.SubElement(root, "Owner")
    ET.SubElement(owner_el, "ID").text = "minipic"
    ET.SubElement(owner_el, "DisplayName").text = "MiniPic"
    buckets_el = ET.SubElement(root, "Buckets")
    for n in names:
        b_el = ET.SubElement(buckets_el, "Bucket")
        ET.SubElement(b_el, "Name").text = n
        ET.SubElement(b_el, "CreationDate").text = now_shanghai().isoformat()
    body = '<?xml version="1.0" encoding="UTF-8"?>' + ET.tostring(root, encoding="unicode")
    return Response(content=body, media_type="application/xml")


@router.head("/{bucket}")
async def head_bucket(
    bucket: str,
    owner_id: int = Depends(verify_s3),
    session: AsyncSession = Depends(get_session),
):
    await _resolve_bucket_name(bucket, await session.get(User, owner_id))
    return Response(status_code=200)


@router.get("/{bucket}")
async def get_bucket(
    bucket: str, request: Request,
    owner_id: int = Depends(verify_s3),
    session: AsyncSession = Depends(get_session),
):
    user = await session.get(User, owner_id)
    bucket = await _resolve_bucket_name(bucket, user)
    query = request.url.query
    if query.startswith("location"):
        xml = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            f'<LocationConstraint xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
            f"{storage_config.get_storage_config(owner_id).region_name}</LocationConstraint>"
        )
        return Response(content=xml, media_type="application/xml")

    # ListObjectsV2（兼容 ListObjects v1 的 marker）：按 object_key 升序分页，
    # 通过 NextContinuationToken 续页，解决大桶超过 1000 个对象被静默截断的问题
    params = request.query_params
    prefix = params.get("prefix", "")
    try:
        max_keys = int(params.get("max-keys", "1000"))
    except ValueError:
        max_keys = 1000
    max_keys = max(1, min(max_keys, 1000))

    cont_token = params.get("continuation-token")
    start_after_param = params.get("start-after")
    marker = params.get("marker")
    start_after = ""
    if marker:
        start_after = marker
    elif start_after_param:
        start_after = start_after_param
    elif cont_token:
        start_after = _decode_list_token(cont_token)

    items, truncated = await file_service.list_objects_page(
        session, bucket, owner_id, prefix=prefix, start_after=start_after, limit=max_keys
    )
    next_token = (
        _encode_list_token(items[-1].object_key) if truncated and items else None
    )
    return Response(
        content=_xml_list(
            items,
            bucket,
            prefix=prefix,
            max_keys=max_keys,
            truncated=truncated,
            next_token=next_token,
            continuation_token=cont_token,
            start_after=start_after_param,
        ),
        media_type="application/xml",
    )
