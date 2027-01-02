import hmac
import time
import traceback
import webbrowser
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.exception_handlers import http_exception_handler as default_http_exception_handler
from fastapi.exception_handlers import (
    request_validation_exception_handler as default_validation_exception_handler,
)
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.gzip import GZipMiddleware as StarletteGZipMiddleware

from app.auth.security import hash_password
from app.config import settings
from app.db.base import AsyncSessionLocal, engine, init_models
from app.db.models import User
from app.routers import (
    albums,
    audit,
    auth,
    buckets,
    dashboard,
    files,
    proxy,
    public,
    s3,
    s3_admin,
    short_links,
    sync,
    tokens,
    tools,
    users,
    v1,
)
from app.routers import settings as settings_router
from app.services import (
    audit_service,
    file_sync_service,
    gateway_service,
    imaging,
    scheduler,
    site_config,
    storage_config,
)
from app.utils.ip import client_ip
from app.utils.log import get_logger, setup_logging
from app.utils.public_url import (
    request_origin,
    reset_request_origin,
    set_request_origin,
)
from app.utils.snowflake import gen_id

log = get_logger("main")


def _ensure_required_secrets() -> None:
    """启动前校验必填凭据；缺失直接终止启动。

    源码不再内置任何默认密钥：一旦内置，进版本库即等于对所有人公开。
    因此这里不做“告警后继续运行”，而是 fail-fast，强制通过 .env / 环境变量提供。
    """
    missing = settings.missing_required_secrets()
    if not missing:
        return

    log.error(
        "配置缺失：以下必填项未提供或不合规，服务拒绝启动。请复制 .env.example 为 .env 并填写：%s",
        ", ".join(missing),
    )
    raise SystemExit(1)


async def seed_admin() -> None:
    """库内无用户时，用初始管理员配置创建一个管理员账号。"""
    async with AsyncSessionLocal() as session:
        count = await session.execute(select(func.count()).select_from(User))
        if count.scalar_one() == 0:
            session.add(
            User(
                id=gen_id(),
                username=settings.INIT_ADMIN_USERNAME,
                password_hash=hash_password(settings.INIT_ADMIN_PASSWORD),
                role="admin",
            )
            )
            await session.commit()
            log.info("已用初始配置创建管理员账号 username=%s", settings.INIT_ADMIN_USERNAME)
        else:
            log.info("管理员账号已存在，跳过初始化")


async def backfill_ownership() -> None:
    """历史数据归属回填：把没有归属（owner_id NULL）的文件/相册/存储配置归到平台管理员，
    并把访问统计的 owner_id 从文件记录回填；幂等，失败仅告警不影响启动。"""
    try:
        from sqlalchemy import text

        from app.services import user_service

        async with AsyncSessionLocal() as session:
            admin_id = await user_service.platform_owner_id(session)
            if admin_id is None:
                return
            res1 = await session.execute(
                text("UPDATE rustfs_meta_data SET owner_id = :aid WHERE owner_id IS NULL"),
                {"aid": admin_id},
            )
            res2 = await session.execute(
                text("UPDATE albums SET owner_id = :aid WHERE owner_id IS NULL"),
                {"aid": admin_id},
            )
            res3 = await session.execute(
                text(
                    "UPDATE access_stats_daily SET owner_id = COALESCE("
                    "(SELECT owner_id FROM rustfs_meta_data "
                    "WHERE rustfs_meta_data.id = access_stats_daily.file_id), 0) "
                    "WHERE owner_id IS NULL OR owner_id = 0"
                )
            )
            res4 = await session.execute(
                text("UPDATE storage_settings SET owner_id = :aid WHERE owner_id IS NULL"),
                {"aid": admin_id},
            )
            res5 = await session.execute(
                text("UPDATE storage_buckets SET owner_id = :aid WHERE owner_id IS NULL"),
                {"aid": admin_id},
            )
            await session.commit()
            total = sum((r.rowcount or 0) for r in (res1, res2, res3, res4, res5))
            if total:
                log.info(
                    "归属回填完成 admin_id=%s files=%s albums=%s stats=%s "
                    "storage_settings=%s storage_buckets=%s",
                    admin_id, res1.rowcount, res2.rowcount, res3.rowcount,
                    res4.rowcount, res5.rowcount,
                )
    except Exception:
        log.exception("归属回填失败（不影响启动）")


