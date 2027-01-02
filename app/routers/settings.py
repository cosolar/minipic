from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.base import get_session
from app.db.models import User
from app.routers.auth import get_current_user
from app.schemas.settings import (
    EmailTestIn,
    SiteSettingsIn,
    SiteSettingsOut,
    StorageSettingsIn,
    StorageSettingsOut,
    StorageTestIn,
    StorageTestOut,
)
from app.services import audit_service, imaging, mail_service, site_config, storage_config
from app.services.storage_config import StorageConfig
from app.utils.log import get_logger

log = get_logger("settings")

router = APIRouter(prefix="/api/settings", tags=["settings"])
# 无需登录的公开站点信息（网站名称 / Logo / 是否启用邮箱验证码注册）
public_router = APIRouter(prefix="/api/site", tags=["site"])


def require_admin(current: User = Depends(get_current_user)) -> User:
    """管理员角色校验。"""
    if current.role != "admin":
        log.warning("管理员接口访问被拒：权限不足 username=%s", current.username)
        raise HTTPException(status_code=403, detail="仅管理员可访问")
    return current


def _to_out(row, cfg: StorageConfig) -> StorageSettingsOut:
    return StorageSettingsOut(
        protocol=cfg.protocol,
        endpoint_url=cfg.endpoint_url,
        access_key_id=cfg.access_key_id,
        secret_access_key_set=bool(cfg.secret_access_key),
        region_name=cfg.region_name,
        acl=cfg.acl,
        addressing_style=cfg.addressing_style,
        output_url_pattern=cfg.output_url_pattern,
        upload_path_pattern=cfg.upload_path_pattern,
        quota_gb=cfg.quota_gb,
        max_upload_size_mb=cfg.max_upload_size_mb,
        configured=storage_config.is_storage_configured(cfg),
        updated_by=row.updated_by if row else None,
        updated_at=row.updated_at if row else None,
    )


def _merge_secret(payload: StorageConfig, saved: StorageConfig) -> StorageConfig:
    """Secret 留空时沿用已保存值，避免前端无法回显明文导致保存时被清空。"""
    if not (payload.secret_access_key or "").strip():
        payload.secret_access_key = saved.secret_access_key
    else:
        payload.secret_access_key = payload.secret_access_key.strip()
    payload.endpoint_url = (payload.endpoint_url or "").strip()
    payload.access_key_id = (payload.access_key_id or "").strip()
    payload.region_name = (payload.region_name or "us-east-1").strip()
    payload.protocol = (payload.protocol or "s3").strip()
    return payload


