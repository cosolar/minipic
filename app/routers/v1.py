"""开放 API：面向第三方程序（PicGo、脚本、CI 等）的图床接口。

统一挂载在 `/openapi/minipic/*` 下：
  GET    /openapi/minipic/me
  POST   /openapi/minipic/upload
  GET    /openapi/minipic/files
  DELETE /openapi/minipic/files/{file_id}

鉴权方式：`Authorization: Bearer mtr_xxx` 或 `X-API-Key: mtr_xxx`。
与后台登录 JWT 完全隔离，Token 由「API 管理」页面创建，可按 scope 授权与吊销。
旧路径 `/api/v1/*` 保留为兼容别名（不出现在接口文档中，响应带 Deprecation/Sunset 头），
新接入请使用 `/openapi/minipic/*`；兼容别名计划于 2027-06-30 下线。
"""
from fastapi import APIRouter, BackgroundTasks, Depends, Form, HTTPException, Request, Response, UploadFile
from fastapi import File as UploadFileDep
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import get_session
from app.db.models import ApiToken, RustfsMetaData, User
from app.schemas.file import FileOut, FileQuery
from app.services import file_service, image_service, token_service, upload_service
from app.utils.ip import client_ip
from app.utils.log import get_logger
from app.utils.public_url import build_proxy_url, normalize_public_url, request_origin

log = get_logger("open-api")

router = APIRouter(prefix="/openapi/minipic", tags=["open-api"])
# 兼容旧路径：/api/v1/* 继续可用但不进入接口文档，已配置旧地址的脚本无需立即修改
# 计划 2027-06-30 下线，响应统一带 Deprecation / Sunset / Link 头提示迁移
LEGACY_SUNSET = "Wed, 30 Jun 2027 23:59:59 GMT"


def _mark_legacy_deprecated(response: Response) -> None:
    response.headers.setdefault("Deprecation", "true")
    response.headers.setdefault("Sunset", LEGACY_SUNSET)
    response.headers.setdefault("Link", '</openapi/minipic>; rel="successor-version"')


legacy_router = APIRouter(
    prefix="/api/v1",
    include_in_schema=False,
    dependencies=[Depends(_mark_legacy_deprecated)],
)


def _api_route(method: str, path: str, **kwargs):
    """同时在规范路径与旧路径上注册同一接口。"""

    def decorator(fn):
        router.add_api_route(path, fn, methods=[method], **kwargs)
        legacy_router.add_api_route(path, fn, methods=[method], include_in_schema=False, **kwargs)
        return fn

    return decorator

_UPLOAD_CHUNK_SIZE = 1024 * 1024


def _extract_raw_token(request: Request) -> str | None:
    auth = request.headers.get("authorization") or ""
    if auth.lower().startswith("bearer "):
        return auth[7:].strip() or None
    key = request.headers.get("x-api-key")
    return key.strip() if key else None