async def backfill_personal_buckets() -> None:
    """为存量普通用户补齐专属存储桶 `u{雪花ID}`（幂等，失败仅告警不影响启动）。"""
    try:
        from app.db.models import User
        from app.services import user_bucket_service

        async with AsyncSessionLocal() as session:
            rows = await session.execute(select(User.id).where(User.role != "admin"))
            uids = [r[0] for r in rows.all()]
            for uid in uids:
                try:
                    # 仅补本地配置，物理桶在用户首次上传/S3 接入时按需创建
                    await user_bucket_service.ensure_personal_bucket(
                        session, uid, create_remote=False
                    )
                except Exception as e:
                    log.warning("补齐用户专属桶失败 user_id=%s error=%s", uid, e)
            if uids:
                log.info("普通用户专属桶检查完成 count=%d", len(uids))
    except Exception:
        log.exception("普通用户专属桶补齐失败（不影响启动）")


async def _backfill_missing_md5() -> None:
    """回填老记录缺失的 md5，恢复内容去重能力。

    老版本上传/同步未落 md5 字段，新上传按 (bucket, md5) 去重时查不到
    这些记录，同一张图会被重复入库。分两步：
    1. 单分片 ETag 即内容 MD5，零下载直接补写（覆盖绝大多数记录）；
    2. 剩余记录（多分片 ETag / ETag 缺失）从 RustFS 下载对象计算。
    best-effort：任何失败仅记日志，不影响服务启动。
    """
    try:
        async with AsyncSessionLocal() as session:
            filled = await file_sync_service.backfill_md5_from_etag(session)
        if filled:
            log.info("已从 ETag 回填 %d 条历史记录的 md5", filled)
        else:
            log.info("无历史记录需要从 ETag 回填 md5")

        async with AsyncSessionLocal() as session:
            result = await file_sync_service.backfill_md5_from_storage(session)
        if result["filled"] or result["failed"]:
            log.info(
                "md5 下载回填完成 filled=%d failed=%d",
                result["filled"], result["failed"],
            )
    except Exception:
        log.exception("md5 回填失败（不影响启动）")


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    # 先校验凭据再打日志/连库：配置不全时立刻退出，避免连上真实环境却用空密钥运行
    _ensure_required_secrets()
    # 打印当前使用的数据库类型与连接地址（密码已脱敏），便于确认运行环境。
    log.info("数据库初始化：type=%s url=%s", settings.DB_TYPE, engine.url)
    log.info("图片处理后端：%s", imaging.engine_info())
    # 启动时自动建表（开发环境）；生产建议使用 Alembic 迁移
    await init_models()
    # 先确保存在管理员账号，后续存储配置种子与平台级归属都依赖管理员 ID
    await seed_admin()
    # 加载平台统一的对象存储配置：管理员绑定一个 S3 兼容存储供所有用户共用；
    # 无配置时用 .env 的 RUSTFS_* 初始化一次
    await storage_config.load_storage_configs()
    platform_cfg = storage_config.get_storage_config()
    if storage_config.is_storage_configured(platform_cfg):
        log.info(
            "服务启动中 | 平台对象存储 endpoint=%s region=%s",
            platform_cfg.endpoint_url, platform_cfg.region_name,
        )
    else:
        log.warning(
            "平台尚未配置对象存储，请管理员登录后在「系统 → 存储配置 → 存储连接」中完成 S3 存储配置",
        )
    await site_config.load_site_config()
    await gateway_service.load_credentials()
    await backfill_ownership()
    await backfill_personal_buckets()
    # 启动时全量校准存储占用物化表（兼容升级前已有数据）
    try:
        from app.services import usage_service

        async with AsyncSessionLocal() as s:
            await usage_service.refresh_all(s)
    except Exception:
        log.exception("存储占用物化表校准失败（不影响启动）")
    if settings.SCHEDULER_ENABLED:
        await scheduler.start()
    else:
        log.info("定时同步调度器已禁用（SCHEDULER_ENABLED=false）")
    if storage_config.is_storage_configured(platform_cfg):
        await _backfill_missing_md5()
    else:
        log.info("平台存储未配置，跳过 md5 回填")
    if _DOCS_ENABLED:
        log.info("启动完成，接口文档 /docs 已开启")
    else:
        log.info("启动完成（接口文档默认关闭，可通过 API_DOCS_ENABLED=true 开启）")
    yield
    # 先停调度器再关库：避免关闭瞬间仍有任务在派发数据库写入
    await scheduler.stop()
    # 把访问统计内存缓冲中尚未落库的事件刷入数据库
    try:
        from app.services import visit_service

        await visit_service.flush_pending()
    except Exception:
        log.warning("关闭前刷新访问统计缓冲失败", exc_info=True)
    log.info("服务正在关闭")


