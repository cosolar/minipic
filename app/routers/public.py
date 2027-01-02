"""公开访问入口：文件直链 /f/{id} 与图片派生版本 /v/{file_id}/{variant}。

统一在此处执行防盗链校验、访问统计（PV/UV/流量）、条件请求（ETag/304）与
Range 断点续传，再流式回源对象存储。缓存头按资源类型区分：
- 原图：max-age=3600，带 ETag，过期后 304 复验；
- 派生图：max-age=604800（7 天），带 ETag。
"""
from datetime import timedelta, timezone
from email.utils import format_datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, Response, StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients import rustfs
from app.db.base import get_session
from app.services import file_service, image_service, short_link_service, site_config, visit_service
from app.utils.http import parse_range
from app.utils.ip import client_ip
from app.utils.log import get_logger
from app.utils.mime import public_image_headers

log = get_logger("public")

router = APIRouter(tags=["public"])

_CACHE_ORIGINAL = "public, max-age=3600"
_CACHE_VARIANT = "public, max-age=604800"
_SH_TZ = timezone(timedelta(hours=8))


def _check_hotlink(request: Request) -> None:
    cfg = site_config.get_site_config()
    referer = request.headers.get("referer")
    if not site_config.is_referer_allowed(referer, request.url.hostname, cfg):
        log.warning(
            "防盗链拦截 path=%s referer=%s ip=%s",
            request.url.path, referer, request.client.host if request.client else "-",
        )
        raise HTTPException(status_code=403, detail="禁止盗链访问")


def _etag_match(header: str | None, etag: str) -> bool:
    if not header:
        return False
    bare = etag.strip()
    if bare.startswith("W/"):
        bare = bare[2:]
    for part in header.split(","):
        token = part.strip()
        if token == "*":
            return True
        if token.startswith("W/"):
            token = token[2:]
        if token == bare:
            return True
    return False


def _stream(
    request: Request,
    background_tasks: BackgroundTasks,
    *,
    bucket: str,
    object_key: str,
    size: int,
    media_type: str,
    etag: str,
    cache_control: str,
    file_id: int,
    owner_id: int | None,
    last_modified=None,
    ext: str | None = None,
):
    """统一的对外对象读取：条件请求、Range、统计与流式回源。"""
    # 类型与安全头统一收口：只允许安全图片内联，SVG 加 CSP 沙箱，其余按附件下载
    safe_headers = public_image_headers(media_type, ext)
    media_type = safe_headers.pop("Content-Type")
    headers = {
        "ETag": etag,
        "Cache-Control": cache_control,
        "Accept-Ranges": "bytes",
        "X-Content-Type-Options": "nosniff",
    }
    headers.update(safe_headers)
    if last_modified is not None:
        headers["Last-Modified"] = format_datetime(
            last_modified.replace(tzinfo=_SH_TZ).astimezone(timezone.utc), usegmt=True
        )

    if _etag_match(request.headers.get("if-none-match"), etag):
        return Response(status_code=304, headers={"ETag": etag, "Cache-Control": cache_control})

    status, byte_range = parse_range(request.headers.get("range"), size)
    if status == "unsatisfiable":
        return Response(
            status_code=416,
            headers={**headers, "Content-Range": f"bytes */{size}", "Content-Length": "0"},
        )
    if status == "ok" and byte_range is not None:
        start, end = byte_range
        length = end - start + 1
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
    else:
        byte_range = None
        length = size
    headers["Content-Length"] = str(length)

    background_tasks.add_task(
        visit_service.record_access,
        file_id,
        length,
        owner_id=owner_id,
        ip=client_ip(request),
    )
    return StreamingResponse(
        rustfs.iter_object(
            object_key, bucket=bucket, byte_range=byte_range, owner_id=owner_id
        ),
        status_code=206 if byte_range else 200,
        media_type=media_type,
        headers=headers,
    )


def _stream_original(
    rec,
    request: Request,
    background_tasks: BackgroundTasks,
):
    _check_hotlink(request)
    size = int(rec.size or 0)
    media_type = rec.content_type or "application/octet-stream"
    etag = f'"{rec.etag}"' if rec.etag else f'W/"o-{rec.id}-{size}"'
    return _stream(
        request,
        background_tasks,
        bucket=rec.bucket,
        object_key=rec.object_key,
        size=size,
        media_type=media_type,
        etag=etag,
        cache_control=_CACHE_ORIGINAL,
        file_id=rec.id,
        owner_id=rec.owner_id,
        last_modified=rec.updated_at or rec.created_at,
        ext=rec.ext,
    )


@router.get("/f/{file_id}", summary="文件公开直链访问（受防盗链保护并统计访问）")
async def access_public_file(
    file_id: str,
    request: Request,
    background_tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_session),
):
    try:
        fid = int(file_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="文件不存在")
    rec = await file_service.get(session, fid)
    if not rec or rec.status != 1:
        raise HTTPException(status_code=404, detail="文件不存在")
    # 提交并归还数据库连接：流式回源可能持续较久，不能让下载/浏览请求长期占用连接池
    await session.commit()
    return _stream_original(rec, request, background_tasks)


