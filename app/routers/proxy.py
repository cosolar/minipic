"""图片代理路由：/proxy/plain/{bucket}/{key}（imgproxy 风格）与 /proxy/src 回源端点。

- 公开代理入口：/proxy/plain/... 或 /proxy/sig/...，按后台压缩策略实时压缩后返回；
- 回源端点：/proxy/src/... 仅用于外部 imgproxy 引擎，靠 HMAC 签名 + 5 分钟有效期保护；
- 防盗链、访问统计与 /f、/i、/v 入口保持一致。
"""
import hashlib

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients import rustfs
from app.db.base import get_session
from app.services import (
    file_service,
    proxy_service,
    site_config,
    storage_config,
    visit_service,
)
from app.utils.bucket import normalize_bucket_alias
from app.utils.ip import client_ip
from app.utils.log import get_logger
from app.utils.mime import ext_of, public_image_headers

log = get_logger("proxy")

router = APIRouter(prefix="/proxy", tags=["proxy"])


def _check_hotlink(request: Request) -> None:
    cfg = site_config.get_site_config()
    referer = request.headers.get("referer")
    if not site_config.is_referer_allowed(referer, request.url.hostname, cfg):
        log.warning(
            "图片代理防盗链拦截 path=%s referer=%s ip=%s",
            request.url.path,
            referer,
            request.client.host if request.client else "-",
        )
        raise HTTPException(status_code=403, detail="禁止盗链访问")


async def _resolve_target_rec(session: AsyncSession, bucket: str, key: str):
    """公开代理入口按 (bucket, key) 解析记录归属租户。

    若仅一条记录则直接采用；多条时优先平台管理员，仍无法确定则 404。
    没有元数据记录时回退平台管理员存储（兼容平台级直存对象）。
    """
    bucket = normalize_bucket_alias(bucket)
    rows = await file_service.find_by_object_key(session, bucket, key)
    if not rows:
        return None, storage_config.get_platform_owner_id()
    # 回收站 / 已标记缺失的对象不对外提供代理访问
    rows = [r for r in rows if r.status == 1]
    if not rows:
        raise HTTPException(status_code=404, detail="对象不存在")
    if len(rows) == 1:
        return rows[0], rows[0].owner_id
    platform_owner = storage_config.get_platform_owner_id()
    matched = next((r for r in rows if r.owner_id == platform_owner), None)
    if matched:
        return matched, platform_owner
    raise HTTPException(status_code=404, detail="对象不存在")


@router.get("/src/{bucket}/{key:path}", include_in_schema=False)
async def proxy_source(
    bucket: str,
    key: str,
    request: Request,
    exp: int = 0,
    sig: str = "",
    session: AsyncSession = Depends(get_session),
):
    """外部 imgproxy 回源端点：校验短期签名后流式返回原图。"""
    cfg = site_config.get_site_config()
    if not proxy_service.verify_source_signature(bucket, key, exp, sig, cfg):
        raise HTTPException(status_code=403, detail="回源签名无效或已过期")
    bucket = normalize_bucket_alias(bucket)
    _rec, owner_id = await _resolve_target_rec(session, bucket, key)
    await session.commit()
    head = await rustfs.head_object(key, bucket=bucket, owner_id=owner_id)
    media_type = head.get("ContentType") or proxy_service.guess_media_type(key)
    size = int(head.get("ContentLength") or 0)
    headers = {
        "Content-Length": str(size),
        "Cache-Control": "private, max-age=60",
        "X-Content-Type-Options": "nosniff",
    }
    return StreamingResponse(
        rustfs.iter_object(key, bucket=bucket, owner_id=owner_id),
        media_type=media_type,
        headers=headers,
    )


async def _stream_original(
    target: proxy_service.ProxyTarget,
    cfg: site_config.SiteConfig,
    rec,
    background_tasks: BackgroundTasks,
    request: Request,
    media_type_hint: str | None = None,
    owner_id: int | None = None,
):
    if owner_id is None and rec is not None:
        owner_id = rec.owner_id
    # 优先用本地元数据（size/content_type），避免每次代理请求都多一次存储端 HEAD
    if rec is not None and rec.status == 1 and int(rec.size or 0) > 0:
        size = int(rec.size or 0)
        media_type = media_type_hint or rec.content_type or proxy_service.guess_media_type(target.key)
    else:
        head = await rustfs.head_object(target.key, bucket=target.bucket, owner_id=owner_id)
        size = int(head.get("ContentLength") or 0)
        media_type = (
            media_type_hint or head.get("ContentType") or proxy_service.guess_media_type(target.key)
        )
    if rec is not None and rec.status == 1:
        background_tasks.add_task(
            visit_service.record_access, rec.id, size,
            owner_id=rec.owner_id, ip=client_ip(request),
        )
    ext = (rec.ext if rec is not None else None) or ext_of(target.key)
    safe = public_image_headers(media_type, ext)
    media_type = safe.pop("Content-Type")
    headers = {
        "Content-Length": str(size),
        "Cache-Control": proxy_service.cache_control(cfg),
        "X-Proxy-Engine": "passthrough",
        "X-Proxy-Cache": "MISS",
        "X-Content-Type-Options": "nosniff",
        **safe,
    }
    return StreamingResponse(
        rustfs.iter_object(target.key, bucket=target.bucket, owner_id=owner_id),
        media_type=media_type,
        headers=headers,
    )