# 接口文档默认关闭：/docs、/redoc、/openapi.json 会暴露全部内部管理接口与模型结构，
# 仅在明确开启 API_DOCS_ENABLED 时提供。
_DOCS_ENABLED = settings.API_DOCS_ENABLED
app = FastAPI(
    title="MiniPic 图库管理后端",
    version=settings.APP_VERSION,
    lifespan=lifespan,
    docs_url="/docs" if _DOCS_ENABLED else None,
    redoc_url="/redoc" if _DOCS_ENABLED else None,
    openapi_url="/openapi.json" if _DOCS_ENABLED else None,
)

# 开放 API 路径：错误响应统一为 {code, message, data} 结构，与成功响应保持一致
_OPEN_API_PREFIXES = ("/openapi/minipic", "/api/v1/")


def _is_open_api_path(path: str) -> bool:
    return path.startswith(_OPEN_API_PREFIXES)


def _open_api_error(status_code: int, message: str, headers: dict | None = None) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"code": status_code, "message": message, "data": None},
        headers=headers or None,
    )


async def _http_exception_handler(request: Request, exc: StarletteHTTPException):
    """S3 路径返回 XML；开放 API 返回统一错误结构；其余路径走 FastAPI 默认处理。"""
    if request.url.path.startswith("/s3"):
        return await s3.s3_http_exception_handler(request, exc)
    if _is_open_api_path(request.url.path):
        return _open_api_error(
            exc.status_code, str(exc.detail or ""), getattr(exc, "headers", None)
        )
    return await default_http_exception_handler(request, exc)


async def _validation_exception_handler(request: Request, exc: RequestValidationError):
    if _is_open_api_path(request.url.path):
        details = "; ".join(
            f"{'.'.join(str(x) for x in err.get('loc', []))} {err.get('msg', '')}".strip()
            for err in exc.errors()
        )
        return _open_api_error(422, f"请求参数校验失败：{details}"[:500])
    return await default_validation_exception_handler(request, exc)


async def _server_exception_handler(request: Request, exc: Exception):
    """开放 API 的未捕获异常返回统一 JSON；其余路径沿用 S3 处理器（非 S3 原样抛出）。"""
    if _is_open_api_path(request.url.path):
        get_logger("http").error(
            "开放 API 未捕获异常 %s %s\n%s",
            request.method,
            request.url.path,
            traceback.format_exc(),
        )
        return _open_api_error(500, "服务内部错误")
    return await s3.s3_server_exception_handler(request, exc)


# S3 网关的错误响应必须渲染成 S3 标准 XML（AWS SDK 按 XML 解析错误体），
# 不能走 FastAPI 默认 JSON；其余路径（/api、前端）保持默认行为不变。
app.add_exception_handler(StarletteHTTPException, _http_exception_handler)
app.add_exception_handler(RequestValidationError, _validation_exception_handler)
app.add_exception_handler(Exception, _server_exception_handler)

