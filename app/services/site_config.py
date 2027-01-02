"""站点级配置服务：防盗链、图片处理策略与图片代理（单行表 site_settings）。

与 storage_config 一致：数据库持久化 + 进程内只读缓存，保存后立即生效。
"""
import asyncio
import time
from dataclasses import dataclass, field
from html import escape
from urllib.parse import urlparse

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.base import AsyncSessionLocal
from app.db.models import SiteSetting
from app.utils.log import get_logger
from app.utils.time import now_shanghai

log = get_logger("site-config")

# 图片代理内置压缩预设：选择预设时覆盖下方对应字段，其余字段（后端、缓存等）保持用户设置
PROXY_PRESETS: dict[str, dict] = {
    "balanced": {"format": "auto", "quality": 82, "max_width": 1920, "upscale": False},
    "quality": {"format": "webp", "quality": 92, "max_width": 2560, "upscale": False},
    "traffic": {"format": "webp", "quality": 72, "max_width": 1280, "upscale": False},
    "original": {"format": "original", "quality": 95, "max_width": 0, "upscale": False},
}


@dataclass
class SiteConfig:
    register_enabled: bool = True
    hotlink_enabled: bool = False
    hotlink_allow_empty: bool = True
    hotlink_whitelist: list[str] = field(default_factory=list)
    # 图片处理策略
    image_process_enabled: bool = True
    thumb_max_width: int = 480
    medium_max_width: int = 1280
    compress_enabled: bool = True
    compress_max_width: int = 1920
    compress_quality: int = 82
    # 图片代理（/proxy/plain/...）
    proxy_enabled: bool = True
    proxy_engine: str = "builtin"  # builtin（内置 pyvips/libvips）| imgproxy（外部 imgproxy）
    proxy_preset: str = "balanced"
    proxy_format: str = "auto"  # auto | webp | jpeg | png | original
    proxy_quality: int = 82
    proxy_max_width: int = 1920
    proxy_upscale: bool = False
    proxy_cache_max_age: int = 86400
    proxy_public_base_url: str = ""
    proxy_sign_key: str = ""
    proxy_sign_salt: str = ""
    proxy_imgproxy_url: str = ""
    proxy_imgproxy_key: str = ""
    proxy_imgproxy_salt: str = ""
    # 站点品牌
    site_name: str = "MiniPic"
    site_subtitle: str = "MINIPIC"
    site_subtitle_align: str = "left"  # left | center | right | justify
    site_logo: str = ""
    # 页脚自定义
    site_footer_enabled: bool = True
    site_footer: str = ""
    # 邮件服务（SMTP）
    smtp_enabled: bool = False
    smtp_host: str = ""
    smtp_port: int = 465
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_encryption: str = "ssl"  # ssl | starttls | none
    smtp_from_email: str = ""
    smtp_from_name: str = ""
    # 告警通知
    alert_enabled: bool = False
    alert_webhook_url: str = ""
    alert_email: str = ""
    alert_quota_percent: int = 90
    alert_sync_fail_enabled: bool = True
    alert_min_interval_minutes: int = 30


_current: SiteConfig | None = None
_loaded_at: float = 0.0
_loaded = False


SUBTITLE_ALIGN_VALUES = ("left", "center", "right", "justify")
DEFAULT_SITE_FOOTER = "© {year} MiniPic · {site_name} · 开源共建"
SITE_FOOTER_MAX_LENGTH = 5000


def render_site_footer(cfg: SiteConfig) -> str:
    """渲染页脚模板（支持自定义 HTML）：替换 {year} / {site_name} 占位符，留空回退默认模板。

    返回的 HTML 由前端经 DOMPurify 白名单净化后渲染；站点名称在此做 HTML 转义避免破坏标签结构。
    """
    template = (cfg.site_footer or "").strip() or DEFAULT_SITE_FOOTER
    return (
        template.replace("{year}", str(now_shanghai().year))
        .replace("{site_name}", escape(cfg.site_name or "MiniPic", quote=False))
    )


