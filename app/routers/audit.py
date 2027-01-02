"""审计日志接口：仅管理员可查询全平台操作记录。"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import get_session
from app.db.models import User
from app.routers.settings import require_admin
from app.services import audit_service

router = APIRouter(prefix="/api/audit-logs", tags=["audit"])


def _out(row) -> dict:
    return {
        "id": str(row.id),
        "user_id": str(row.user_id) if row.user_id is not None else None,
        "username": row.username,
        "action": row.action,
        "target": row.target or "",
        "detail": row.detail or "",
        "ip": row.ip,
        "status": row.status or "success",
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


@router.get("", summary="分页查询审计日志（仅管理员）")
async def list_audit_logs(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    action: str | None = None,
    username: str | None = None,
    keyword: str | None = None,
    status: str | None = None,
    _: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    rows, total = await audit_service.list_logs(
        session,
        page=page,
        page_size=page_size,
        action=action,
        username=username,
        keyword=keyword,
        status=status,
    )
    return {
        "items": [_out(r) for r in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/actions", summary="列出审计日志动作类型（仅管理员）")
async def list_audit_actions(
    _: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    return {"actions": await audit_service.list_actions(session)}