# 允许的跨域来源。默认仅同源（不开放跨域）；前后端分离部署时用
# CORS_ORIGINS 显式列出可信来源，逗号分隔，例如 "https://oss.example.com,http://localhost:5173"。
# 不带凭据的纯同源部署（前端由本服务托管）无需配置。
# 桌面端（Tauri）WebView 的请求来源固定为 tauri.localhost / tauri://localhost，始终放行。
_DESKTOP_ORIGINS = [
    "http://tauri.localhost",
    "https://tauri.localhost",
    "tauri://localhost",
]
_CONFIGURED_CORS_ORIGINS = [o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()]
_CORS_ORIGINS = list(dict.fromkeys([*_DESKTOP_ORIGINS, *_CONFIGURED_CORS_ORIGINS]))

app.add_middleware(
    CORSMiddleware,
    allow_origins=_CORS_ORIGINS,
    allow_methods=["GET", "POST", "PUT", "DELETE", "HEAD", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
    # 图片工坊的处理结果元信息放在 X-Tool-* 响应头，前后端分离部署时需显式放行读取
    expose_headers=[
        "X-Tool-Engine",
        "X-Tool-Format",
        "X-Tool-Ext",
        "X-Tool-Width",
        "X-Tool-Height",
        "X-Tool-Original-Format",
        "X-Tool-Original-Width",
        "X-Tool-Original-Height",
        "X-Tool-Original-Size",
        "X-Tool-Size",
        "X-Tool-Quality",
        "X-Tool-Passthrough",
        "X-Tool-Reason",
    ],
    # 仅在显式配置了来源时才允许携带凭据，避免 "*" + credentials 的组合被浏览器拒绝
    allow_credentials=bool(_CONFIGURED_CORS_ORIGINS),
)

# 媒体/流式响应路径：图片、下载与 S3 对象本身已是压缩格式或大流量二进制，
# 再 gzip 几乎不减小体积，反而占满 CPU 并缓冲整个响应流。
_NO_GZIP_PREFIXES = ("/proxy/", "/f/", "/v/", "/view/", "/s3/", "/api/tools/")
_NO_GZIP_MARKERS = ("/download", "/thumb", "/raw", "/trash-thumb")


class _SmartGZipMiddleware(StarletteGZipMiddleware):
    """只对文本类响应启用 gzip；图片/视频/下载等媒体流直接透传。"""

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            path = scope.get("path", "") or ""
            if path.startswith(_NO_GZIP_PREFIXES) or any(
                m in path for m in _NO_GZIP_MARKERS
            ):
                await self.app(scope, receive, send)
                return
        await super().__call__(scope, receive, send)


# 前端 JS / CSS / JSON 体积较大，开启 gzip 压缩（约 1MB 的入口脚本可压到 300KB 左右）。
# 图片等媒体响应由 _SmartGZipMiddleware 跳过，避免无意义的 CPU 消耗。
app.add_middleware(_SmartGZipMiddleware, minimum_size=1024, compresslevel=5)


# 高频只读请求（静态资源、缩略图、图片代理等）成功访问时降为 DEBUG 级别，
# 避免高并发下每条访问都写日志拖慢事件循环；4xx/5xx 仍按 INFO 记录便于排障。
_QUIET_LOG_PREFIXES = ("/assets/", "/proxy/", "/f/", "/v/", "/view/", "/s3/", "/favicon")
_QUIET_LOG_MARKERS = ("/download", "/thumb", "/raw")


def _quiet_request_log(path: str) -> bool:
    return path.startswith(_QUIET_LOG_PREFIXES) or any(
        m in path for m in _QUIET_LOG_MARKERS
    )


# 全局安全响应头：媒体接口可能已按内容类型设置更严格的 CSP，这里用 setdefault 避免覆盖。
_SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "SAMEORIGIN",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    # 仅限制嵌入与基址/插件，不限制脚本与图片，避免影响自定义页脚、data: 头像等
    "Content-Security-Policy": "frame-ancestors 'self'; base-uri 'self'; object-src 'none'",
}


@app.middleware("http")
async def public_origin_and_security_headers(request: Request, call_next):
    """绑定当前请求的访问域名（用于生成外链）并补充全局安全响应头。"""
    token = set_request_origin(request_origin(request))
    try:
        response = await call_next(request)
    finally:
        reset_request_origin(token)
    for key, value in _SECURITY_HEADERS.items():
        response.headers.setdefault(key, value)
    proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
    if proto == "https" or request.url.scheme == "https":
        response.headers.setdefault(
            "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
        )
    return response


