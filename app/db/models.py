from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Index, Integer, SmallInteger, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.utils.time import now_shanghai


class RustfsMetaData(Base):
    """文件元数据记录表（MySQL 索引）。"""

    __tablename__ = "rustfs_meta_data"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    bucket: Mapped[str] = mapped_column(String(64), nullable=False, index=True, default="img")
    object_key: Mapped[str] = mapped_column(String(512), nullable=False)
    file_name: Mapped[str | None] = mapped_column(String(255))
    original_name: Mapped[str | None] = mapped_column(String(512))
    ext: Mapped[str | None] = mapped_column(String(16), index=True)
    md5: Mapped[str | None] = mapped_column(String(32), index=True)
    etag: Mapped[str | None] = mapped_column(String(64))
    size: Mapped[int] = mapped_column(BigInteger, default=0, index=True)
    content_type: Mapped[str | None] = mapped_column(String(128))
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    url: Mapped[str | None] = mapped_column(String(1024))
    acl: Mapped[str] = mapped_column(String(32), default="public-read")
    remark: Mapped[str | None] = mapped_column(String(512))
    # 标签分类：逗号分隔的规范化标签串（如 "风景,壁纸"），由文件名/用户编辑维护
    tags: Mapped[str] = mapped_column(String(512), default="")
    # 归属用户：多租户隔离依据；NULL 仅出现在老数据或平台级对象（启动时会回填为管理员）
    owner_id: Mapped[int | None] = mapped_column(BigInteger, index=True)
    # 状态机：1=正常，0=回收站（软删除，对象仍在存储中），2=缺失（对象在存储端已不存在）
    status: Mapped[int] = mapped_column(SmallInteger, default=1, index=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime)
    deleted_by: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=now_shanghai, index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=now_shanghai,
        onupdate=now_shanghai,
    )

    __table_args__ = (
        Index("ix_file_created_size", "created_at", "size"),
        # 秒传去重按 (bucket, md5) 查询，联合索引避免全表扫描
        Index("ix_file_bucket_md5", "bucket", "md5"),
        # 多租户：不同租户使用各自独立的对象存储，同一个桶名与 object_key
        # 可以在不同租户间重复出现，唯一性按 (owner_id, bucket, object_key) 限定
        UniqueConstraint("owner_id", "bucket", "object_key", name="ux_file_owner_bucket_object_key"),
    )


class StorageSetting(Base):
    """平台统一的对象存储连接配置（单行，由管理员在「存储配置」页面维护）。

    所有用户共用管理员配置的同一个 S3 兼容存储（Endpoint / 凭据 / 路径与 URL
    模板 / 配额 / 上传上限），元数据按 owner_id 做归属隔离；运行时的 S3 客户端、
    URL 生成、上传限制都读取这份配置。owner_id 仅用于标记配置归属（平台管理员），
    仅为历史多租户结构兼容保留；读取时始终取最早一行。
    """

    __tablename__ = "storage_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # 归属用户（租户）：一个租户一行存储配置
    owner_id: Mapped[int | None] = mapped_column(BigInteger)
    protocol: Mapped[str] = mapped_column(String(16), default="s3")
    endpoint_url: Mapped[str] = mapped_column(String(512), default="")
    access_key_id: Mapped[str] = mapped_column(String(256), default="")
    secret_access_key: Mapped[str] = mapped_column(String(512), default="")
    region_name: Mapped[str] = mapped_column(String(64), default="us-east-1")
    acl: Mapped[str] = mapped_column(String(32), default="public-read")
    addressing_style: Mapped[str] = mapped_column(String(16), default="path")
    output_url_pattern: Mapped[str] = mapped_column(String(512), default="")
    upload_path_pattern: Mapped[str] = mapped_column(String(256), default="{year}/{stamp}.{extName}")
    quota_gb: Mapped[int] = mapped_column(Integer, default=100)
    max_upload_size_mb: Mapped[int] = mapped_column(Integer, default=100)
    updated_by: Mapped[str | None] = mapped_column(String(64))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=now_shanghai, onupdate=now_shanghai
    )

    __table_args__ = (
        Index("ux_storage_settings_owner", "owner_id", unique=True),
    )


