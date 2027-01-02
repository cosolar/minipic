from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.utils.log import get_logger

log = get_logger("db")


class Base(DeclarativeBase):
    pass


def _create_engine():
    url = settings.DATABASE_URL
    if url.startswith("sqlite"):
        # SQLite 文件库并发写能力弱：用单连接池（StaticPool）+ 关闭线程检查，
        # 多 session 串行复用同一连接，避免 "database is locked" 与多线程冲突。
        return create_async_engine(
            url,
            echo=False,
            poolclass=StaticPool,
            connect_args={"check_same_thread": False},
        )
    return create_async_engine(
        url,
        echo=False,
        pool_pre_ping=bool(settings.DB_POOL_PRE_PING),
        pool_size=max(1, int(settings.DB_POOL_SIZE or 20)),
        max_overflow=max(0, int(settings.DB_MAX_OVERFLOW or 30)),
        pool_timeout=max(1, int(settings.DB_POOL_TIMEOUT or 30)),
        pool_recycle=max(60, int(settings.DB_POOL_RECYCLE or 1800)),
        # LIFO 优先复用最近归还的连接，空闲连接更少、冷连接更少
        pool_use_lifo=True,
    )


engine = _create_engine()
AsyncSessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def get_session() -> AsyncSession:
    """请求级事务边界：成功自动提交，异常显式回滚并记日志。

    各 service 内部仍可自行 commit（用于需要提前可见的写入，如同步 running 日志），
    若 service 已提交，本边界的 commit 对后续未提交改动继续生效；
    任一环节抛异常都会回滚未提交改动，避免脏数据残留。
    """
    # 多实例配置刷新：请求入口按 TTL 检查并重载站点/存储配置缓存
    try:
        from app.services import site_config, storage_config

        await storage_config.refresh_if_stale()
        await site_config.refresh_if_stale()
    except Exception:
        pass
    session = AsyncSessionLocal()
    try:
        yield session
        await session.commit()
        try:
            from app.services import audit_service

            await audit_service.flush_pending_for_session(session)
        except Exception:
            pass
    except Exception as e:
        try:
            await session.rollback()
        except Exception:
            pass
        try:
            from app.services import audit_service

            await audit_service.flush_pending_for_session(session)
        except Exception:
            pass
        from fastapi import HTTPException
        from fastapi.exceptions import RequestValidationError

        if isinstance(e, (HTTPException, RequestValidationError)):
            # 业务性拒绝（400/401/403/404/409/422 等）无需打印堆栈，避免日志噪声
            log.debug("请求提前结束，事务回滚：%s", e)
        else:
            log.warning("请求事务回滚：未提交的数据库改动已丢弃", exc_info=True)
        raise
    finally:
        await session.close()


def _is_sqlite() -> bool:
    return engine.dialect.name == "sqlite"


async def _column_exists(conn, table: str, column: str) -> bool:
    """判断表是否已存在指定列（按方言选择探测方式）。"""
    if _is_sqlite():
        rows = (await conn.execute(text(f"PRAGMA table_info({table})"))).all()
        return any(row[1] == column for row in rows)
    res = await conn.execute(
        text(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_schema = DATABASE() AND table_name = :t AND column_name = :c"
        ),
        {"t": table, "c": column},
    )
    return res.first() is not None


def _index_sql(table: str, column: str) -> str:
    """建索引语句：MySQL 用 ADD INDEX，sqlite 用 CREATE INDEX（无 ADD INDEX 语法）。"""
    if _is_sqlite():
        return f"CREATE INDEX IF NOT EXISTS ix_{table}_{column} ON {table} ({column})"
    return f"ALTER TABLE {table} ADD INDEX ix_{table}_{column} ({column})"


