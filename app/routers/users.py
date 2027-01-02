"""用户管理接口（仅管理员）：账号 CRUD、角色/状态、个人配额与重置密码。"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import get_session
from app.db.models import RustfsMetaData, User
from app.routers.settings import require_admin
from app.schemas.user import ResetPasswordIn, UserAdminOut, UserCreateIn, UserUpdateIn
from app.services import audit_service, file_service, user_service
from app.utils.log import get_logger

log = get_logger("users")

router = APIRouter(prefix="/api/users", tags=["users"])


def _to_out(user: User, file_count: int = 0, used_bytes: int = 0) -> UserAdminOut:
    out = UserAdminOut.model_validate(user)
    out.file_count = file_count
    out.used_bytes = used_bytes
    return out


async def _active_admin_count(session: AsyncSession, exclude_id: int | None = None) -> int:
    stmt = select(func.count()).select_from(User).where(User.role == "admin", User.status == 1)
    if exclude_id is not None:
        stmt = stmt.where(User.id != exclude_id)
    return int((await session.execute(stmt)).scalar_one() or 0)


@router.get("", response_model=list[UserAdminOut], summary="用户列表（含文件数与占用）")
async def list_users(
    _: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    users = await user_service.list_users(session)
    result: list[UserAdminOut] = []
    for u in users:
        count = int(
            (
                await session.execute(
                    select(func.count())
                    .select_from(RustfsMetaData)
                    .where(RustfsMetaData.owner_id == u.id, RustfsMetaData.status == 1)
                )
            ).scalar_one()
            or 0
        )
        usage = await file_service.used_bytes(session, owner_id=u.id)
        result.append(_to_out(u, count, usage["total"]))
    return result


@router.post("", response_model=UserAdminOut, summary="新建用户")
async def create_user(
    payload: UserCreateIn,
    current: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    if payload.role not in ("user", "admin"):
        raise HTTPException(status_code=400, detail="无效的角色")
    if await user_service.get_by_username(session, payload.username):
        raise HTTPException(status_code=400, detail="用户名已存在")
    created = await user_service.create_user(
        session,
        payload.username,
        payload.password,
        payload.nickname,
        role=payload.role,
        quota_gb=payload.quota_gb,
    )
    log.info("创建用户 operator=%s new_username=%s role=%s", current.username, created.username, created.role)
    audit_service.record_async(
        user_id=current.id,
        username=current.username,
        action="user.create",
        target=created.username,
        detail=f"role={created.role} quota_gb={created.quota_gb}",
    )
    return _to_out(created)


@router.put("/{user_id}", response_model=UserAdminOut, summary="修改用户角色、状态、昵称或个人配额")
async def update_user(
    user_id: str,
    payload: UserUpdateIn,
    current: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    try:
        uid = int(user_id)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="无效的用户 ID")
    user = await session.get(User, uid)
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")

    new_role = payload.role if payload.role is not None else user.role
    new_status = payload.status if payload.status is not None else user.status
    if new_role not in ("user", "admin"):
        raise HTTPException(status_code=400, detail="无效的角色")
    if new_status not in (0, 1):
        raise HTTPException(status_code=400, detail="无效的状态")

    # 保护：不能禁用/降级自己；不能移除最后一个可用管理员
    if uid == current.id and (new_status != 1 or new_role != "admin"):
        raise HTTPException(status_code=400, detail="不能禁用或降级当前登录的管理员账号")
    if user.role == "admin" and user.status == 1 and (new_role != "admin" or new_status != 1):
        if await _active_admin_count(session, exclude_id=uid) == 0:
            raise HTTPException(status_code=400, detail="至少保留一个可用的管理员账号")

    updated = await user_service.update_user(
        session,
        user,
        nickname=payload.nickname,
        role=new_role,
        status=new_status,
        quota_gb=payload.quota_gb,
        set_quota=("quota_gb" in payload.model_fields_set),
    )
    log.info(
        "修改用户 operator=%s target=%s role=%s status=%s quota_gb=%s",
        current.username, updated.username, updated.role, updated.status, updated.quota_gb,
    )
    usage = await file_service.used_bytes(session, owner_id=updated.id)
    audit_service.record_async(
        user_id=current.id,
        username=current.username,
        action="user.update",
        target=updated.username,
        detail=f"role={updated.role} status={updated.status} quota_gb={updated.quota_gb}",
    )
    out = _to_out(updated, 0, usage["total"])
    return out


@router.post("/{user_id}/reset-password", summary="管理员重置用户密码")
async def reset_user_password(
    user_id: str,
    payload: ResetPasswordIn,
    current: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    try:
        uid = int(user_id)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="无效的用户 ID")
    user = await session.get(User, uid)
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    await user_service.reset_password(session, user, payload.new_password)
    log.info("管理员重置密码 operator=%s target=%s", current.username, user.username)
    audit_service.record_async(
        user_id=current.id,
        username=current.username,
        action="user.reset_password",
        target=user.username,
    )
    return {"code": 0, "message": "password reset"}