class SyncTask(Base):
    """定时同步任务：按 cron 表达式周期性把 RustFS 桶内对象元数据同步到 MySQL。

    running 是并发占位标志：调度器用「条件更新 running 0→1」抢占任务，
    rowcount 为 1 才算抢占成功。这样多实例部署时同一任务仍只会被一个节点执行，
    且上一轮尚未结束时不会被重复触发。

    next_run_at 由 cron 表达式推算后落库，调度器只做 `next_run_at <= now` 的简单比对，
    不必每轮解析表达式；任务执行完后从「当前时刻」重新推算下次时间，
    长期停机恢复后只补跑一次，不会积压出潮水般的历史任务。
    """

    __tablename__ = "sync_tasks"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    bucket: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    prefix: Mapped[str] = mapped_column(String(512), default="")
    force: Mapped[int] = mapped_column(SmallInteger, default=0)
    cron_expr: Mapped[str] = mapped_column(String(64), nullable=False)
    enabled: Mapped[int] = mapped_column(SmallInteger, default=1, index=True)
    running: Mapped[int] = mapped_column(SmallInteger, default=0, index=True)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime)
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime, index=True)
    last_status: Mapped[str | None] = mapped_column(String(16))
    last_message: Mapped[str | None] = mapped_column(Text)
    run_count: Mapped[int] = mapped_column(BigInteger, default=0)
    fail_count: Mapped[int] = mapped_column(BigInteger, default=0)
    created_by: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=now_shanghai, index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=now_shanghai,
        onupdate=now_shanghai,
    )


class SyncLog(Base):
    """数据同步日志：每次从 RustFS 同步元数据到 MySQL 的运行记录。

    用于前端「数据同步」页面展示同步历史与结果（新增/更新/跳过计数、状态、耗时、操作人）。
    status: running(进行中) / success(成功) / failed(失败)
    force:   0 增量同步，1 全量同步
    task_id: 由定时任务触发时记录来源任务，手动触发为 NULL
    """

    __tablename__ = "sync_logs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    task_id: Mapped[int | None] = mapped_column(BigInteger, index=True)
    sync_type: Mapped[str] = mapped_column(String(32), default="rustfs")
    bucket: Mapped[str] = mapped_column(String(64), default="")
    prefix: Mapped[str] = mapped_column(String(512), default="")
    force: Mapped[int] = mapped_column(SmallInteger, default=0, index=True)
    status: Mapped[str] = mapped_column(String(16), default="running", index=True)
    total: Mapped[int] = mapped_column(BigInteger, default=0)
    created: Mapped[int] = mapped_column(BigInteger, default=0)
    updated: Mapped[int] = mapped_column(BigInteger, default=0)
    skipped: Mapped[int] = mapped_column(BigInteger, default=0)
    error: Mapped[str | None] = mapped_column(Text)
    operator: Mapped[str | None] = mapped_column(String(64))
    duration_ms: Mapped[int | None] = mapped_column(BigInteger)
    started_at: Mapped[datetime] = mapped_column(
        DateTime, default=now_shanghai, index=True
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime)


class User(Base):
    """后台管理用户（JWT 登录）。"""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    username: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    nickname: Mapped[str | None] = mapped_column(String(128))
    # 个人中心：头像（压缩后的 data:image/* base64）与个人简介
    avatar: Mapped[str | None] = mapped_column(Text)
    bio: Mapped[str | None] = mapped_column(String(255))
    # 注册邮箱（启用邮箱验证时必填并校验验证码；未启用时可选）
    email: Mapped[str | None] = mapped_column(String(255), index=True)
    role: Mapped[str] = mapped_column(String(32), default="user")
    status: Mapped[int] = mapped_column(SmallInteger, default=1, index=True)
    # 每用户存储配额（GB）；NULL / 0 表示不单独限制，仅受平台总配额约束
    quota_gb: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=now_shanghai
    )
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime)


class ApiToken(Base):
    """开发者 API Token（第三方程序授权上传/读取/删除）。

    安全约定：数据库只保存 Token 的 SHA-256 摘要与用于展示的前缀，
    明文只在创建时返回一次；令牌格式 mtr_<43 位随机串>。
    scopes 为逗号分隔字符串，可选值：upload / read / delete。
    """

    __tablename__ = "api_tokens"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    prefix: Mapped[str] = mapped_column(String(24), default="")
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    scopes: Mapped[str] = mapped_column(String(128), default="upload")
    expires_at: Mapped[datetime | None] = mapped_column(DateTime)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime)
    last_used_ip: Mapped[str | None] = mapped_column(String(64))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_by: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=now_shanghai, index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=now_shanghai,
        onupdate=now_shanghai,
    )