def normalize_subtitle_align(value: str | None) -> str:
    """副标题对齐方式规范化：仅允许 left/center/right/justify，其余回退 left。"""
    v = (value or "").strip().lower()
    return v if v in SUBTITLE_ALIGN_VALUES else "left"


def normalize_whitelist(text: str | None) -> list[str]:
    """白名单文本（换行/逗号分隔）→ 规范化域名列表。"""
    items: list[str] = []
    for line in (text or "").replace(",", "\n").splitlines():
        v = line.strip().lower()
        if not v:
            continue
        # 允许用户直接粘贴 URL，自动提取 host
        if "://" in v:
            v = (urlparse(v).hostname or "").strip()
        v = v.rstrip("/")
        if v and v not in items:
            items.append(v)
    return items


def _from_row(row: SiteSetting | None) -> SiteConfig:
    if row is None:
        return SiteConfig()
    return SiteConfig(
        register_enabled=bool(row.register_enabled) if row.register_enabled is not None else True,
        hotlink_enabled=bool(row.hotlink_enabled),
        hotlink_allow_empty=bool(row.hotlink_allow_empty),
        hotlink_whitelist=normalize_whitelist(row.hotlink_whitelist),
        image_process_enabled=bool(row.image_process_enabled),
        thumb_max_width=int(row.thumb_max_width or 480),
        medium_max_width=int(row.medium_max_width or 1280),
        compress_enabled=bool(row.compress_enabled),
        compress_max_width=int(row.compress_max_width or 1920),
        compress_quality=int(row.compress_quality or 82),
        proxy_enabled=bool(row.proxy_enabled) if row.proxy_enabled is not None else True,
        proxy_engine=(row.proxy_engine or "builtin"),
        proxy_preset=(row.proxy_preset or "balanced"),
        proxy_format=(row.proxy_format or "auto"),
        proxy_quality=int(row.proxy_quality if row.proxy_quality is not None else 82),
        proxy_max_width=int(
            row.proxy_max_width if row.proxy_max_width is not None else 1920
        ),
        proxy_upscale=bool(row.proxy_upscale),
        proxy_cache_max_age=int(
            row.proxy_cache_max_age if row.proxy_cache_max_age is not None else 86400
        ),
        proxy_public_base_url=(row.proxy_public_base_url or "").strip(),
        proxy_sign_key=(row.proxy_sign_key or "").strip(),
        proxy_sign_salt=(row.proxy_sign_salt or "").strip(),
        proxy_imgproxy_url=(row.proxy_imgproxy_url or "").strip(),
        proxy_imgproxy_key=(row.proxy_imgproxy_key or "").strip(),
        proxy_imgproxy_salt=(row.proxy_imgproxy_salt or "").strip(),
        site_name=(row.site_name or "").strip() or "MiniPic",
        site_subtitle=(row.site_subtitle or "").strip() or "MINIPIC",
        site_subtitle_align=normalize_subtitle_align(row.site_subtitle_align),
        site_logo=(row.site_logo or "").strip(),
        site_footer_enabled=bool(row.site_footer_enabled) if row.site_footer_enabled is not None else True,
        site_footer=(row.site_footer or "").strip(),
        smtp_enabled=bool(row.smtp_enabled),
        smtp_host=(row.smtp_host or "").strip(),
        smtp_port=int(row.smtp_port or 465),
        smtp_username=(row.smtp_username or "").strip(),
        smtp_password=row.smtp_password or "",
        smtp_encryption=(row.smtp_encryption or "ssl").strip().lower(),
        smtp_from_email=(row.smtp_from_email or "").strip(),
        smtp_from_name=(row.smtp_from_name or "").strip(),
        alert_enabled=bool(row.alert_enabled),
        alert_webhook_url=(row.alert_webhook_url or "").strip(),
        alert_email=(row.alert_email or "").strip(),
        alert_quota_percent=int(row.alert_quota_percent or 90),
        alert_sync_fail_enabled=bool(row.alert_sync_fail_enabled)
        if row.alert_sync_fail_enabled is not None
        else True,
        alert_min_interval_minutes=int(row.alert_min_interval_minutes or 30),
    )


