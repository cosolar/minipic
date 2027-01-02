import string
from pathlib import Path
from urllib.parse import quote_plus

from pydantic_settings import BaseSettings, SettingsConfigDict

# 项目根目录（app/ 的上一级），用于以绝对路径定位 .env，
# 避免依赖启动时的“当前工作目录”，任何启动方式都能正确读取配置。
BASE_DIR = Path(__file__).resolve().parent.parent

# RUSTFS_UPLOAD_PATH_PATTERN 支持的占位符白名单。
# 定义在 config 层（而非 utils.url）以避开循环导入：url.py 依赖 config，反向依赖会成环。
UPLOAD_PATH_PLACEHOLDERS = ("bucket", "year", "month", "day", "md5", "stamp", "extName")


def _unknown_placeholders(pattern: str) -> list[str]:
    """提取 pattern 中不在白名单内的占位符名；模板本身非法时返回提示项。"""
    try:
        names = [
            field_name
            for _, field_name, _, _ in string.Formatter().parse(pattern)
            if field_name
        ]
    except ValueError:
        return ["<非法模板字符串>"]
    return [n for n in names if n not in UPLOAD_PATH_PLACEHOLDERS]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # 应用版本号（发布时与 pyproject.toml / front/package.json 等保持一致，
    # 可用 scripts/set-version.mjs 统一同步）
    APP_VERSION: str = "2027.1.5"

    # ===== RustFS 存储（仅首次启动初始化种子）=====
    # 存储协议配置已迁移到前端「系统设置」页面维护（落库 storage_settings 表），
    # 运行时不读取这里的值；仅当数据库尚无配置时，用这些环境变量初始化一次。
    # 安全约定：源码不内置默认凭据；生产建议直接在系统设置页面配置，.env 留空即可。
    RUSTFS_ACCESS_KEY_ID: str = ""
    RUSTFS_SECRET_ACCESS_KEY: str = ""
    RUSTFS_ENDPOINT_URL: str = ""
    RUSTFS_REGION_NAME: str = "us-east-1"
    RUSTFS_ACL: str = "public-read"
    RUSTFS_OUTPUT_URL_PATTERN: str = ""
    # 对象 key 生成规则，可用占位符：{bucket} {year} {month} {day} {md5} {stamp} {extName}
    # {stamp} = yyyymmddhhmmssSSS + 6 位随机数字（如 20260831201234567123456），
    # 作为文件名时可避免暴露内容 md5。注意：生成的对象 key 不含桶前缀
    # （桶由输出 URL 模板 {RUSTFS_BUCKET_NAME} 承担，否则 URL 会出现
    # proxy/plain/halo/halo/... 双桶前缀）；pattern 中的 {bucket} 会被渲染后剥掉，
    # 跨桶唯一性由 (bucket, object_key) 联合约束保证。
    RUSTFS_UPLOAD_PATH_PATTERN: str = "{year}/{stamp}.{extName}"
    # 存储配额（GB），用于前端“使用统计”展示总空间。默认 100 GB。
    STORAGE_QUOTA_GB: int = 100
    # 单文件上传大小上限（MB），防止超大文件耗尽内存（DoS）。
    MAX_UPLOAD_SIZE_MB: int = 100

    # ===== 数据库 =====
    # DB_TYPE: "mysql"(默认) 或 "sqlite"。sqlite 用于本地开发/测试，免装 MySQL。
    DB_TYPE: str = "mysql"
    # sqlite 数据库文件路径（仅 DB_TYPE=sqlite 时生效），相对项目根目录。
    SQLITE_DB_PATH: str = "./minipic.db"
    # Snowflake 雪花 ID 的 worker_id（0..1023）：多进程/多实例部署时各节点需不同。
    SNOWFLAKE_WORKER_ID: int = 0

    # ===== MySQL =====
    MYSQL_HOST: str = "127.0.0.1"
    MYSQL_PORT: int = 3306
    MYSQL_USER: str = "rustfs"
    MYSQL_PASSWORD: str = ""
    MYSQL_DATABASE: str = "rustfs"
    # 连接池：默认 5+10 个连接在图库页并发加载缩略图时会耗尽，导致其他请求排队 30 秒。
    # 按 20+30=50 个连接配置（MySQL 默认 max_connections=151，足够多服务共用）。
    DB_POOL_SIZE: int = 20
    DB_MAX_OVERFLOW: int = 30
    DB_POOL_TIMEOUT: int = 30
    DB_POOL_RECYCLE: int = 1800
    # 每次签出连接都发 SELECT 1 探活会多一次数据库往返；配合 pool_recycle 默认关闭，
    # 仅在网络中间设备会主动断开空闲连接的部署环境按需开启。
    DB_POOL_PRE_PING: bool = False

    # ===== S3 网关凭据（PicGo 使用）=====
    # 与 RustFS 凭据分离，泄露时可单独吊销而不影响存储端。
    GATEWAY_ACCESS_KEY_ID: str = ""
    GATEWAY_SECRET_ACCESS_KEY: str = ""

    # ===== S3 网关 Virtual Hosted Style =====
    # 虚拟主机后缀（逗号分隔，如 s3.towao.com）：配置后 {bucket}.s3.towao.com/{key}
    # 会被自动改写为 /s3/{bucket}/{key}；留空表示不启用（仅 Path-style 可用）。
    S3_VIRTUAL_HOST_SUFFIX: str = ""

    # ===== JWT 鉴权 =====
    # 至少 32 字符（256 bit），满足 RFC 7518 对 HS256 的最小密钥长度建议
    JWT_SECRET: str = ""
    JWT_EXPIRE_MINUTES: int = 60 * 24  # token 有效期（分钟）

    # 是否信任反向代理传入的 X-Forwarded-For / X-Real-IP 来获取客户端真实 IP。
    # 仅在确实部署在可控代理之后时开启，否则客户端可伪造该头绕过 IP 限流。
    TRUST_PROXY_HEADERS: bool = False

    # ===== 跨域 =====
    # 允许访问 API 的来源，逗号分隔。留空表示不开放跨域（前后端同源部署，推荐）。
    # 前后端分离时需显式列出，例如 "https://oss.example.com,http://localhost:5173"
    CORS_ORIGINS: str = ""

    # ===== 登录限流 =====
    # 同一 IP + 用户名在窗口期内的最大失败次数，超出后锁定；0 表示不限制。
    LOGIN_MAX_FAILS: int = 5
    LOGIN_FAIL_WINDOW_SECONDS: int = 300
    LOGIN_LOCKOUT_SECONDS: int = 600
    # 登录图形验证码开关（默认开启；自动化测试可在环境变量中关闭）
    CAPTCHA_ENABLED: bool = True

    # ===== 注册限流 =====
    # 同一 IP 在窗口期内最多成功发起/尝试注册的次数；0 表示不限制
    REGISTER_MAX_PER_IP: int = 5
    REGISTER_WINDOW_SECONDS: int = 3600

    # ===== 服务监听与运行开关 =====
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    # 启动后是否自动打开浏览器；容器/服务器部署请设为 false
    AUTO_OPEN_BROWSER: bool = True
    # 定时同步调度器开关；测试环境可关闭，避免后台轮询
    SCHEDULER_ENABLED: bool = True

    # ===== 图片处理后端 =====
    # auto：优先 pyvips（libvips），加载失败回退 Pillow；pillow：强制 Pillow；vips：强制 libvips
    IMAGE_ENGINE: str = "auto"
    # Windows 本地运行时 libvips 动态库目录（含 libvips-42.dll），Linux 装 libvips 系统包后留空
    VIPS_DLL_PATH: str = ""
    # 图片工坊（压缩 / 转格式 / 缩放）单文件大小上限（MB）
    TOOL_MAX_FILE_MB: int = 50
    # 图片工坊同时处理的并发上限（CPU 密集，避免多人同时提交大图打满线程池）
    TOOL_MAX_CONCURRENCY: int = 2
    # 回收站保留天数：软删除后超过该天数由巡检任务自动彻底清理（0 表示不自动清理）
    RECYCLE_RETENTION_DAYS: int = 7
    # 审计日志保留天数（超过后由后台巡检清理；0 表示不自动清理）
    AUDIT_RETENTION_DAYS: int = 90
    # 跨实例配置缓存刷新间隔（秒）：多实例部署时其他节点最多延迟该时间看到配置变更
    CONFIG_CACHE_TTL_SECONDS: int = 5

    # ===== 接口文档与运维端点 =====
    # /docs、/redoc、/openapi.json 会暴露全部内部管理接口与模型，默认关闭；
    # 需要在线调试时设为 true（建议仅在内网或临时排查时开启）。
    API_DOCS_ENABLED: bool = False
    # Prometheus /metrics 指标端点，默认关闭；设为 true 后建议同时配置 METRICS_TOKEN。
    METRICS_ENABLED: bool = False
    # 运维端点访问令牌：配置后 /metrics 与 /readyz 需携带
    # Authorization: Bearer <token> 或 ?token=<token>。
    METRICS_TOKEN: str = ""

    # ===== 日志 =====
    LOG_LEVEL: str = "INFO"  # DEBUG / INFO / WARNING / ERROR
    LOG_FILE: str | None = None  # 留空只输出控制台；设为路径则追加写入文件（按大小滚动）

    # ===== 初始管理员（首次启动自动建库时写入，生产务必修改）=====
    INIT_ADMIN_USERNAME: str = "admin"
    INIT_ADMIN_PASSWORD: str = ""

    @property
    def DATABASE_URL(self) -> str:
        if self.DB_TYPE == "sqlite":
            # sqlite+aiosqlite 需要 aiosqlite 驱动；相对路径补 "./" 前缀以构成合法 URI。
            path = self.SQLITE_DB_PATH
            if not path.startswith(("/", "./", "../")) and "://" not in path:
                path = "./" + path
            return f"sqlite+aiosqlite:///{path}"
        user = quote_plus(self.MYSQL_USER)
        password = quote_plus(self.MYSQL_PASSWORD)
        return (
            f"mysql+asyncmy://{user}:{password}"
            f"@{self.MYSQL_HOST}:{self.MYSQL_PORT}/{self.MYSQL_DATABASE}?charset=utf8mb4"
        )

    def missing_required_secrets(self) -> list[str]:
        """返回未配置/不合规的必填项说明；空列表表示配置完整。

        设计原则：宁可启动失败，也不带着内置弱凭据运行——
        历史上源码内置的默认密钥一旦进版本库，等同于对所有人公开。
        """
        missing: list[str] = []

        if not self.GATEWAY_ACCESS_KEY_ID:
            missing.append("GATEWAY_ACCESS_KEY_ID")
        if not self.GATEWAY_SECRET_ACCESS_KEY:
            missing.append("GATEWAY_SECRET_ACCESS_KEY")
        if not self.INIT_ADMIN_USERNAME:
            missing.append("INIT_ADMIN_USERNAME")
        if not self.INIT_ADMIN_PASSWORD:
            missing.append("INIT_ADMIN_PASSWORD")

        # JWT 签名密钥：长度不足会显著降低 HS256 的抗爆破能力
        if not self.JWT_SECRET:
            missing.append("JWT_SECRET")
        elif len(self.JWT_SECRET) < 32:
            missing.append("JWT_SECRET（长度需 >= 32 字符）")

        if self.DB_TYPE == "mysql" and not self.MYSQL_PASSWORD:
            missing.append("MYSQL_PASSWORD（DB_TYPE=mysql 时必填）")

        return missing


settings = Settings()