class AccessStatDaily(Base):
    """访问统计日聚合表：按（文件、日期）累计访问次数与流量。

    link_id 为历史外链功能遗留列，固定为 0（保留以兼容已有数据库）。
    file_id=0 表示未知文件；访问时做 upsert。
    """

    __tablename__ = "access_stats_daily"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    link_id: Mapped[int] = mapped_column(BigInteger, default=0, index=True)
    file_id: Mapped[int] = mapped_column(BigInteger, default=0, index=True)
    day: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    views: Mapped[int] = mapped_column(BigInteger, default=0)
    # 独立访客（按 文件+天+IP 去重后的计数）
    unique_views: Mapped[int] = mapped_column(BigInteger, default=0)
    bytes_served: Mapped[int] = mapped_column(BigInteger, default=0)
    # 归属用户冗余列：按用户维度聚合统计时避免 join 已删除文件
    owner_id: Mapped[int | None] = mapped_column(BigInteger, default=0, index=True)

    __table_args__ = (
        UniqueConstraint("link_id", "file_id", "day", name="ux_access_stat_dim_day"),
    )


class AccessVisitorDaily(Base):
    """独立访客去重表：同一 (文件, 天, IP 摘要) 只记一次 unique_view。"""

    __tablename__ = "access_visitors_daily"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    file_id: Mapped[int] = mapped_column(BigInteger, default=0, index=True)
    day: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    ip_hash: Mapped[str] = mapped_column(String(64), nullable=False)

    __table_args__ = (
        UniqueConstraint("file_id", "day", "ip_hash", name="ux_visitor_file_day_ip"),
    )


class SiteSetting(Base):
    """站点级运行配置（单行表，id 固定为 1）：防盗链与图片处理策略。

    由前端「系统设置」维护，保存后写入数据库并刷新进程内缓存。
    """

    __tablename__ = "site_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    # 是否开放个人自助注册（管理员可在系统设置中关闭；关闭后注册接口直接拒绝）
    register_enabled: Mapped[int] = mapped_column(SmallInteger, default=1)
    hotlink_enabled: Mapped[int] = mapped_column(SmallInteger, default=0)
    hotlink_allow_empty: Mapped[int] = mapped_column(SmallInteger, default=1)
    hotlink_whitelist: Mapped[str | None] = mapped_column(Text, default="")
    # 图片处理：上传后自动生成缩略图与压缩版（WebP）
    image_process_enabled: Mapped[int] = mapped_column(SmallInteger, default=1)
    thumb_max_width: Mapped[int] = mapped_column(Integer, default=480)
    medium_max_width: Mapped[int] = mapped_column(Integer, default=1280)
    compress_enabled: Mapped[int] = mapped_column(SmallInteger, default=1)
    compress_max_width: Mapped[int] = mapped_column(Integer, default=1920)
    compress_quality: Mapped[int] = mapped_column(Integer, default=82)
    # 图片代理（/proxy/plain/...）：压缩策略、压缩后端与外部 imgproxy 配置
    proxy_enabled: Mapped[int] = mapped_column(SmallInteger, default=1)
    proxy_engine: Mapped[str] = mapped_column(String(16), default="builtin")
    proxy_preset: Mapped[str] = mapped_column(String(16), default="balanced")
    proxy_format: Mapped[str] = mapped_column(String(16), default="auto")
    proxy_quality: Mapped[int] = mapped_column(Integer, default=82)
    proxy_max_width: Mapped[int] = mapped_column(Integer, default=1920)
    proxy_upscale: Mapped[int] = mapped_column(SmallInteger, default=0)
    proxy_cache_max_age: Mapped[int] = mapped_column(Integer, default=86400)
    proxy_public_base_url: Mapped[str | None] = mapped_column(String(256), default="")
    proxy_sign_key: Mapped[str | None] = mapped_column(String(128), default="")
    proxy_sign_salt: Mapped[str | None] = mapped_column(String(128), default="")
    proxy_imgproxy_url: Mapped[str | None] = mapped_column(String(512), default="")
    proxy_imgproxy_key: Mapped[str | None] = mapped_column(String(128), default="")
    proxy_imgproxy_salt: Mapped[str | None] = mapped_column(String(128), default="")
    # 站点品牌：网站名称、副标题、Logo（图片 URL 或 data URL）
    site_name: Mapped[str] = mapped_column(String(64), default="MiniPic")
    site_subtitle: Mapped[str] = mapped_column(String(64), default="MINIPIC")
    site_subtitle_align: Mapped[str] = mapped_column(String(16), default="left")
    site_logo: Mapped[str | None] = mapped_column(Text, default="")
    # 页脚内容：支持自定义 HTML、{year} / {site_name} 占位符与 [文字](url) 语法；留空使用默认模板
    site_footer_enabled: Mapped[int] = mapped_column(SmallInteger, default=1)
    site_footer: Mapped[str | None] = mapped_column(Text, default="")
    # 邮件服务（SMTP）：用于邮箱注册验证码发送
    smtp_enabled: Mapped[int] = mapped_column(SmallInteger, default=0)
    smtp_host: Mapped[str] = mapped_column(String(255), default="")
    smtp_port: Mapped[int] = mapped_column(Integer, default=465)
    smtp_username: Mapped[str] = mapped_column(String(255), default="")
    smtp_password: Mapped[str] = mapped_column(String(255), default="")
    smtp_encryption: Mapped[str] = mapped_column(String(16), default="ssl")
    smtp_from_email: Mapped[str] = mapped_column(String(255), default="")
    smtp_from_name: Mapped[str] = mapped_column(String(128), default="")
    # 告警通知：配额阈值 / 同步失败时通过 Webhook 或邮件提醒管理员
    alert_enabled: Mapped[int] = mapped_column(SmallInteger, default=0)
    alert_webhook_url: Mapped[str | None] = mapped_column(String(512), default="")
    alert_email: Mapped[str | None] = mapped_column(String(255), default="")
    alert_quota_percent: Mapped[int] = mapped_column(Integer, default=90)
    alert_sync_fail_enabled: Mapped[int] = mapped_column(SmallInteger, default=1)
    alert_min_interval_minutes: Mapped[int] = mapped_column(Integer, default=30)
    updated_by: Mapped[str | None] = mapped_column(String(64))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=now_shanghai, onupdate=now_shanghai
    )