def email_verify_enabled(cfg: SiteConfig | None = None) -> bool:
    """邮箱注册验证是否生效：SMTP 已启用且主机、发件邮箱已配置。"""
    cfg = cfg or get_site_config()
    return bool(cfg.smtp_enabled and cfg.smtp_host.strip() and cfg.smtp_from_email.strip())


def apply_proxy_preset(cfg: SiteConfig) -> None:
    """按预设覆盖压缩策略字段（preset=custom 或未知预设时不处理）。"""
    preset = PROXY_PRESETS.get(cfg.proxy_preset or "")
    if not preset:
        return
    cfg.proxy_format = preset["format"]
    cfg.proxy_quality = int(preset["quality"])
    cfg.proxy_max_width = int(preset["max_width"])
    cfg.proxy_upscale = bool(preset["upscale"])


def get_site_config() -> SiteConfig:
    global _current
    if _current is None:
        _current = SiteConfig()
    return _current


async def load_site_config() -> SiteConfig:
    global _current, _loaded_at, _loaded
    async with AsyncSessionLocal() as session:
        row = await session.get(SiteSetting, 1)
        _current = _from_row(row)
    _loaded_at = time.monotonic()
    _loaded = True
    return _current


async def refresh_if_stale() -> None:
    """多实例配置刷新：超过 CONFIG_CACHE_TTL_SECONDS 后从数据库重新读取。

    加锁单飞：TTL 过期瞬间大量并发请求只会有一个真正回源数据库，其余等待后
    直接复用刷新结果，避免高并发下的缓存击穿把连接池打满。
    """
    global _current, _loaded_at, _loaded
    if not _loaded:
        return
    ttl = float(getattr(settings, "CONFIG_CACHE_TTL_SECONDS", 5) or 0)
    if ttl <= 0 or time.monotonic() - _loaded_at < ttl:
        return
    lock = _refresh_locks.get(id(asyncio.get_running_loop()))
    if lock is None:
        lock = asyncio.Lock()
        _refresh_locks[id(asyncio.get_running_loop())] = lock
    async with lock:
        if time.monotonic() - _loaded_at < ttl:
            return
        try:
            async with AsyncSessionLocal() as session:
                row = await session.get(SiteSetting, 1)
                _current = _from_row(row)
            _loaded_at = time.monotonic()
        except Exception as e:
            log.debug("刷新站点配置缓存失败：%s", e)


_refresh_locks: dict[int, asyncio.Lock] = {}


async def get_site_row(session: AsyncSession) -> SiteSetting | None:
    return await session.get(SiteSetting, 1)


