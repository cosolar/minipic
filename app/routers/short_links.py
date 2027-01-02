"""短链管理接口（JWT 登录）：生成/查看/删除本人文件短链，管理员可查看管理全平台短链。

短链公开访问入口 `GET /view/{token}` 在 app/routers/public.py 实现。
"""
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import get_session
from app.db.models import RustfsMetaData, ShortLink, User
from app.routers.auth import get_current_user
from app.schemas.short_link import ShortLinkCreate, ShortLinkOut, ShortLinkUpdate
from app.services import audit_service, file_service, short_link_service
from app.utils.log import get_logger

log = get_logger("short-link")

router = APIRouter(prefix="/api/short-links", tags=["short-links"])


def _parse_id(raw: str) -> int:
    try:
        return int(raw)
    except (TypeError, ValueError):
        raise HTTPException(status_code=404, detail="文件不存在")


def _build_out(link, base_url: str, file_name: str | None = None) -> ShortLinkOut:
    base = base_url.rstrip("/")
    return ShortLinkOut(
        id=str(link.id),
        token=link.token,
        url=f"{base}/view/{link.token}",
        file_id=str(link.file_id),
        owner_id=str(link.owner_id) if link.owner_id is not None else None,
        file_name=file_name,
        expires_at=link.expires_at,
        has_password=bool(link.password_hash),
        hits=int(link.hits or 0),
        last_accessed_at=link.last_accessed_at,
        expired=short_link_service.is_expired(link),
        created_at=link.created_at,
    )


@router.post("", response_model=ShortLinkOut, summary="为文件生成短链（token 全局唯一）")
async def create_short_link(
    payload: ShortLinkCreate,
    request: Request,
    current: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    fid = _parse_id(payload.file_id)
    rec = await file_service.get(session, fid)
    if not rec or rec.status != 1:
        raise HTTPException(status_code=404, detail="文件不存在或已删除")
    if current.role != "admin" and rec.owner_id != current.id:
        # 普通用户不能为别人的文件生成短链（越权与不存在统一 404）
        raise HTTPException(status_code=404, detail="文件不存在")
    try:
        link = await short_link_service.create_for_file(
            session,
            rec,
            current.username,
            custom_token=payload.token,
            renew=payload.renew,
            expires_in_days=payload.expires_in_days,
            password=payload.password,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    log.info(
        "生成短链 user=%s file_id=%s token=%s",
        current.username, rec.id, link.token,
    )
    audit_service.record_async(
        user_id=current.id, username=current.username,
        action="shortlink.create", target=link.token,
        detail=f"file_id={rec.id} expires_at={link.expires_at} password={bool(link.password_hash)}",
    )
    return _build_out(link, str(request.base_url), rec.original_name or rec.file_name)


@router.get("", response_model=list[ShortLinkOut], summary="列出当前用户自己的短链（管理员为全平台）")
async def list_short_links(
    request: Request,
    file_id: str | None = Query(None, description="按文件 ID 过滤"),
    current: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    fid: int | None = None
    if file_id:
        fid = _parse_id(file_id)
        # 普通用户查他人文件的短链列表直接返回空（不泄露存在性）
        if current.role != "admin":
            rec = await file_service.get(session, fid)
            if not rec or rec.owner_id != current.id:
                return []
    scope = None if current.role == "admin" else current.id
    links = await short_link_service.list_links(session, scope, fid)
    names: dict[int, str] = {}
    fids = list({lk.file_id for lk in links})
    if fids:
        rows = await session.execute(
            select(RustfsMetaData.id, RustfsMetaData.original_name, RustfsMetaData.file_name).where(
                RustfsMetaData.id.in_(fids)
            )
        )
        for rid, orig, fname in rows.all():
            names[rid] = orig or fname or ""
    base = str(request.base_url)
    return [_build_out(lk, base, names.get(lk.file_id)) for lk in links]


@router.put("/{link_id}", response_model=ShortLinkOut, summary="修改短链有效期 / 访问密码（仅本人或管理员）")
async def update_short_link(
    link_id: str,
    payload: ShortLinkUpdate,
    request: Request,
    current: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    lid = _parse_id(link_id)
    target = await session.get(ShortLink, lid)
    if target is None or (current.role != "admin" and target.owner_id != current.id):
        raise HTTPException(status_code=404, detail="短链不存在")
    try:
        link = await short_link_service.update_link(
            session,
            target,
            expires_in_days=payload.expires_in_days,
            clear_expiry=payload.clear_expiry,
            password=payload.password,
            clear_password=payload.clear_password,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    rec = await file_service.get(session, link.file_id)
    log.info("更新短链 user=%s link_id=%s token=%s", current.username, lid, link.token)
    audit_service.record_async(
        user_id=current.id, username=current.username,
        action="shortlink.update", target=link.token,
    )
    return _build_out(
        link, str(request.base_url), (rec.original_name or rec.file_name) if rec else None
    )


@router.delete("/{link_id}", summary="删除指定短链（仅本人或管理员）")
async def delete_short_link(
    link_id: str,
    current: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    lid = _parse_id(link_id)
    target = await session.get(ShortLink, lid)
    if target is None or (current.role != "admin" and target.owner_id != current.id):
        raise HTTPException(status_code=404, detail="短链不存在")
    await short_link_service.delete_link(session, target)
    log.info("删除短链 user=%s link_id=%s token=%s", current.username, lid, target.token)
    audit_service.record_async(
        user_id=current.id, username=current.username,
        action="shortlink.delete", target=target.token,
    )
    return {"code": 0, "message": "deleted"}