class EmailVerificationCode(Base):
    """邮箱验证码：用于注册等场景的一次性校验码。

    安全约定：只保存验证码的 SHA-256 摘要，不存明文；校验时限制尝试次数与有效期。
    """

    __tablename__ = "email_verification_codes"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    code_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    purpose: Mapped[str] = mapped_column(String(32), default="register", index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    used: Mapped[int] = mapped_column(SmallInteger, default=0)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=now_shanghai, index=True
    )


class StorageBucket(Base):
    """存储桶本地配置：展示名、用途、默认桶与上传开关（平台统一）。

    桶本身由管理员配置的平台统一 S3 兼容存储管理，本表保存平台侧业务属性，
    列表展示时会与存储端真实桶列表合并（存储端的桶为准）。普通用户的个人专属桶
    `u{雪花ID}` 也在这里登记一行（owner_id=该用户）用于权限校验与懒创建，
    但默认不出现在管理员的存储桶管理列表中，也不允许手动修改/删除。
    """

    __tablename__ = "storage_buckets"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    owner_id: Mapped[int | None] = mapped_column(BigInteger, index=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    label: Mapped[str | None] = mapped_column(String(128))
    purpose: Mapped[str | None] = mapped_column(String(255))
    is_default: Mapped[int] = mapped_column(SmallInteger, default=0, index=True)
    enabled: Mapped[int] = mapped_column(SmallInteger, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_shanghai)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=now_shanghai, onupdate=now_shanghai
    )

    __table_args__ = (
        UniqueConstraint("owner_id", "name", name="ux_storage_buckets_owner_name"),
    )


class ImageVariant(Base):
    """图片派生版本（缩略图 / 中等尺寸 / 压缩版）。

    派生对象保存在对象存储的派生路径下（derived/{file_id}/...），
    源文件不变；同一文件同一版本只保留一条记录。
    """

    __tablename__ = "image_variants"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    file_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    variant: Mapped[str] = mapped_column(String(16), nullable=False)
    bucket: Mapped[str] = mapped_column(String(64), default="")
    object_key: Mapped[str] = mapped_column(String(512), default="")
    url: Mapped[str | None] = mapped_column(String(1024))
    format: Mapped[str | None] = mapped_column(String(16))
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    size: Mapped[int] = mapped_column(BigInteger, default=0)
    status: Mapped[str] = mapped_column(String(16), default="ready")
    error: Mapped[str | None] = mapped_column(String(512))
    # 失败重试次数：巡检任务据此限制最大重试，避免损坏图片反复空转
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_shanghai)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=now_shanghai, onupdate=now_shanghai
    )

    __table_args__ = (
        UniqueConstraint("file_id", "variant", name="ux_variant_file_kind"),
    )


class Album(Base):
    """相册：把图片按主题/项目归类。"""

    __tablename__ = "albums"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(String(512))
    cover_file_id: Mapped[int | None] = mapped_column(BigInteger)
    owner_id: Mapped[int | None] = mapped_column(BigInteger, index=True)
    created_by: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_shanghai, index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=now_shanghai, onupdate=now_shanghai
    )