@app.middleware("http")
async def log_requests(request: Request, call_next):
    """记录每个请求的方法、路径、状态码与耗时；异常打印完整堆栈。"""
    start = time.perf_counter()
    try:
        response = await call_next(request)
        cost_ms = (time.perf_counter() - start) * 1000
        http_log = get_logger("http")
        log_fn = (
            http_log.debug
            if response.status_code < 400 and _quiet_request_log(request.url.path)
            else http_log.info
        )
        log_fn(
            '%s %s -> %d (%.1fms) ip=%s',
            request.method,
            request.url.path,
            response.status_code,
            cost_ms,
            client_ip(request),
        )
        return response
    except Exception:
        cost_ms = (time.perf_counter() - start) * 1000
        get_logger("http").error(
            "%s %s 处理异常 (%.1fms)\n%s",
            request.method,
            request.url.path,
            cost_ms,
            traceback.format_exc(),
        )
        raise


@app.middleware("http")
async def audit_scope_middleware(request: Request, call_next):
    """为每个请求初始化审计队列；由请求会话在事务提交/回滚后统一落库。"""
    token, _entries = audit_service.begin_request()
    try:
        response = await call_next(request)
        return response
    finally:
        # 正常路径由 get_session 落库；此处仅清理上下文，避免跨请求串扰
        audit_service.end_request(token)


# S3 Virtual Hosted Style：{bucket}.{S3_VIRTUAL_HOST_SUFFIX}/{key} → /s3/{bucket}/{key}。
# 放在 log_requests 之后注册，使其成为最外层中间件，先完成路径改写再进入路由。
from app.utils.s3_virtual_host import S3VirtualHostMiddleware  # noqa: E402

app.add_middleware(S3VirtualHostMiddleware)

app.include_router(s3.router)
app.include_router(s3_admin.router)
app.include_router(files.router)
app.include_router(auth.router)
app.include_router(sync.router)
app.include_router(settings_router.router)
app.include_router(settings_router.public_router)
app.include_router(tokens.router)
app.include_router(tools.router)
app.include_router(v1.router)
app.include_router(v1.legacy_router)
app.include_router(public.router)
app.include_router(short_links.router)
app.include_router(proxy.router)
app.include_router(dashboard.router)
app.include_router(buckets.router)
app.include_router(albums.albums_router)
app.include_router(albums.favorites_router)
app.include_router(users.router)
app.include_router(audit.router)

# ===== 前端静态资源 =====
# 构建产物目录（vite build 输出到 app/static）
_STATIC_DIR = Path(__file__).resolve().parent / "static"
_INDEX_HTML = _STATIC_DIR / "index.html"


@app.get("/api")
async def api_root():
    """保留纯 API 根路径，方便探测后端是否在线。"""
    body = {"service": "MiniPic", "status": "ok", "version": settings.APP_VERSION}
    if _DOCS_ENABLED:
        body["docs"] = "/docs"
    return body


@app.get("/healthz", summary="存活探针（进程可响应即 200）")
async def healthz():
    return {"status": "ok"}


def _metrics_token_ok(request: Request) -> bool:
    """校验运维指标访问令牌：Authorization: Bearer <token> 或 ?token=<token>。"""
    token = (settings.METRICS_TOKEN or "").strip()
    if not token:
        return True
    auth = request.headers.get("authorization") or ""
    supplied = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
    if not supplied:
        supplied = (request.query_params.get("token") or "").strip()
    return bool(supplied) and hmac.compare_digest(supplied, token)


