from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import get_session
from app.db.models import ApiToken, User
from app.routers.auth import get_current_user
from app.schemas.token import TokenCreatedOut, TokenCreateIn, TokenOut, TokenUpdateIn
from app.services import token_service
from app.utils.log import get_logger
from app.utils.time import now_shanghai

log = get_logger("tokens")

router = APIRouter(prefix="/api/tokens", tags=["tokens"])


def _status(row: ApiToken) -> str:
    if row.revoked_at is not None:
        return "revoked"
    if row.expires_at is not None and row.expires_at <= now_shanghai():
        return "expired"
    return "active"


def _to_out(row: ApiToken) -> TokenOut:
    return TokenOut(
        id=str(row.id),
        name=row.name,
        prefix=row.prefix or "",
        scopes=token_service.scopes_of(row),
        expires_at=row.expires_at,
        last_used_at=row.last_used_at,
        last_used_ip=row.last_used_ip,
        revoked_at=row.revoked_at,
        status=_status(row),
        created_by=row.created_by,
        created_at=row.created_at,
    )


def _ensure_can_manage(row: ApiToken, current: User) -> None:
    # Token 属于个人凭证，管理员也只能管理自己的 Token
    if row.user_id != current.id:
        raise HTTPException(status_code=404, detail="Token 不存在")


@router.get("", response_model=list[TokenOut], summary="列出当前用户的 API Token（不回传明文）")
async def list_tokens(
    current: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    rows = await token_service.list_tokens(session, current.id)
    return [_to_out(r) for r in rows]


@router.post("", response_model=TokenCreatedOut, summary="创建 API Token（明文仅返回一次）")
async def create_token(
    payload: TokenCreateIn,
    current: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    row, raw = await token_service.create_token(
        session,
        user=current,
        name=payload.name,
        scopes=payload.scopes,
        expires_in_days=payload.expires_in_days,
    )
    out = TokenCreatedOut(**_to_out(row).model_dump(), token=raw)
    return out


@router.put("/{token_id}", response_model=TokenOut, summary="修改 Token 名称、权限或有效期")
async def update_token(
    token_id: str,
    payload: TokenUpdateIn,
    current: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    row = await token_service.get_token(session, int(token_id))
    if not row:
        raise HTTPException(status_code=404, detail="Token 不存在")
    _ensure_can_manage(row, current)
    if row.revoked_at is not None:
        raise HTTPException(status_code=400, detail="已吊销的 Token 不可修改")
    row = await token_service.update_token(
        session,
        row,
        name=payload.name,
        scopes=payload.scopes,
        expires_in_days=payload.expires_in_days,
        reset_expires=payload.clear_expires,
    )
    return _to_out(row)


@router.post("/{token_id}/revoke", response_model=TokenOut, summary="吊销 Token")
async def revoke_token(
    token_id: str,
    current: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    row = await token_service.get_token(session, int(token_id))
    if not row:
        raise HTTPException(status_code=404, detail="Token 不存在")
    _ensure_can_manage(row, current)
    row = await token_service.revoke_token(session, row)
    log.info("吊销 API Token operator=%s token_id=%s", current.username, row.id)
    return _to_out(row)


@router.delete("/{token_id}", summary="删除 Token 记录（已吊销的 Token 可清理）")
async def delete_token(
    token_id: str,
    current: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    row = await token_service.get_token(session, int(token_id))
    if not row:
        raise HTTPException(status_code=404, detail="Token 不存在")
    _ensure_can_manage(row, current)
    await token_service.delete_token(session, row)
    log.info("删除 API Token operator=%s token_id=%s", current.username, token_id)
    return {"code": 0, "message": "deleted"}