class AlbumItem(Base):
    """相册-图片关联。"""

    __tablename__ = "album_items"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    album_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    file_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_shanghai)

    __table_args__ = (
        UniqueConstraint("album_id", "file_id", name="ux_album_item"),
    )


class Favorite(Base):
    """收藏夹：用户标记的常用图片。"""

    __tablename__ = "favorites"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    file_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_shanghai, index=True)

    __table_args__ = (
        UniqueConstraint("user_id", "file_id", name="ux_user_favorite"),
    )


class ShortLink(Base):
    """文件短链：访问路径 `/view/{token}`，token 全局唯一。

    与文件归属（owner_id）绑定，普通用户只能为本人文件生成/管理短链；
    `/view/{token}` 本身是公开外链（拿到短链的人无需登录即可查看），
    文件被彻底删除或移入回收站时返回 404。
    """

    __tablename__ = "short_links"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    token: Mapped[str] = mapped_column(String(32), nullable=False, unique=True, index=True)
    file_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    owner_id: Mapped[int | None] = mapped_column(BigInteger, index=True)
    created_by: Mapped[str | None] = mapped_column(String(64))
    # 可选有效期 / 访问密码（只存 bcrypt 摘要）/ 访问次数统计
    expires_at: Mapped[datetime | None] = mapped_column(DateTime)
    password_hash: Mapped[str | None] = mapped_column(String(128))
    hits: Mapped[int] = mapped_column(BigInteger, default=0)
    last_accessed_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now_shanghai, index=True)


class GatewayCredential(Base):
    """S3 协议网关（/s3）访问密钥对（按用户归属，可多对）。

    客户端凭 Access Key / Secret Key 以 AWS SigV4 直连 /s3 上传对象，
    网关按 Access Key 反查归属用户，上传对象写入平台统一对象存储、元数据
    归属该用户；与登录 JWT、开发者 API Token 相互独立。每个用户可申请
    多对密钥，Access Key 与 Secret Key 均全局唯一不允许重复。
    """

    __tablename__ = "gateway_credentials"
    __table_args__ = (
        UniqueConstraint("access_key_id", name="ux_gateway_credentials_ak"),
        UniqueConstraint("secret_access_key", name="ux_gateway_credentials_sk"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int | None] = mapped_column(BigInteger, index=True)
    name: Mapped[str | None] = mapped_column(String(64))
    access_key_id: Mapped[str] = mapped_column(String(128), default="", index=True)
    secret_access_key: Mapped[str] = mapped_column(String(256), default="")
    updated_by: Mapped[str | None] = mapped_column(String(64))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=now_shanghai, onupdate=now_shanghai
    )


class AuditLog(Base):
    """操作审计日志：记录登录、上传、删除、配置变更等关键管理动作。

    独立于业务事务写入（独立 session，best-effort），业务回滚不影响审计记录；
    管理员可通过 `/api/audit-logs` 检索，超过保留天数的记录由后台巡检清理。
    """

    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(BigInteger, index=True)
    username: Mapped[str | None] = mapped_column(String(64), index=True)
    action: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    target: Mapped[str | None] = mapped_column(String(512), default="")
    detail: Mapped[str | None] = mapped_column(Text, default="")
    ip: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), default="success")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=now_shanghai, index=True
    )


class StorageUsage(Base):
    """按用户物化的存储占用快照：避免每次配额校验对全表 SUM。

    口径与 file_service.used_bytes 一致（status 0/1 的原图 + ready 派生版本）；
    在文件创建 / 彻底删除 / 派生生成清理 / 同步修复后刷新对应 owner 记录，
    启动时全量校准一次。owner_id 为主键。
    """

    __tablename__ = "storage_usage"

    owner_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    used_bytes: Mapped[int] = mapped_column(BigInteger, default=0)
    original_bytes: Mapped[int] = mapped_column(BigInteger, default=0)
    variant_bytes: Mapped[int] = mapped_column(BigInteger, default=0)
    file_count: Mapped[int] = mapped_column(BigInteger, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=now_shanghai, onupdate=now_shanghai
    )


class DistributedLock(Base):
    """基于数据库的轻量分布式锁：多实例部署时后台巡检等单例任务互斥执行。

    通过主键 name 唯一约束抢占插入，expires_at 过期后可被其他实例接管。
    """

    __tablename__ = "distributed_locks"

    name: Mapped[str] = mapped_column(String(128), primary_key=True)
    owner: Mapped[str] = mapped_column(String(128), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=now_shanghai, onupdate=now_shanghai
    )
