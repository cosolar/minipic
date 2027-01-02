"""存储桶管理（平台统一，仅管理员）：合并平台存储端的真实桶、本地业务配置与元数据统计。

管理员配置的平台对象存储供所有用户共用，存储桶的新增、默认桶与上传开关由管理员统一维护。
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients import rustfs
from app.db.base import get_session
from app.db.models import RustfsMetaData, User
from app.routers.settings import require_admin
from app.schemas.bucket import BucketCreateIn, BucketOut, BucketUpdateIn
from app.services import audit_service, bucket_service
from app.utils.bucket import is_personal_bucket_name, normalize_bucket_alias
from app.utils.log import get_logger
from app.utils.url import validate_bucket_name

log = get_logger("buckets")

router = APIRouter(prefix="/api/buckets", tags=["buckets"])


async def _file_stats(session: AsyncSession) -> dict[str, tuple[int, int]]:
    rows = (
        await session.execute(
            select(
                RustfsMetaData.bucket,
                func.count(),
                func.coalesce(func.sum(RustfsMetaData.size), 0),
            )
            .where(RustfsMetaData.status == 1)
            .group_by(RustfsMetaData.bucket)
        )
    ).all()
    return {b: (int(c or 0), int(s or 0)) for b, c, s in rows}


@router.get("", response_model=list[BucketOut], summary="列出当前用户的存储桶（含本地配置与用量）")
async def list_buckets(
    current: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    configs = {c.name: c for c in await bucket_service.list_configs(session, current.id)}
    storage_ok = True
    storage_names: list[str] = []
    try:
        storage_names = [
            b["name"] for b in await rustfs.list_buckets(owner_id=current.id) if b.get("name")
        ]
    except Exception as e:
        storage_ok = False
        log.warning(
            "读取存储端桶列表失败 owner_id=%s，仅展示本地配置与元数据：%s", current.id, e
        )

    stats = await _file_stats(session)
    ordered: list[str] = []
    seen: set[str] = set()
    # 个人专属桶（u{雪花ID}）由系统按用户维护，不出现在管理员的存储桶管理中
    for name in [*storage_names, *configs.keys(), *stats.keys()]:
        if name in seen or is_personal_bucket_name(name):
            continue
        ordered.append(name)
        seen.add(name)

    result: list[BucketOut] = []
    for name in ordered:
        cfg = configs.get(name)
        count, size = stats.get(name, (0, 0))
        result.append(
            BucketOut(
                name=name,
                label=cfg.label if cfg else None,
                purpose=cfg.purpose if cfg else None,
                is_default=bool(cfg.is_default) if cfg else False,
                enabled=bool(cfg.enabled) if cfg else True,
                has_config=cfg is not None,
                exists=(name in storage_names) if storage_ok else True,
                file_count=count,
                total_size=size,
                created_at=cfg.created_at if cfg else None,
                updated_at=cfg.updated_at if cfg else None,
            )
        )
    return result


@router.post("", response_model=BucketOut, summary="在本人存储端创建存储桶并登记本地配置")
async def create_bucket(
    payload: BucketCreateIn,
    current: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    try:
        name = validate_bucket_name(payload.name)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if is_personal_bucket_name(name):
        raise HTTPException(status_code=400, detail="u{用户ID} 形式的名称保留给个人专属桶，请换一个桶名")
    if await bucket_service.get_config(session, name, current.id):
        raise HTTPException(status_code=409, detail=f"存储桶配置已存在：{name}")
    try:
        await rustfs.create_bucket(name, owner_id=current.id)
    except HTTPException as e:
        if e.status_code == 409:
            raise HTTPException(status_code=409, detail=f"存储桶已存在：{name}")
        raise
    cfg = await bucket_service.upsert_config(
        session,
        name=name,
        owner_id=current.id,
        label=payload.label,
        purpose=payload.purpose,
        is_default=payload.is_default,
        enabled=True,
        operator=current.username,
    )
    log.info("创建存储桶 owner_id=%s bucket=%s operator=%s", current.id, name, current.username)
    audit_service.record_async(
        user_id=current.id, username=current.username,
        action="bucket.create", target=name, detail=f"default={payload.is_default}",
    )
    return BucketOut(
        name=name,
        label=cfg.label,
        purpose=cfg.purpose,
        is_default=bool(cfg.is_default),
        enabled=bool(cfg.enabled),
        has_config=True,
        exists=True,
        created_at=cfg.created_at,
        updated_at=cfg.updated_at,
    )


@router.put("/{name}", response_model=BucketOut, summary="修改当前用户的存储桶本地配置")
async def update_bucket_settings(
    name: str,
    payload: BucketUpdateIn,
    current: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    try:
        name = validate_bucket_name(name)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if is_personal_bucket_name(name):
        raise HTTPException(status_code=403, detail="个人专属桶由系统自动维护，不能手动修改")
    cfg = await bucket_service.upsert_config(
        session,
        name=name,
        owner_id=current.id,
        label=payload.label,
        purpose=payload.purpose,
        is_default=payload.is_default,
        enabled=payload.enabled,
        operator=current.username,
    )
    log.info("更新存储桶配置 owner_id=%s bucket=%s operator=%s", current.id, name, current.username)
    audit_service.record_async(
        user_id=current.id, username=current.username,
        action="bucket.update", target=name, detail=f"enabled={payload.enabled} default={payload.is_default}",
    )
    stats = await _file_stats(session)
    count, size = stats.get(name, (0, 0))
    return BucketOut(
        name=name,
        label=cfg.label,
        purpose=cfg.purpose,
        is_default=bool(cfg.is_default),
        enabled=bool(cfg.enabled),
        has_config=True,
        exists=True,
        file_count=count,
        total_size=size,
        created_at=cfg.created_at,
        updated_at=cfg.updated_at,
    )


@router.delete("/{name}", summary="移除当前用户的存储桶本地配置（不删除存储端桶与对象）")
async def delete_bucket_config(
    name: str,
    current: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    if is_personal_bucket_name(normalize_bucket_alias(name)):
        raise HTTPException(status_code=403, detail="个人专属桶由系统自动维护，不能移除")
    cfg = await bucket_service.get_config(session, name, current.id)
    if not cfg:
        raise HTTPException(status_code=404, detail="存储桶配置不存在")
    await bucket_service.delete_config(session, cfg)
    log.info("移除存储桶配置 owner_id=%s bucket=%s operator=%s", current.id, name, current.username)
    return {"code": 0, "message": "deleted"}