_SHORT_LINK_PWD_HTML = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>需要访问密码</title>
<style>body{font-family:system-ui,-apple-system,"PingFang SC",sans-serif;background:#f5f7fb;display:flex;align-items:center;justify-content:center;min-height:100vh;margin:0}
.box{background:#fff;border-radius:14px;padding:28px 26px;box-shadow:0 10px 30px rgba(15,23,42,.08);width:min(360px,86vw)}
h1{font-size:17px;margin:0 0 8px;color:#0f172a}p{font-size:13px;color:#64748b;margin:0 0 18px}
input{width:100%;box-sizing:border-box;border:1px solid #cbd5e1;border-radius:9px;padding:10px 12px;font-size:14px;outline:none}
input:focus{border-color:#3b82f6}button{margin-top:12px;width:100%;border:0;border-radius:9px;padding:10px 12px;background:#2563eb;color:#fff;font-size:14px;cursor:pointer}</style>
</head><body><form class="box" method="get"><h1>该短链受密码保护</h1><p>请输入访问密码后查看图片</p>
<input type="password" name="pwd" placeholder="访问密码" autofocus required>
<button type="submit">查看图片</button></form></body></html>"""


@router.get("/view/{token}", summary="短链公开访问：view/{token}（token 全局唯一，无需登录；支持有效期与访问密码）")
async def access_short_link(
    token: str,
    request: Request,
    background_tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_session),
):
    link = await short_link_service.get_by_token(session, token)
    if not link:
        raise HTTPException(status_code=404, detail="短链不存在")
    if short_link_service.is_expired(link):
        raise HTTPException(status_code=410, detail="短链已过期")
    if link.password_hash:
        pwd = request.query_params.get("pwd") or request.headers.get("x-shortlink-password")
        if not short_link_service.check_password(link, pwd):
            return HTMLResponse(
                content=_SHORT_LINK_PWD_HTML,
                status_code=401,
                headers={"Cache-Control": "no-store"},
            )
    rec = await file_service.get(session, link.file_id)
    if not rec or rec.status != 1:
        raise HTTPException(status_code=404, detail="文件不存在")
    # 访问统计：短链成功访问计数（密码错误 / 过期不计）
    await short_link_service.record_hit(session, link)
    # 提交访问计数并归还数据库连接，流式回源期间不再占用连接池
    await session.commit()
    # 与 /f/{id} 一致：防盗链、ETag/304、Range、访问统计、流式回源原图
    return _stream_original(rec, request, background_tasks)


@router.get("/v/{file_id}/{variant}", summary="图片派生版本访问（缩略图/压缩版；缺失时回退原图）")
async def access_image_variant(
    file_id: str,
    variant: str,
    request: Request,
    background_tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_session),
):
    if variant not in image_service.VARIANT_KINDS:
        raise HTTPException(status_code=404, detail="图片版本不存在")
    try:
        fid = int(file_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="文件不存在")
    rec = await file_service.get(session, fid)
    if not rec or rec.status != 1:
        raise HTTPException(status_code=404, detail="文件不存在")
    _check_hotlink(request)

    # 优先返回已生成的派生版本；尚未生成时先尝试按需补生成（历史图片没有派生版本）。
    var = await image_service.get_variant(session, fid, variant)
    if not (var and var.status == "ready" and var.object_key):
        existing = await image_service.list_variants(session, fid)
        if not existing and image_service.is_processable(rec):
            # 先生成派生图要下载原图并做图像处理，可能耗时数秒；先归还数据库连接，
            # 避免图库页几十张缩略图并发加载时把连接池占满、拖垮其他请求。
            await session.commit()
            try:
                rows = await image_service.generate_variants(rec.id)
            except Exception as e:
                log.warning(
                    "按需生成派生版本失败 file_id=%s variant=%s error=%s", fid, variant, e
                )
                rows = []
            var = next((r for r in rows if r.variant == variant), None)
    if var and var.status == "ready" and var.object_key:
        size = int(var.size or 0)
        etag = f'W/"v-{rec.id}-{variant}-{size}"'
        # 流式返回前归还连接，避免缩略图传输期间持续占用连接池
        await session.commit()
        return _stream(
            request,
            background_tasks,
            bucket=var.bucket or rec.bucket,
            object_key=var.object_key,
            size=size,
            media_type="image/webp",
            etag=etag,
            cache_control=_CACHE_VARIANT,
            file_id=rec.id,
            owner_id=rec.owner_id,
            last_modified=var.updated_at,
            ext=var.format or "webp",
        )

    # 无可用派生：回退原图（同样计入访问统计、支持条件请求与 Range）
    await session.commit()
    return _stream_original(rec, request, background_tasks)
