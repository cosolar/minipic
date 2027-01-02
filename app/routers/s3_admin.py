"""S3 协议网关（/s3）接入信息与个人密钥管理（所有登录用户）。

这里的密钥是 MiniPic 中间层协议密钥（不是后端真实对象存储密钥），
网关本身（PUT/GET/HEAD/DELETE /s3/{bucket}/{key}）在 app/routers/s3.py；
这里提供接入配置展示与当前用户自己的多对网关密钥管理：每个用户可创建、
轮换、删除自己的密钥，Access Key / Secret Key 全局唯一；用密钥上传的对象
写入平台统一对象存储，元数据归属密钥所属用户。
"""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients import rustfs
from app.config import settings
from app.db.base import get_session
from app.db.models import User
from app.routers.auth import get_current_user
from app.schemas.s3_admin import (
    S3BucketOption,
    S3ConfigOut,
    S3CredentialOut,
    S3KeyIn,
    S3RotateOut,
)
from app.services import (
    bucket_service,
    gateway_service,
    storage_config,
    upload_service,
    user_bucket_service,
)
from app.utils.log import get_logger

log = get_logger("s3-admin")

router = APIRouter(prefix="/api/s3", tags=["s3-gateway"])


def _cred_out(cred: gateway_service.GatewayCred) -> S3CredentialOut:
    return S3CredentialOut(
        id=str(cred.id),
        name=cred.name,
        access_key_id=cred.access_key_id,
        secret_access_key=cred.secret_access_key,
        updated_by=cred.updated_by,
        updated_at=cred.updated_at,
    )


def _rotate_out(cred: gateway_service.GatewayCred) -> S3RotateOut:
    return S3RotateOut(
        id=str(cred.id),
        name=cred.name,
        access_key_id=cred.access_key_id,
        secret_access_key=cred.secret_access_key,
        updated_by=cred.updated_by,
        updated_at=cred.updated_at,
    )


def _parse_key_id(raw: str) -> int:
    try:
        return int(raw)
    except (TypeError, ValueError):
        raise HTTPException(status_code=404, detail="密钥不存在")


async def _list_bucket_names() -> list[str]:
    try:
        return [b["name"] for b in await rustfs.list_buckets() if b.get("name")]
    except Exception as e:
        log.warning("S3 管理页读取存储端桶列表失败：%s", e)
        return []


@router.get("/config", response_model=S3ConfigOut, summary="获取 S3 网关接入信息与当前用户的密钥")
async def get_gateway_config(
    request: Request,
    current: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    # 只列出当前用户自己的协议密钥；没有时由前端引导用户主动「新建密钥」
    creds = await gateway_service.list_creds(session, current.id)
    first = creds[0] if creds else None
    cfg = storage_config.get_storage_config(current.id)
    endpoint = str(request.base_url).rstrip("/") + "/s3"
    if current.role != "admin":
        # 普通用户：只能使用自己的专属桶，展示其名称与上传示例
        own = await user_bucket_service.ensure_personal_bucket(session, current.id)
        names = [own.name] if own.enabled else []
        options = [S3BucketOption(name=own.name, label="个人专属桶", is_default=True)] if own.enabled else []
        return S3ConfigOut(
            endpoint=endpoint,
            region=cfg.region_name,
            addressing_style=cfg.addressing_style,
            virtual_host_suffix=settings.S3_VIRTUAL_HOST_SUFFIX.strip(),
            access_key_id=first.access_key_id if first else "",
            secret_access_key=first.secret_access_key if first else "",
            credentials=[_cred_out(c) for c in creds],
            default_bucket=names[0] if names else own.name,
            is_admin=False,
            buckets=names,
            bucket_options=options,
            max_upload_mb=cfg.max_upload_size_mb,
            storage_configured=storage_config.is_storage_configured(cfg),
            updated_by=first.updated_by if first else None,
            updated_at=first.updated_at if first else None,
        )
    default_bucket = await bucket_service.get_default_name(session)
    if not default_bucket and storage_config.is_storage_configured(cfg):
        default_bucket = await upload_service.resolve_default_bucket()
    # 只展示管理员在平台里配置并启用的桶（含中文展示名），不暴露后端无关物理桶；
    # 若平台尚未配置任何桶记录，再回退用存储端桶列表供参考。
    configs = await bucket_service.list_configs(session)
    enabled_rows = {c.name: c for c in configs if c.enabled}
    candidates = [default_bucket, *enabled_rows.keys()] if enabled_rows else [
        default_bucket, *(await _list_bucket_names())
    ]
    names: list[str] = []
    for n in candidates:
        if not n or n in names:
            continue
        if not await bucket_service.is_upload_enabled(session, n):
            continue
        names.append(n)
    options = [
        S3BucketOption(
            name=n,
            label=enabled_rows[n].label if n in enabled_rows else None,
            is_default=n == default_bucket,
        )
        for n in names
    ]
    return S3ConfigOut(
        endpoint=endpoint,
        region=cfg.region_name,
        addressing_style=cfg.addressing_style,
        virtual_host_suffix=settings.S3_VIRTUAL_HOST_SUFFIX.strip(),
        access_key_id=first.access_key_id if first else "",
        secret_access_key=first.secret_access_key if first else "",
        credentials=[_cred_out(c) for c in creds],
        default_bucket=default_bucket,
        is_admin=True,
        buckets=names,
        bucket_options=options,
        max_upload_mb=cfg.max_upload_size_mb,
        storage_configured=storage_config.is_storage_configured(cfg),
        updated_by=first.updated_by if first else None,
        updated_at=first.updated_at if first else None,
    )


@router.get("/keys", response_model=list[S3CredentialOut], summary="列出当前用户自己的 S3 网关密钥")
async def list_gateway_keys(
    current: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    creds = await gateway_service.list_creds(session, current.id)
    return [_cred_out(c) for c in creds]


@router.post("/keys", response_model=S3RotateOut, summary="为当前用户新建一对 S3 网关密钥")
async def create_gateway_key(
    payload: S3KeyIn,
    current: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    cred = await gateway_service.create_credential(
        session, current.id, current.username, payload.name
    )
    log.info("新建 S3 网关密钥 owner=%s ak=%s", current.username, cred.access_key_id)
    return _rotate_out(cred)


@router.post("/keys/{key_id}/rotate", response_model=S3RotateOut, summary="轮换当前用户指定密钥")
async def rotate_gateway_key(
    key_id: str,
    current: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    try:
        cred = await gateway_service.rotate_credential(
            session, current.id, _parse_key_id(key_id), current.username
        )
    except LookupError:
        raise HTTPException(status_code=404, detail="密钥不存在")
    return _rotate_out(cred)


@router.delete("/keys/{key_id}", summary="删除当前用户指定密钥（旧密钥立即失效）")
async def delete_gateway_key(
    key_id: str,
    current: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    try:
        await gateway_service.delete_credential(session, current.id, _parse_key_id(key_id))
    except LookupError:
        raise HTTPException(status_code=404, detail="密钥不存在")
    return {"code": 0, "message": "deleted"}


@router.post(
    "/credentials/rotate",
    response_model=S3RotateOut,
    summary="轮换当前用户最早的一对 S3 网关密钥（兼容旧接口）",
)
async def rotate_gateway_credentials(
    current: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    cred = await gateway_service.rotate_credentials(session, current.id, current.username)
    return _rotate_out(cred)