async def get_principal(
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> tuple[ApiToken, User]:
    raw = _extract_raw_token(request)
    if not raw:
        raise HTTPException(
            status_code=401,
            detail="缺少 API Token：请使用 Authorization: Bearer <token> 或 X-API-Key 请求头",
        )
    found = await token_service.verify_token(session, raw)
    if not found:
        log.warning("开放 API 鉴权失败 ip=%s path=%s", client_ip(request), request.url.path)
        raise HTTPException(status_code=401, detail="API Token 无效、已过期或已吊销")
    row, user = found
    await token_service.touch_token(session, row, client_ip(request))
    return row, user


def require_scope(scope: str):
    async def _dep(principal: tuple[ApiToken, User] = Depends(get_principal)):
        row, _user = principal
        if not token_service.has_scope(row, scope):
            raise HTTPException(status_code=403, detail=f"API Token 缺少权限：{scope}")
        return principal

    return _dep


def _public_base_url(request: Request) -> str:
    """当前请求对外可访问的站点根地址，跟随访问域名与代理头。"""
    return request_origin(request)


def _absolute_url(request: Request, url: str) -> str:
    """统一外链域名为当前访问域名：{域名}/proxy/plain/{bucket}/{path}。"""
    return normalize_public_url(url, _public_base_url(request)) or ""


def _format_links(rec: RustfsMetaData, base_url: str = "", request: Request | None = None) -> dict:
    raw = rec.url or ""
    url = normalize_public_url(raw, base_url) or ""
    if not url and request is not None and rec.bucket and rec.object_key:
        url = build_proxy_url(rec.bucket, rec.object_key, base_url)
    name = rec.original_name or rec.file_name or rec.object_key.rsplit("/", 1)[-1]
    return {
        "url": url,
        "markdown": f"![{name}]({url})",
        "html": f'<img src="{url}" alt="{name}">',
        "bbcode": f"[img]{url}[/img]",
    }


def _file_payload(
    rec: RustfsMetaData, duplicate: bool = False, base_url: str = ""
) -> dict:
    data = FileOut.model_validate(rec).model_dump(mode="json")
    data.pop("duplicate", None)
    data.update(_format_links(rec, base_url))
    data["duplicate"] = duplicate
    return data


@_api_route("GET", "/me", summary="校验 Token 并返回其权限信息")
async def api_me(principal: tuple[ApiToken, User] = Depends(get_principal)):
    row, user = principal
    return {
        "code": 0,
        "data": {
            "token_name": row.name,
            "prefix": row.prefix,
            "scopes": token_service.scopes_of(row),
            "expires_at": row.expires_at,
            "username": user.username,
        },
    }


@_api_route("POST", "/upload", summary="上传文件（multipart/form-data，字段 file / bucket）")
async def api_upload(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = UploadFileDep(...),
    bucket: str | None = Form(None),
    principal: tuple[ApiToken, User] = Depends(require_scope("upload")),
    session: AsyncSession = Depends(get_session),
):
    token_row, user = principal
    from app.services import user_bucket_service

    target_bucket = await user_bucket_service.resolve_upload_bucket(
        session, user, bucket, allow_default=True
    )
    max_bytes, max_upload_mb = upload_service.max_upload_bytes(owner_id=user.id)
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(_UPLOAD_CHUNK_SIZE)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=413, detail=f"文件过大，最大支持 {max_upload_mb}MB"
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
        operator=f"api:{token_row.name}",
        owner_id=user.id,
    )
    log.info(
        "开放 API 上传 token=%s user=%s bucket=%s file_id=%s duplicate=%s ip=%s",
        token_row.prefix, user.username, target_bucket, rec.id, duplicate, client_ip(request),
    )
    if not duplicate and image_service.is_processable(rec):
        background_tasks.add_task(image_service.generate_variants, rec.id)
    return {
        "code": 0,
        "message": "ok",
        "data": _file_payload(rec, duplicate, _public_base_url(request)),
    }


@_api_route("GET", "/files", summary="分页查询文件列表（需 read 权限）")
async def api_list_files(
    request: Request,
    page: int = 1,
    page_size: int = 20,
    bucket: str | None = None,
    keyword: str | None = None,
    principal: tuple[ApiToken, User] = Depends(require_scope("read")),
    session: AsyncSession = Depends(get_session),
):
    _token_row, user = principal
    q = FileQuery(
        page=max(page, 1),
        page_size=min(max(page_size, 1), 100),
        bucket=bucket or None,
        keyword=keyword or None,
    )
    # 普通用户 Token 仅能看到自己的文件；管理员 Token 可查看全平台文件
    scope = None if user.role == "admin" else user.id
    items, total = await file_service.list_files(session, q, owner_id=scope)
    base_url = _public_base_url(request)
    out_items = []
    for i in items:
        d = _file_payload(i, False, base_url)
        d.pop("duplicate", None)
        d.pop("markdown", None)
        d.pop("html", None)
        d.pop("bbcode", None)
        out_items.append(d)
    return {
        "code": 0,
        "data": {
            "items": out_items,
            "total": total,
            "page": q.page,
            "page_size": q.page_size,
        },
    }


@_api_route("DELETE", "/files/{file_id}", summary="删除文件（需 delete 权限）")
async def api_delete_file(
    file_id: str,
    principal: tuple[ApiToken, User] = Depends(require_scope("delete")),
    session: AsyncSession = Depends(get_session),
):
    token_row, user = principal
    try:
        fid = int(file_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="无效的文件 ID")
    rec = await file_service.get(session, fid)
    # 普通用户 Token 只能删除自己的文件；管理员 Token 可删除全平台文件
    if not rec or rec.status != 1 or (user.role != "admin" and rec.owner_id != user.id):
        raise HTTPException(status_code=404, detail="文件不存在")
    # 与 Web 删除保持一致：移入回收站（可由后台恢复），不是永久删除
    await file_service.recycle(session, rec, f"api:{token_row.name}")
    log.info(
        "开放 API 移入回收站 token=%s user=%s file_id=%s key=%s",
        token_row.prefix, user.username, rec.id, rec.object_key,
    )
    return {"code": 0, "message": "moved to trash", "data": {"id": str(rec.id)}}