async def _ensure_columns() -> None:
    """补齐已存在表上缺失的列（create_all 不会 ALTER 已有表）。

    本功能迭代中 sync_logs 新增了 task_id 列，旧库表已存在时不会自动加列，
    导致 SELECT 报 1054 Unknown column。这里在启动时幂等补列，避免手动迁移。
    """
    from app.db import models  # noqa: F401

    # 需要保证存在的 (表, 列, 类型, 是否加索引) 清单；按需扩展
    expected = [
        ("sync_logs", "task_id", "BIGINT", True),
        # 图片处理策略字段：老库升级时补齐，默认开启缩略图与压缩
        ("site_settings", "image_process_enabled", "SMALLINT DEFAULT 1", False),
        ("site_settings", "thumb_max_width", "INTEGER DEFAULT 480", False),
        ("site_settings", "medium_max_width", "INTEGER DEFAULT 1280", False),
        ("site_settings", "compress_enabled", "SMALLINT DEFAULT 1", False),
        ("site_settings", "compress_max_width", "INTEGER DEFAULT 1920", False),
        ("site_settings", "compress_quality", "INTEGER DEFAULT 82", False),
        # 图片代理（/proxy/plain/...）策略字段：老库升级时补齐
        ("site_settings", "proxy_enabled", "SMALLINT DEFAULT 1", False),
        ("site_settings", "proxy_engine", "VARCHAR(16) DEFAULT 'builtin'", False),
        ("site_settings", "proxy_preset", "VARCHAR(16) DEFAULT 'balanced'", False),
        ("site_settings", "proxy_format", "VARCHAR(16) DEFAULT 'auto'", False),
        ("site_settings", "proxy_quality", "INTEGER DEFAULT 82", False),
        ("site_settings", "proxy_max_width", "INTEGER DEFAULT 1920", False),
        ("site_settings", "proxy_upscale", "SMALLINT DEFAULT 0", False),
        ("site_settings", "proxy_cache_max_age", "INTEGER DEFAULT 86400", False),
        ("site_settings", "proxy_public_base_url", "VARCHAR(256) DEFAULT ''", False),
        ("site_settings", "proxy_sign_key", "VARCHAR(128) DEFAULT ''", False),
        ("site_settings", "proxy_sign_salt", "VARCHAR(128) DEFAULT ''", False),
        ("site_settings", "proxy_imgproxy_url", "VARCHAR(512) DEFAULT ''", False),
        ("site_settings", "proxy_imgproxy_key", "VARCHAR(128) DEFAULT ''", False),
        ("site_settings", "proxy_imgproxy_salt", "VARCHAR(128) DEFAULT ''", False),
        # 站点品牌与邮件服务（SMTP）
        ("site_settings", "site_name", "VARCHAR(64) DEFAULT 'MiniPic'", False),
        ("site_settings", "site_subtitle", "VARCHAR(64) DEFAULT 'MINIPIC'", False),
        ("site_settings", "site_subtitle_align", "VARCHAR(16) DEFAULT 'left'", False),
        ("site_settings", "site_logo", "TEXT", False),
        ("site_settings", "site_footer_enabled", "SMALLINT DEFAULT 1", False),
        ("site_settings", "site_footer", "TEXT", False),
        ("site_settings", "smtp_enabled", "SMALLINT DEFAULT 0", False),
        ("site_settings", "smtp_host", "VARCHAR(255) DEFAULT ''", False),
        ("site_settings", "smtp_port", "INTEGER DEFAULT 465", False),
        ("site_settings", "smtp_username", "VARCHAR(255) DEFAULT ''", False),
        ("site_settings", "smtp_password", "VARCHAR(255) DEFAULT ''", False),
        ("site_settings", "smtp_encryption", "VARCHAR(16) DEFAULT 'ssl'", False),
        ("site_settings", "smtp_from_email", "VARCHAR(255) DEFAULT ''", False),
        ("site_settings", "smtp_from_name", "VARCHAR(128) DEFAULT ''", False),
        # 是否开放自助注册
        ("site_settings", "register_enabled", "SMALLINT DEFAULT 1", False),
        # 多租户与回收站：文件归属、软删除时间与操作人
        ("rustfs_meta_data", "owner_id", "BIGINT", True),
        ("rustfs_meta_data", "deleted_at", "DATETIME", False),
        ("rustfs_meta_data", "deleted_by", "VARCHAR(64)", False),
        ("albums", "owner_id", "BIGINT", True),
        ("users", "quota_gb", "INTEGER", False),
        ("users", "email", "VARCHAR(255)", True),
        # 个人中心：头像与个人简介
        ("users", "avatar", "TEXT", False),
        ("users", "bio", "VARCHAR(255)", False),
        # 访问统计：归属用户与独立访客计数
        ("access_stats_daily", "unique_views", "BIGINT DEFAULT 0", False),
        ("access_stats_daily", "owner_id", "BIGINT DEFAULT 0", True),
        ("image_variants", "attempts", "INTEGER DEFAULT 0", False),
        # 多租户独立存储：每个租户各自的存储配置 / 存储桶配置
        ("storage_settings", "owner_id", "BIGINT", False),
        ("storage_buckets", "owner_id", "BIGINT", True),
        # S3 网关密钥：按用户归属（可多对）与密钥备注名
        ("gateway_credentials", "owner_id", "BIGINT", True),
        ("gateway_credentials", "name", "VARCHAR(64)", False),
        # 标签分类
        ("rustfs_meta_data", "tags", "VARCHAR(512) DEFAULT ''", False),
        # 短链有效期 / 访问密码 / 访问统计
        ("short_links", "expires_at", "DATETIME", False),
        ("short_links", "password_hash", "VARCHAR(128)", False),
        ("short_links", "hits", "BIGINT DEFAULT 0", False),
        ("short_links", "last_accessed_at", "DATETIME", False),
        # 告警通知配置
        ("site_settings", "alert_enabled", "SMALLINT DEFAULT 0", False),
        ("site_settings", "alert_webhook_url", "VARCHAR(512) DEFAULT ''", False),
        ("site_settings", "alert_email", "VARCHAR(255) DEFAULT ''", False),
        ("site_settings", "alert_quota_percent", "INTEGER DEFAULT 90", False),
        ("site_settings", "alert_sync_fail_enabled", "SMALLINT DEFAULT 1", False),
        ("site_settings", "alert_min_interval_minutes", "INTEGER DEFAULT 30", False),
    ]

    async with engine.connect() as conn:
        for table, column, col_type, with_index in expected:
            if await _column_exists(conn, table, column):
                continue
            log.warning("数据库表 %s 缺少列 %s，自动补齐", table, column)
            await conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {col_type}"))
            if with_index:
                try:
                    await conn.execute(_index_sql(table, column))
                except Exception as e:  # 索引已存在等情况忽略
                    log.debug("为 %s.%s 加索引被跳过：%s", table, column, e)
            await conn.commit()
    await _migrate_tenant_storage()
    await _migrate_gateway_credentials()