@app.get("/metrics", include_in_schema=False, summary="Prometheus 文本指标（运维监控）")
async def metrics(request: Request):
    """轻量 Prometheus 指标：文件数/占用、用户数、短链数、同步任务概况。

    默认关闭（METRICS_ENABLED=false）；开启后可配置 METRICS_TOKEN 要求鉴权。
    """
    if not settings.METRICS_ENABLED:
        raise HTTPException(status_code=404, detail="Not Found")
    if not _metrics_token_ok(request):
        raise HTTPException(status_code=401, detail="指标访问令牌无效")
    from sqlalchemy import text as sa_text

    async with AsyncSessionLocal() as s:
        files_active = int(
            (
                await s.execute(
                    sa_text(
                        "SELECT COUNT(*) FROM rustfs_meta_data "
                        "WHERE status = 1 AND object_key NOT LIKE 'derived/%'"
                    )
                )
            ).scalar()
            or 0
        )
        bytes_total = int(
            (
                await s.execute(
                    sa_text(
                        "SELECT COALESCE(SUM(size), 0) FROM rustfs_meta_data "
                        "WHERE status = 1 AND object_key NOT LIKE 'derived/%'"
                    )
                )
            ).scalar()
            or 0
        )
        trash_count = int(
            (
                await s.execute(
                    sa_text("SELECT COUNT(*) FROM rustfs_meta_data WHERE status = 0")
                )
            ).scalar()
            or 0
        )
        users_total = int(
            (await s.execute(sa_text("SELECT COUNT(*) FROM users"))).scalar() or 0
        )
        short_links = int(
            (await s.execute(sa_text("SELECT COUNT(*) FROM short_links"))).scalar() or 0
        )
        sync_failed = int(
            (
                await s.execute(
                    sa_text("SELECT COUNT(*) FROM sync_tasks WHERE last_status = 'failed'")
                )
            ).scalar()
            or 0
        )
        sync_running = int(
            (
                await s.execute(
                    sa_text("SELECT COUNT(*) FROM sync_tasks WHERE running = 1")
                )
            ).scalar()
            or 0
        )
    body = "\n".join(
        [
            "# HELP minipic_files_total 正常状态用户图片数量",
            "# TYPE minipic_files_total gauge",
            f"minipic_files_total {files_active}",
            "# HELP minipic_files_bytes 正常状态用户图片总字节数",
            "# TYPE minipic_files_bytes gauge",
            f"minipic_files_bytes {bytes_total}",
            "# HELP minipic_trash_total 回收站图片数量",
            "# TYPE minipic_trash_total gauge",
            f"minipic_trash_total {trash_count}",
            "# HELP minipic_users_total 用户总数",
            "# TYPE minipic_users_total gauge",
            f"minipic_users_total {users_total}",
            "# HELP minipic_short_links_total 短链总数",
            "# TYPE minipic_short_links_total gauge",
            f"minipic_short_links_total {short_links}",
            "# HELP minipic_sync_tasks_failed 最近一次执行失败的定时任务数",
            "# TYPE minipic_sync_tasks_failed gauge",
            f"minipic_sync_tasks_failed {sync_failed}",
            "# HELP minipic_sync_tasks_running 正在执行的定时任务数",
            "# TYPE minipic_sync_tasks_running gauge",
            f"minipic_sync_tasks_running {sync_running}",
            "",
        ]
    )
    return PlainTextResponse(
        content=body, media_type="text/plain; version=0.0.4; charset=utf-8"
    )


@app.get("/readyz", summary="就绪探针（检查数据库与存储配置）")
async def readyz(request: Request):
    if (settings.METRICS_TOKEN or "").strip() and not _metrics_token_ok(request):
        raise HTTPException(status_code=401, detail="探针访问令牌无效")
    from sqlalchemy import text

    db_ok = True
    try:
        async with AsyncSessionLocal() as s:
            await s.execute(text("SELECT 1"))
    except Exception:
        db_ok = False
    storage_ok = storage_config.is_storage_configured()
    content = {
        "status": "ok" if db_ok else "degraded",
        "database": db_ok,
        "storage": storage_ok,
    }
    return JSONResponse(status_code=200 if db_ok else 503, content=content)


_ASSET_CACHE_HEADERS = {"Cache-Control": "public, max-age=31536000, immutable"}
# 入口 HTML 绝不能缓存：否则发版后旧标签页 / 强缓存会继续引用已删除的旧分包
_INDEX_HEADERS = {
    "Cache-Control": "no-cache, no-store, must-revalidate",
    "Pragma": "no-cache",
    "Expires": "0",
}