async def update_site_config(
    session: AsyncSession, cfg: SiteConfig, operator: str
) -> SiteSetting:
    global _current
    apply_proxy_preset(cfg)
    row = await session.get(SiteSetting, 1)
    if row is None:
        row = SiteSetting(id=1)
        session.add(row)
    row.register_enabled = 1 if cfg.register_enabled else 0
    row.hotlink_enabled = 1 if cfg.hotlink_enabled else 0
    row.hotlink_allow_empty = 1 if cfg.hotlink_allow_empty else 0
    row.hotlink_whitelist = "\n".join(cfg.hotlink_whitelist)
    row.image_process_enabled = 1 if cfg.image_process_enabled else 0
    row.thumb_max_width = int(cfg.thumb_max_width)
    row.medium_max_width = int(cfg.medium_max_width)
    row.compress_enabled = 1 if cfg.compress_enabled else 0
    row.compress_max_width = int(cfg.compress_max_width)
    row.compress_quality = int(cfg.compress_quality)
    row.proxy_enabled = 1 if cfg.proxy_enabled else 0
    row.proxy_engine = cfg.proxy_engine or "builtin"
    row.proxy_preset = cfg.proxy_preset or "balanced"
    row.proxy_format = cfg.proxy_format or "auto"
    row.proxy_quality = int(cfg.proxy_quality)
    row.proxy_max_width = int(cfg.proxy_max_width)
    row.proxy_upscale = 1 if cfg.proxy_upscale else 0
    row.proxy_cache_max_age = int(cfg.proxy_cache_max_age)
    row.proxy_public_base_url = (cfg.proxy_public_base_url or "").strip()
    row.proxy_sign_key = (cfg.proxy_sign_key or "").strip()
    row.proxy_sign_salt = (cfg.proxy_sign_salt or "").strip()
    row.proxy_imgproxy_url = (cfg.proxy_imgproxy_url or "").strip()
    row.proxy_imgproxy_key = (cfg.proxy_imgproxy_key or "").strip()
    row.proxy_imgproxy_salt = (cfg.proxy_imgproxy_salt or "").strip()
    row.site_name = (cfg.site_name or "").strip() or "MiniPic"
    row.site_subtitle = (cfg.site_subtitle or "").strip() or "MINIPIC"
    row.site_subtitle_align = normalize_subtitle_align(cfg.site_subtitle_align)
    row.site_logo = (cfg.site_logo or "").strip()
    row.site_footer_enabled = 1 if cfg.site_footer_enabled else 0
    row.site_footer = (cfg.site_footer or "").strip()
    row.smtp_enabled = 1 if cfg.smtp_enabled else 0
    row.smtp_host = (cfg.smtp_host or "").strip()
    row.smtp_port = int(cfg.smtp_port or 465)
    row.smtp_username = (cfg.smtp_username or "").strip()
    row.smtp_password = cfg.smtp_password or ""
    row.smtp_encryption = (cfg.smtp_encryption or "ssl").strip().lower()
    row.smtp_from_email = (cfg.smtp_from_email or "").strip()
    row.smtp_from_name = (cfg.smtp_from_name or "").strip()
    row.alert_enabled = 1 if cfg.alert_enabled else 0
    row.alert_webhook_url = (cfg.alert_webhook_url or "").strip()
    row.alert_email = (cfg.alert_email or "").strip()
    row.alert_quota_percent = max(1, min(int(cfg.alert_quota_percent or 90), 100))
    row.alert_sync_fail_enabled = 1 if cfg.alert_sync_fail_enabled else 0
    row.alert_min_interval_minutes = max(0, int(cfg.alert_min_interval_minutes or 0))
    row.updated_by = operator
    row.updated_at = now_shanghai()
    await session.commit()
    await session.refresh(row)
    _current = _from_row(row)
    _loaded_at = time.monotonic()
    log.info(
        "更新站点配置 operator=%s hotlink=%s image_process=%s compress=%s proxy=%s/%s(%s)",
        operator, cfg.hotlink_enabled, cfg.image_process_enabled, cfg.compress_enabled,
        cfg.proxy_enabled, cfg.proxy_engine, cfg.proxy_preset,
    )
    return row


def _host_matches(host: str, pattern: str) -> bool:
    host = host.lower().rstrip(".")
    pattern = pattern.lower().strip().rstrip("/")
    if not pattern:
        return False
    if pattern.startswith("*."):
        suffix = pattern[1:]  # ".example.com"
        return host.endswith(suffix) or host == pattern[2:]
    return host == pattern or host.endswith("." + pattern)


def is_referer_allowed(
    referer: str | None, request_host: str | None, cfg: SiteConfig | None = None
) -> bool:
    """防盗链判定：未开启直接放行；开启后按 Referer 白名单判断。

    - 同源请求（Referer host == 当前服务 host）始终放行，避免站内预览被误伤
    - Referer 为空：由 allow_empty 决定（允许直接浏览器打开/无 Referer 客户端）
    - 白名单支持 example.com（含子域）与 *.example.com
    """
    cfg = cfg or get_site_config()
    if not cfg.hotlink_enabled:
        return True
    if not referer:
        return cfg.hotlink_allow_empty
    host = (urlparse(referer).hostname or "").lower()
    if not host:
        return cfg.hotlink_allow_empty
    if request_host and host == request_host.lower():
        return True
    return any(_host_matches(host, p) for p in cfg.hotlink_whitelist)