@router.get(
    "/storage",
    response_model=StorageSettingsOut,
    summary="获取平台对象存储配置（Secret 不回传明文，仅管理员）",
)
async def get_storage_settings(
    _: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    row = await storage_config.get_storage_row(session)
    cfg = storage_config.get_storage_config()
    return _to_out(row, cfg)


@router.put(
    "/storage",
    response_model=StorageSettingsOut,
    summary="保存平台对象存储配置并立即生效（仅管理员）",
)
async def save_storage_settings(
    payload: StorageSettingsIn,
    current: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    saved = storage_config.get_storage_config()
    cfg = _merge_secret(
        StorageConfig(
            protocol=payload.protocol,
            endpoint_url=payload.endpoint_url,
            access_key_id=payload.access_key_id,
            secret_access_key=payload.secret_access_key,
            region_name=payload.region_name,
            acl=payload.acl,
            addressing_style=payload.addressing_style,
            output_url_pattern=payload.output_url_pattern,
            upload_path_pattern=payload.upload_path_pattern,
            quota_gb=payload.quota_gb,
            max_upload_size_mb=payload.max_upload_size_mb,
        ),
        saved,
    )
    errors = storage_config.validate_storage_config(cfg)
    if errors:
        raise HTTPException(status_code=400, detail="；".join(errors))
    row = await storage_config.update_storage_config(session, current.id, cfg, current.username)
    audit_service.record_async(
        user_id=current.id,
        username=current.username,
        action="settings.storage",
        target="storage_settings",
        detail=f"endpoint={cfg.endpoint_url} region={cfg.region_name} quota_gb={cfg.quota_gb}",
    )
    return _to_out(row, cfg)


@router.post(
    "/storage/test",
    response_model=StorageTestOut,
    summary="测试平台存储连接（可测试未保存的表单配置，仅管理员）",
)
async def test_storage_settings(
    payload: StorageTestIn,
    _: User = Depends(require_admin),
):
    saved = storage_config.get_storage_config()
    base = StorageConfig(
        protocol=payload.protocol if payload.protocol is not None else saved.protocol,
        endpoint_url=payload.endpoint_url if payload.endpoint_url is not None else saved.endpoint_url,
        access_key_id=payload.access_key_id if payload.access_key_id is not None else saved.access_key_id,
        secret_access_key=payload.secret_access_key if payload.secret_access_key is not None else saved.secret_access_key,
        region_name=payload.region_name if payload.region_name is not None else saved.region_name,
        acl=payload.acl if payload.acl is not None else saved.acl,
        addressing_style=payload.addressing_style if payload.addressing_style is not None else saved.addressing_style,
        output_url_pattern=payload.output_url_pattern if payload.output_url_pattern is not None else saved.output_url_pattern,
        upload_path_pattern=payload.upload_path_pattern if payload.upload_path_pattern is not None else saved.upload_path_pattern,
        quota_gb=payload.quota_gb if payload.quota_gb is not None else saved.quota_gb,
        max_upload_size_mb=payload.max_upload_size_mb if payload.max_upload_size_mb is not None else saved.max_upload_size_mb,
    )
    cfg = _merge_secret(base, saved)
    errors = storage_config.validate_storage_config(cfg)
    if errors:
        raise HTTPException(status_code=400, detail="；".join(errors))
    return StorageTestOut(**await storage_config.test_storage_connection(cfg))


def _site_out(row) -> SiteSettingsOut:
    cfg = site_config.get_site_config()
    return SiteSettingsOut(
        register_enabled=cfg.register_enabled,
        hotlink_enabled=cfg.hotlink_enabled,
        hotlink_allow_empty=cfg.hotlink_allow_empty,
        hotlink_whitelist=cfg.hotlink_whitelist,
        image_process_enabled=cfg.image_process_enabled,
        thumb_max_width=cfg.thumb_max_width,
        medium_max_width=cfg.medium_max_width,
        compress_enabled=cfg.compress_enabled,
        compress_max_width=cfg.compress_max_width,
        compress_quality=cfg.compress_quality,
        proxy_enabled=cfg.proxy_enabled,
        proxy_engine=cfg.proxy_engine,
        proxy_preset=cfg.proxy_preset,
        proxy_format=cfg.proxy_format,
        proxy_quality=cfg.proxy_quality,
        proxy_max_width=cfg.proxy_max_width,
        proxy_upscale=cfg.proxy_upscale,
        proxy_cache_max_age=cfg.proxy_cache_max_age,
        proxy_public_base_url=cfg.proxy_public_base_url,
        proxy_sign_key=cfg.proxy_sign_key,
        proxy_sign_salt=cfg.proxy_sign_salt,
        proxy_imgproxy_url=cfg.proxy_imgproxy_url,
        proxy_imgproxy_key=cfg.proxy_imgproxy_key,
        proxy_imgproxy_salt=cfg.proxy_imgproxy_salt,
        site_name=cfg.site_name,
        site_subtitle=cfg.site_subtitle,
        site_subtitle_align=cfg.site_subtitle_align,
        site_logo=cfg.site_logo,
        site_footer_enabled=cfg.site_footer_enabled,
        site_footer=cfg.site_footer,
        smtp_enabled=cfg.smtp_enabled,
        smtp_host=cfg.smtp_host,
        smtp_port=cfg.smtp_port,
        smtp_username=cfg.smtp_username,
        smtp_password_set=bool(cfg.smtp_password),
        smtp_encryption=cfg.smtp_encryption,
        smtp_from_email=cfg.smtp_from_email,
        smtp_from_name=cfg.smtp_from_name,
        alert_enabled=cfg.alert_enabled,
        alert_webhook_url=cfg.alert_webhook_url,
        alert_email=cfg.alert_email,
        alert_quota_percent=cfg.alert_quota_percent,
        alert_sync_fail_enabled=cfg.alert_sync_fail_enabled,
        alert_min_interval_minutes=cfg.alert_min_interval_minutes,
        email_verify_enabled=site_config.email_verify_enabled(cfg),
        proxy_presets=site_config.PROXY_PRESETS,
        image_engine=imaging.engine_info(),
        updated_by=row.updated_by if row else None,
        updated_at=row.updated_at if row else None,
    )


@router.get(
    "/site",
    response_model=SiteSettingsOut,
    summary="获取站点图床策略（防盗链等）",
)
async def get_site_settings(
    _: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    row = await site_config.get_site_row(session)
    return _site_out(row)


@router.put(
    "/site",
    response_model=SiteSettingsOut,
    summary="保存站点图床策略并立即生效",
)
async def save_site_settings(
    payload: SiteSettingsIn,
    current: User = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    saved = site_config.get_site_config()
    site_logo = payload.site_logo.strip()
    if site_logo and not site_logo.startswith(("data:image/", "http://", "https://", "/")):
        raise HTTPException(status_code=400, detail="Logo 需为上传的图片或 http(s) 图片地址")
    smtp_password = (
        payload.smtp_password.strip() if payload.smtp_password else saved.smtp_password
    )
    cfg = site_config.SiteConfig(
        register_enabled=payload.register_enabled,
        hotlink_enabled=payload.hotlink_enabled,
        hotlink_allow_empty=payload.hotlink_allow_empty,
        hotlink_whitelist=site_config.normalize_whitelist("\n".join(payload.hotlink_whitelist)),
        image_process_enabled=payload.image_process_enabled,
        thumb_max_width=payload.thumb_max_width,
        medium_max_width=payload.medium_max_width,
        compress_enabled=payload.compress_enabled,
        compress_max_width=payload.compress_max_width,
        compress_quality=payload.compress_quality,
        proxy_enabled=payload.proxy_enabled,
        proxy_engine=payload.proxy_engine,
        proxy_preset=payload.proxy_preset,
        proxy_format=payload.proxy_format,
        proxy_quality=payload.proxy_quality,
        proxy_max_width=payload.proxy_max_width,
        proxy_upscale=payload.proxy_upscale,
        proxy_cache_max_age=payload.proxy_cache_max_age,
        proxy_public_base_url=payload.proxy_public_base_url.strip().rstrip("/"),
        proxy_sign_key=payload.proxy_sign_key.strip(),
        proxy_sign_salt=payload.proxy_sign_salt.strip(),
        proxy_imgproxy_url=payload.proxy_imgproxy_url.strip().rstrip("/"),
        proxy_imgproxy_key=payload.proxy_imgproxy_key.strip(),
        proxy_imgproxy_salt=payload.proxy_imgproxy_salt.strip(),
        site_name=payload.site_name.strip() or "MiniPic",
        site_subtitle=payload.site_subtitle.strip() or "MINIPIC",
        site_subtitle_align=site_config.normalize_subtitle_align(payload.site_subtitle_align),
        site_logo=site_logo,
        site_footer_enabled=payload.site_footer_enabled,
        site_footer=payload.site_footer.strip(),
        smtp_enabled=payload.smtp_enabled,
        smtp_host=payload.smtp_host.strip(),
        smtp_port=payload.smtp_port,
        smtp_username=payload.smtp_username.strip(),
        smtp_password=smtp_password,
        smtp_encryption=payload.smtp_encryption,
        smtp_from_email=payload.smtp_from_email.strip(),
        smtp_from_name=payload.smtp_from_name.strip(),
        alert_enabled=payload.alert_enabled,
        alert_webhook_url=payload.alert_webhook_url.strip(),
        alert_email=payload.alert_email.strip(),
        alert_quota_percent=payload.alert_quota_percent,
        alert_sync_fail_enabled=payload.alert_sync_fail_enabled,
        alert_min_interval_minutes=payload.alert_min_interval_minutes,
    )
    if cfg.proxy_engine == "imgproxy":
        if not cfg.proxy_imgproxy_url:
            raise HTTPException(status_code=400, detail="外部 imgproxy 引擎需要填写 imgproxy 地址")
        if not cfg.proxy_imgproxy_url.startswith(("http://", "https://")):
            raise HTTPException(status_code=400, detail="imgproxy 地址需以 http:// 或 https:// 开头")
    if cfg.proxy_public_base_url and not cfg.proxy_public_base_url.startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="对外访问地址需以 http:// 或 https:// 开头")
    smtp_errors = _smtp_errors(cfg)
    if smtp_errors:
        raise HTTPException(status_code=400, detail="；".join(smtp_errors))
    if cfg.alert_enabled:
        if cfg.alert_webhook_url and not cfg.alert_webhook_url.startswith(("http://", "https://")):
            raise HTTPException(status_code=400, detail="告警 Webhook 地址需以 http:// 或 https:// 开头")
        if cfg.alert_email and "@" not in cfg.alert_email:
            raise HTTPException(status_code=400, detail="告警邮箱格式不正确")
        if not cfg.alert_webhook_url and not cfg.alert_email:
            raise HTTPException(status_code=400, detail="开启告警需至少填写 Webhook 地址或告警邮箱")
    row = await site_config.update_site_config(session, cfg, current.username)
    audit_service.record_async(
        user_id=current.id,
        username=current.username,
        action="settings.site",
        target="site_settings",
        detail=(
            f"hotlink={cfg.hotlink_enabled} register={cfg.register_enabled} "
            f"image_process={cfg.image_process_enabled} proxy={cfg.proxy_enabled} "
            f"alert={cfg.alert_enabled}"
        ),
    )
    return _site_out(row)


def _smtp_errors(cfg: site_config.SiteConfig) -> list[str]:
    """邮件服务配置校验：仅开启时要求关键字段完整。"""
    if not cfg.smtp_enabled:
        return []
    errors: list[str] = []
    if not cfg.smtp_host:
        errors.append("开启邮件服务需填写 SMTP 主机")
    if not cfg.smtp_from_email or "@" not in cfg.smtp_from_email:
        errors.append("请填写正确的发件邮箱")
    if cfg.smtp_encryption not in ("ssl", "starttls", "none"):
        errors.append("加密方式仅支持 ssl / starttls / none")
    return errors


@router.post("/email/test", summary="发送测试邮件（仅管理员）")
async def test_email_settings(
    payload: EmailTestIn,
    _: User = Depends(require_admin),
):
    cfg = site_config.get_site_config()
    if not cfg.smtp_enabled:
        raise HTTPException(status_code=400, detail="请先开启邮件服务并保存配置")
    errors = _smtp_errors(cfg)
    if errors:
        raise HTTPException(status_code=400, detail="；".join(errors))
    to_email = payload.to_email.strip()
    if "@" not in to_email:
        raise HTTPException(status_code=400, detail="收件邮箱格式不正确")
    try:
        await mail_service.send_test_mail(cfg, to_email)
    except Exception as e:
        log.warning("测试邮件发送失败 to=%s error=%s", to_email, e)
        raise HTTPException(status_code=502, detail=f"测试邮件发送失败：{e}")
    return {"ok": True, "message": "测试邮件已发送"}


@public_router.get("/info", summary="公开站点信息（名称、Logo、页脚、邮箱注册开关）")
async def get_public_site_info():
    cfg = site_config.get_site_config()
    return {
        "site_name": cfg.site_name,
        "site_subtitle": cfg.site_subtitle,
        "site_subtitle_align": cfg.site_subtitle_align,
        "site_logo": cfg.site_logo,
        "site_footer_enabled": cfg.site_footer_enabled,
        "site_footer": cfg.site_footer,
        "site_footer_text": site_config.render_site_footer(cfg) if cfg.site_footer_enabled else "",
        "email_verify_enabled": site_config.email_verify_enabled(cfg),
        "register_enabled": cfg.register_enabled,
        "captcha_enabled": settings.CAPTCHA_ENABLED,
    }