async def _index_exists(conn, table: str, index_name: str) -> bool:
    if _is_sqlite():
        row = (
            await conn.execute(
                text("SELECT 1 FROM sqlite_master WHERE type='index' AND name=:n AND tbl_name=:t"),
                {"n": index_name, "t": table},
            )
        ).first()
        return row is not None
    row = (
        await conn.execute(
            text(
                "SELECT 1 FROM information_schema.statistics "
                "WHERE table_schema = DATABASE() AND table_name = :t AND index_name = :n"
            ),
            {"t": table, "n": index_name},
        )
    ).first()
    return row is not None


async def _migrate_tenant_storage() -> None:
    """旧库升级为「每租户独立对象存储」时的唯一约束迁移（幂等）：

    - rustfs_meta_data：唯一约束 (bucket, object_key) → (owner_id, bucket, object_key)
    - storage_buckets：桶名全局唯一 → (owner_id, name) 唯一
    - storage_settings：owner_id 唯一索引（每个租户一行配置）
    """
    if _is_sqlite():
        # SQLite 无法直接删除表级 UNIQUE 约束，采用「重命名旧表 → 按新模型重建 → 拷贝数据 → 删旧表」
        async with engine.begin() as conn:
            row = (
                await conn.execute(
                    text("SELECT sql FROM sqlite_master WHERE type='table' AND name='rustfs_meta_data'")
                )
            ).first()
            legacy = bool(row and row[0] and "ux_file_bucket_object_key" in row[0])
        if legacy:
            log.warning("数据库迁移：rustfs_meta_data 唯一约束升级为 (owner_id, bucket, object_key)")
            try:
                async with engine.begin() as conn:
                    await conn.execute(text("ALTER TABLE rustfs_meta_data RENAME TO rustfs_meta_data_legacy_tmp"))
                    # 旧表上的显式索引与新建表索引同名（SQLite 索引名全局唯一），先删掉
                    idx_rows = (
                        await conn.execute(
                            text(
                                "SELECT name FROM sqlite_master WHERE type='index' "
                                "AND tbl_name='rustfs_meta_data_legacy_tmp' AND sql IS NOT NULL"
                            )
                        )
                    ).all()
                    for (idx_name,) in idx_rows:
                        await conn.execute(text(f'DROP INDEX IF EXISTS "{idx_name}"'))
                async with engine.begin() as conn:
                    await conn.run_sync(Base.metadata.create_all)
                    old_cols = {
                        r[1]
                        for r in (
                            await conn.execute(text("PRAGMA table_info(rustfs_meta_data_legacy_tmp)"))
                        ).all()
                    }
                    new_cols = [
                        r[1] for r in (await conn.execute(text("PRAGMA table_info(rustfs_meta_data)"))).all()
                    ]
                    cols = [c for c in new_cols if c in old_cols]
                    col_sql = ", ".join(f'"{c}"' for c in cols)
                    await conn.execute(
                        text(
                            f"INSERT INTO rustfs_meta_data ({col_sql}) "
                            f"SELECT {col_sql} FROM rustfs_meta_data_legacy_tmp"
                        )
                    )
                    await conn.execute(text("DROP TABLE rustfs_meta_data_legacy_tmp"))
            except Exception:
                log.exception("rustfs_meta_data 唯一约束迁移失败（请检查数据库）")
                raise

        async with engine.begin() as conn:
            # 存储桶：去掉旧的全局唯一索引，改为 (owner_id, name) 唯一
            if await _index_exists(conn, "storage_buckets", "ix_storage_buckets_name"):
                sql_row = (
                    await conn.execute(
                        text(
                            "SELECT sql FROM sqlite_master WHERE type='index' AND name='ix_storage_buckets_name'"
                        )
                    )
                ).first()
                if sql_row and sql_row[0] and "UNIQUE" in sql_row[0].upper():
                    await conn.execute(text("DROP INDEX ix_storage_buckets_name"))
                    await conn.execute(
                        text("CREATE INDEX IF NOT EXISTS ix_storage_buckets_name ON storage_buckets (name)")
                    )
            row = (
                await conn.execute(
                    text("SELECT sql FROM sqlite_master WHERE type='table' AND name='storage_buckets'")
                )
            ).first()
            has_constraint = bool(row and row[0] and "ux_storage_buckets_owner_name" in row[0])
            if not has_constraint:
                await conn.execute(
                    text(
                        "CREATE UNIQUE INDEX IF NOT EXISTS ux_storage_buckets_owner_name "
                        "ON storage_buckets (owner_id, name)"
                    )
                )
            await conn.execute(
                text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS ux_storage_settings_owner "
                    "ON storage_settings (owner_id)"
                )
            )
    else:
        async with engine.begin() as conn:
            res = await conn.execute(
                text(
                    "SELECT 1 FROM information_schema.table_constraints "
                    "WHERE table_schema = DATABASE() AND table_name = 'rustfs_meta_data' "
                    "AND constraint_name = 'ux_file_bucket_object_key'"
                )
            )
            if res.first() is not None:
                log.warning("数据库迁移：rustfs_meta_data 唯一约束升级为 (owner_id, bucket, object_key)")
                await conn.execute(
                    text(
                        "ALTER TABLE rustfs_meta_data "
                        "DROP INDEX ux_file_bucket_object_key, "
                        "ADD UNIQUE KEY ux_file_owner_bucket_object_key (owner_id, bucket, object_key)"
                    )
                )
            if await _index_exists(conn, "storage_buckets", "ix_storage_buckets_name"):
                sql_row = (
                    await conn.execute(
                        text(
                            "SELECT NON_UNIQUE FROM information_schema.statistics "
                            "WHERE table_schema = DATABASE() AND table_name = 'storage_buckets' "
                            "AND index_name = 'ix_storage_buckets_name' LIMIT 1"
                        )
                    )
                ).first()
                if sql_row and int(sql_row[0]) == 0:
                    await conn.execute(
                        text(
                            "ALTER TABLE storage_buckets "
                            "DROP INDEX ix_storage_buckets_name, "
                            "ADD INDEX ix_storage_buckets_name (name)"
                        )
                    )
            if not await _index_exists(conn, "storage_buckets", "ux_storage_buckets_owner_name"):
                await conn.execute(
                    text(
                        "ALTER TABLE storage_buckets "
                        "ADD UNIQUE KEY ux_storage_buckets_owner_name (owner_id, name)"
                    )
                )
            if not await _index_exists(conn, "storage_settings", "ux_storage_settings_owner"):
                await conn.execute(
                    text(
                        "ALTER TABLE storage_settings "
                        "ADD UNIQUE INDEX ux_storage_settings_owner (owner_id)"
                    )
                )