class _ImmutableStaticFiles(StaticFiles):
    """带内容哈希的 /assets 产物可长期强缓存，减少重复加载。"""

    async def get_response(self, path: str, scope):
        response = await super().get_response(path, scope)
        if response.status_code == 200:
            response.headers["Cache-Control"] = _ASSET_CACHE_HEADERS["Cache-Control"]
        return response


def _index_response() -> FileResponse:
    return FileResponse(_INDEX_HTML, headers=_INDEX_HEADERS)


if _STATIC_DIR.is_dir() and _INDEX_HTML.exists():
    # 挂载静态资源（JS/CSS/图片等），让浏览器可直接访问 /assets/xxx
    app.mount("/assets", _ImmutableStaticFiles(directory=_STATIC_DIR / "assets"), name="assets")
    _has_static = True
else:
    _has_static = False
    log.warning("前端静态目录不存在（app/static），请先执行前端构建：cd front && npm run build")


@app.get("/")
async def root():
    """返回前端入口 index.html；若未构建则回退到 JSON。"""
    if _has_static:
        return _index_response()
    return {"service": "MiniPic", "status": "ok", "hint": "前端未构建，请运行 cd front && npm run build"}


@app.get("/{full_path:path}")
async def spa_fallback(full_path: str, request: Request):
    """
    SPA 回退：除 /api/* 和已注册的静态资源外，所有路径都返回 index.html。
    注意：此路由必须放在所有 API 路由之后注册，且 /api/* 不会被匹配到
    （因为 API 路由优先级更高）。
    """
    # 放行 API / 开放 API 请求，交给统一的 404 JSON 处理（不能回退成前端 HTML）
    if full_path.startswith(("api", "openapi")):
        if full_path.startswith(("openapi/", "api/v1/")):
            return _open_api_error(404, "接口不存在")
        return JSONResponse(status_code=404, content={"detail": "Not Found"})

    # 接口文档默认关闭时，/docs、/redoc、/openapi.json 明确返回 404
    if full_path in ("docs", "redoc", "openapi.json") or full_path.startswith(
        ("docs/", "redoc/")
    ):
        return JSONResponse(status_code=404, content={"detail": "Not Found"})

    # S3 网关路径（如 GET /s3 的 ListBuckets）未被路由命中时返回 S3 XML 错误，
    # 绝不能回退成 index.html —— 前端 HTML 会破坏 S3 客户端的响应解析。
    if full_path.startswith("s3"):
        return s3.s3_xml_error(
            501,
            f"operation not supported: /{full_path}",
            code="NotImplemented",
        )

    # 如果请求的是真实存在的静态文件，直接返回。
    # 安全：路径必须先解析再比对，确认仍在 _STATIC_DIR 内。
    # Starlette 的 path 转换器会解码 %2e%2e%2f，直接用 _STATIC_DIR / full_path
    # 会让 /..%2fconfig.py 这类请求逃逸出静态目录，读到后端源码与配置。
    if full_path:
        candidate = (_STATIC_DIR / full_path).resolve()
        static_root = _STATIC_DIR.resolve()
        if candidate.is_file() and (candidate == static_root or static_root in candidate.parents):
            return FileResponse(candidate)

    # 其余路径回退到 index.html（Vue Router 接管前端路由）
    if _has_static:
        return _index_response()
    return {"service": "MiniPic", "status": "ok", "docs": "/docs"}


def main() -> None:
    setup_logging()
    host = settings.HOST
    port = settings.PORT
    # 启动后自动打开浏览器（容器/服务器部署请设置 AUTO_OPEN_BROWSER=false）
    if settings.AUTO_OPEN_BROWSER:
        local_url = f"http://127.0.0.1:{port}"
        try:
            webbrowser.open(local_url)
        except Exception:
            pass
    uvicorn.run(
        "app.main:app",
        host=host,
        port=port,
        reload=False,
        access_log=True,
    )


if __name__ == "__main__":
    main()