async def _forward_imgproxy(
    target: proxy_service.ProxyTarget,
    cfg: site_config.SiteConfig,
    request: Request,
    accept: str,
    rec,
    background_tasks: BackgroundTasks,
):
    """外部 imgproxy 引擎：构造 imgproxy URL 后流式转发响应。"""
    target_url = proxy_service.build_imgproxy_url(target, cfg, str(request.base_url), accept)
    client = httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=10.0), follow_redirects=False)
    try:
        req = client.build_request("GET", target_url, headers={"Accept": accept or "*/*"})
        upstream = await client.send(req, stream=True)
    except httpx.HTTPError as e:
        await client.aclose()
        log.warning("转发外部 imgproxy 失败 bucket=%s key=%s error=%s", target.bucket, target.key, e)
        raise HTTPException(status_code=502, detail=f"图片处理服务异常：{e}")

    if upstream.status_code >= 400:
        body = await upstream.aread()
        await upstream.aclose()
        await client.aclose()
        log.warning(
            "外部 imgproxy 返回错误 status=%d bucket=%s key=%s body=%s",
            upstream.status_code, target.bucket, target.key, body[:200],
        )
        if upstream.status_code == 404:
            raise HTTPException(status_code=404, detail="对象不存在")
        raise HTTPException(
            status_code=502, detail=f"图片处理服务返回错误（HTTP {upstream.status_code}）"
        )

    media_type = upstream.headers.get("content-type") or proxy_service.guess_media_type(target.key)
    size = int(upstream.headers.get("content-length") or 0)
    headers = {
        "Cache-Control": proxy_service.cache_control(cfg),
        "X-Proxy-Engine": "imgproxy",
        "X-Proxy-Cache": "MISS",
        "X-Content-Type-Options": "nosniff",
    }
    if size > 0:
        headers["Content-Length"] = str(size)
    if rec is not None and rec.status == 1:
        background_tasks.add_task(
            visit_service.record_access, rec.id, size,
            owner_id=rec.owner_id, ip=client_ip(request),
        )

    async def _iter():
        try:
            async for chunk in upstream.aiter_raw():
                yield chunk
        finally:
            await upstream.aclose()
            await client.aclose()

    return StreamingResponse(_iter(), media_type=media_type, headers=headers)


@router.get("/{rest:path}", summary="图片代理访问（imgproxy 风格 URL，按后台压缩策略实时处理）")
async def proxy_image(
    rest: str,
    request: Request,
    background_tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_session),
):
    cfg = site_config.get_site_config()
    if not cfg.proxy_enabled:
        raise HTTPException(status_code=503, detail="图片代理未启用")

    try:
        target = proxy_service.parse_target(rest)
    except proxy_service.ProxyParseError as e:
        raise HTTPException(status_code=400, detail=str(e))

    if target.mode == "sig" and not proxy_service.verify_local_signature(target, cfg):
        raise HTTPException(status_code=403, detail="代理签名无效")

    # 签名校验通过后归一化 U{雪花ID} 大写别名到小写物理桶名
    target.bucket = normalize_bucket_alias(target.bucket)

    _check_hotlink(request)
    accept = request.headers.get("accept", "") or ""

    # 有本地元数据记录时计入访问统计并按记录归属访问对应租户存储；
    # 无记录（如仅对象存储里存在）按平台管理员存储处理
    rec, owner_id = await _resolve_target_rec(session, target.bucket, target.key)
    # 解析完归属即归还数据库连接：下载原图与实时压缩可能耗时较久，
    # 不能在处理期间占着连接池（否则缩略图/代理并发时会互相拖垮）。
    await session.commit()

    # 外部 imgproxy 引擎
    if (cfg.proxy_engine or "builtin") == "imgproxy" and (cfg.proxy_imgproxy_url or "").strip():
        return await _forward_imgproxy(target, cfg, request, accept, rec, background_tasks)

    # 原图直出（非可处理格式，或「原图直出」策略且无处理指令）
    if proxy_service.should_passthrough(target, cfg):
        return await _stream_original(
            target, cfg, rec, background_tasks, request, owner_id=owner_id
        )

    try:
        result = await proxy_service.serve_builtin(target, cfg, accept, owner_id=owner_id)
    except HTTPException:
        raise
    except Exception as e:
        log.warning(
            "图片代理处理失败，回退原图 bucket=%s key=%s error=%s",
            target.bucket, target.key, e,
        )
        return await _stream_original(
            target, cfg, rec, background_tasks, request, owner_id=owner_id
        )

    etag = '"' + hashlib.md5(result.data).hexdigest() + '"'
    headers = {
        "Content-Length": str(len(result.data)),
        "Cache-Control": proxy_service.cache_control(cfg),
        "ETag": etag,
        "X-Proxy-Engine": "builtin",
        "X-Proxy-Cache": result.cache,
        "X-Proxy-Format": result.fmt,
        "X-Content-Type-Options": "nosniff",
    }
    if request.headers.get("if-none-match") == etag:
        return Response(
            status_code=304,
            headers={k: headers[k] for k in ("Cache-Control", "ETag", "X-Proxy-Cache")},
        )
    if rec is not None and rec.status == 1:
        background_tasks.add_task(
            visit_service.record_access, rec.id, len(result.data),
            owner_id=rec.owner_id, ip=client_ip(request),
        )
    return Response(content=result.data, media_type=result.media_type, headers=headers)