async def init_models() -> None:
    # 确保模型已注册到 Base.metadata
    from app.db import models  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    # 补齐已有表缺失的列（如升级前已存在的 sync_logs 缺 task_id）
    await _ensure_columns()
    # 补齐高频查询路径的联合索引（老库升级后同样生效）
    await _ensure_indexes()


# 高频查询路径的联合索引：启动时幂等补齐（MySQL InnoDB Online DDL / SQLite CREATE INDEX）
_INDEX_SPECS = [
    # 公开代理 /proxy/plain/{bucket}/{key} 按 (bucket, object_key) 精确定位记录
    ("rustfs_meta_data", "ix_file_bucket_object_key", ("bucket", "object_key")),
    # 用户图库列表：owner_id + status 过滤并按创建时间排序/分页
    ("rustfs_meta_data", "ix_file_owner_status_created", ("owner_id", "status", "created_at")),
    # 平台级列表与回收站：status 过滤并按创建时间排序/分页
    ("rustfs_meta_data", "ix_file_status_created", ("status", "created_at")),
]


async def _ensure_indexes() -> None:
    """为已有大表补齐缺失的联合索引；已存在则跳过，失败只告警不影响启动。"""
    async with engine.begin() as conn:
        for table, name, cols in _INDEX_SPECS:
            try:
                if await _index_exists(conn, table, name):
                    continue
                cols_sql = ", ".join(cols)
                if _is_sqlite():
                    await conn.execute(
                        text(f"CREATE INDEX IF NOT EXISTS {name} ON {table} ({cols_sql})")
                    )
                else:
                    await conn.execute(
                        text(f"ALTER TABLE {table} ADD INDEX {name} ({cols_sql})")
                    )
                log.info("已补齐联合索引 %s(%s)", table, cols_sql)
            except Exception as e:
                log.warning("补齐索引 %s.%s 失败：%s", table, name, e)


async def _migrate_gateway_credentials() -> None:
    """旧库升级为「每用户多对 S3 网关密钥」（幂等）：

    - 旧单行凭据回填 owner_id（归属最早创建的管理员）；
    - 为 access_key_id / secret_access_key 建全局唯一索引（密钥不允许重复）。
    """
    async with engine.begin() as conn:
        try:
            admin_id = (
                await conn.execute(
                    text(
                        "SELECT id FROM users WHERE role = 'admin' "
                        "ORDER BY created_at ASC, id ASC LIMIT 1"
                    )
                )
            ).scalar()
            if admin_id is not None:
                await conn.execute(
                    text(
                        "UPDATE gateway_credentials SET owner_id = :aid "
                        "WHERE owner_id IS NULL"
                    ),
                    {"aid": admin_id},
                )
        except Exception as e:
            log.debug("回填 gateway_credentials.owner_id 跳过：%s", e)

    for column, index_name in (
        ("access_key_id", "ux_gateway_credentials_ak"),
        ("secret_access_key", "ux_gateway_credentials_sk"),
    ):
        try:
            async with engine.begin() as conn:
                if await _index_exists(conn, "gateway_credentials", index_name):
                    continue
                if _is_sqlite():
                    await conn.execute(
                        text(
                            f"CREATE UNIQUE INDEX IF NOT EXISTS {index_name} "
                            f"ON gateway_credentials ({column})"
                        )
                    )
                else:
                    await conn.execute(
                        text(
                            f"ALTER TABLE gateway_credentials "
                            f"ADD UNIQUE INDEX {index_name} ({column})"
                        )
                    )
        except Exception as e:
            log.warning("创建 gateway_credentials 唯一索引 %s 失败：%s", index_name, e)
