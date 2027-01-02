"""图片派生版本服务：缩略图、中等尺寸与压缩版（WebP）。

- 上传成功后由后台任务调用 `generate_variants(file_id)` 生成派生对象并落库；
- 对象保存在同桶 `derived/{file_id}/{kind}.webp`，源文件保持不变；
- 生成参数来自站点配置 `site_config.SiteConfig`（缩略图宽度、压缩质量等）；
- 任一步骤失败只影响对应版本，不影响源文件与元数据。
图片处理后端由 `app.services.imaging` 提供：优先 pyvips（libvips），不可用时回退 Pillow。
"""
import asyncio
from datetime import timedelta

from sqlalchemy import exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients import rustfs
from app.db.base import AsyncSessionLocal
from app.db.models import ImageVariant, RustfsMetaData
from app.services import imaging, site_config, usage_service
from app.utils.locks import get_refcounted_lock
from app.utils.log import get_logger
from app.utils.snowflake import gen_id
from app.utils.time import now_shanghai
from app.utils.url import build_output_url

log = get_logger("image")

VARIANT_KINDS = ("thumb", "medium", "compressed")
# gif / 动态 webp：原图保持动画，仅生成首帧静态缩略图（由 vips 处理；Pillow 回退返回空）
# avif / heic / heif：依赖 libvips 的对应 loader，缺失时渲染失败并记录 failed 供巡检重试
PROCESSABLE_EXTS = (
    "jpg", "jpeg", "png", "webp", "bmp", "tif", "tiff", "gif", "avif", "heic", "heif",
)
_PROCESSABLE_MIMES = (
    "image/jpeg", "image/png", "image/webp", "image/bmp", "image/tiff",
    "image/gif", "image/avif", "image/heic", "image/heif",
)
MAX_VARIANT_ATTEMPTS = 3

# 后台任务可能在同进程并发执行（连续上传多张图）。
# - 同一文件的生成请求用「每文件锁」合并，避免重复下载/重复编码；
# - 不同文件之间限制并行数，既能让批量补生成提速，又不会一次性压垮存储与 CPU。
# 锁与信号量按事件循环隔离：测试等场景可能为每次用例创建新的 loop。
_MAX_CONCURRENT_GENERATE = 3
# 引用计数锁：文件生成结束后自动移除对应条目，不会随图片总量无限增长
_file_locks: dict[tuple[int, int], object] = {}
_generate_semaphores: dict[int, asyncio.Semaphore] = {}


def _loop_id() -> int:
    return id(asyncio.get_running_loop())


def _file_lock(file_id: int):
    key = (_loop_id(), int(file_id))
    return get_refcounted_lock(_file_locks, key)


def _generate_semaphore() -> asyncio.Semaphore:
    lid = _loop_id()
    sem = _generate_semaphores.get(lid)
    if sem is None:
        sem = asyncio.Semaphore(_MAX_CONCURRENT_GENERATE)
        _generate_semaphores[lid] = sem
    return sem


def is_processable(rec: RustfsMetaData | None) -> bool:
    if rec is None or rec.status != 1:
        return False
    ext = (rec.ext or "").lower()
    if ext in PROCESSABLE_EXTS:
        return True
    return bool(rec.content_type and rec.content_type in _PROCESSABLE_MIMES)


def _render_variants(data: bytes, cfg: site_config.SiteConfig) -> list[dict]:
    """纯 CPU 的图片处理：返回各派生版本字节与尺寸（在线程池中执行）。"""
    info = imaging.probe(data)
    if info is None:
        return []

    specs: list[tuple[str, int, int, bool]] = [
        ("thumb", int(cfg.thumb_max_width), 76, True),
        ("medium", int(cfg.medium_max_width), 80, False),
    ]
    # 动图（GIF / 动态 WebP / 动态 AVIF）：原图保持动画，仅生成首帧静态缩略图与中图；
    # 不生成「压缩版」——静态 WebP 会丢失动画，不能代表原图。
    if cfg.compress_enabled and not info.animated:
        specs.append(
            ("compressed", int(cfg.compress_max_width), int(cfg.compress_quality), False)
        )

    results: list[dict] = []
    for kind, max_w, quality, always in specs:
        if max_w <= 0:
            continue
        if kind == "medium" and not always and info.width <= int(cfg.thumb_max_width):
            # 源图本身小于缩略图尺寸：无需再生成一份中等尺寸
            continue
        rendered = imaging.render(
            data,
            width=max_w,
            resize="fit",
            allow_upscale=False,
            fmt="webp",
            quality=quality,
            info=info,
            first_frame=info.animated,
        )
        if rendered is None:
            continue
        if kind == "compressed" and len(rendered.data) >= len(data) * 0.98:
            # 压缩后没有明显收益（小图 / 已是高效格式）则跳过存储
            log.debug(
                "压缩版无明显收益，跳过 kind=%s src=%d out=%d", kind, len(data), len(rendered.data)
            )
            continue
        results.append(
            {
                "variant": kind,
                "data": rendered.data,
                "width": rendered.width,
                "height": rendered.height,
                "size": len(rendered.data),
                "format": "webp",
            }
        )
    return results


async def _download(bucket: str, object_key: str, owner_id: int | None = None) -> bytes:
    chunks: list[bytes] = []
    async for chunk in rustfs.iter_object(object_key, bucket=bucket, owner_id=owner_id):
        chunks.append(chunk)
    return b"".join(chunks)


async def _mark_failed(file_id: int, message: str, *, kind: str = "thumb") -> None:
    """记录派生失败（供巡检重试与前端查看），不影响源文件；仅记录首次失败原因。"""
    try:
        async with AsyncSessionLocal() as session:
            row = (
                await session.execute(
                    select(ImageVariant).where(
                        ImageVariant.file_id == file_id, ImageVariant.variant == kind
                    )
                )
            ).scalars().first()
            if row is None:
                row = ImageVariant(id=gen_id(), file_id=file_id, variant=kind)
                session.add(row)
            row.attempts = int(row.attempts or 0) + 1
            row.error = message[:500]
            row.status = "failed"
            row.updated_at = now_shanghai()
            await session.commit()
    except Exception as e:  # 记录失败状态本身不应抛错
        log.debug("记录派生失败状态出错 file_id=%s error=%s", file_id, e)


async def generate_variants(file_id: int) -> list[ImageVariant]:
    """为指定文件生成派生版本并落库；返回已生成的记录列表。

    同一文件的并发请求只执行一次生成；不同文件最多并行 ``_MAX_CONCURRENT_GENERATE`` 个。
    """
    async with _file_lock(file_id):
        async with _generate_semaphore():
            return await _generate_variants_locked(file_id)


async def _generate_variants_locked(file_id: int) -> list[ImageVariant]:
    try:
        cfg = site_config.get_site_config()
        if not cfg.image_process_enabled:
            return []
        return await _generate_variants(file_id, cfg)
    except Exception as e:
        # 后台任务（或按需补生成）异常不应冒泡到 ASGI 层影响响应连接，仅记录告警
        log.warning("图片派生生成异常 file_id=%s error=%s", file_id, e)
        return []


async def _generate_variants(file_id: int, cfg: site_config.SiteConfig) -> list[ImageVariant]:
    async with AsyncSessionLocal() as session:
        rec = await session.get(RustfsMetaData, file_id)
        if not is_processable(rec):
            return []
        # 归还连接：下载原图与渲染耗时较长，生成期间不占用连接池
        await session.commit()
        try:
            data = await _download(rec.bucket, rec.object_key, owner_id=rec.owner_id)
        except Exception as e:
            log.warning("图片派生生成失败：下载源对象出错 file_id=%s error=%s", file_id, e)
            await _mark_failed(file_id, f"下载源对象失败：{e}")
            return []
        try:
            rendered = await asyncio.to_thread(_render_variants, data, cfg)
        except Exception as e:
            log.warning("图片派生生成失败：解析图片出错 file_id=%s error=%s", file_id, e)
            await _mark_failed(file_id, f"解析图片失败：{e}")
            return []

        if not rendered:
            # 无法产出任何派生（如 Pillow 回退遇到动图/HEIC）：记录 skipped 占位，
            # 避免巡检把该文件当成「还没处理」反复重试
            existing_rows = await list_variants(session, rec.id)
            if not existing_rows:
                session.add(
                    ImageVariant(
                        id=gen_id(), file_id=rec.id, variant="thumb",
                        status="skipped", error="当前处理引擎不支持生成派生版本",
                        updated_at=now_shanghai(),
                    )
                )
                await session.commit()
            return []

        out_rows: list[ImageVariant] = []
        for item in rendered:
            kind = item["variant"]
            object_key = f"derived/{rec.id}/{kind}.webp"
            existing = (
                await session.execute(
                    select(ImageVariant).where(
                        ImageVariant.file_id == rec.id, ImageVariant.variant == kind
                    )
                )
            ).scalars().first()
            try:
                await rustfs.upload_bytes(
                    item["data"], object_key, "image/webp", bucket=rec.bucket,
                    owner_id=rec.owner_id,
                )
                url = build_output_url(object_key, rec.bucket, owner_id=rec.owner_id)
                if existing is None:
                    existing = ImageVariant(
                        id=gen_id(), file_id=rec.id, variant=kind
                    )
                    session.add(existing)
                existing.bucket = rec.bucket
                existing.object_key = object_key
                existing.url = url
                existing.format = item["format"]
                existing.width = item["width"]
                existing.height = item["height"]
                existing.size = item["size"]
                existing.status = "ready"
                existing.error = None
                existing.attempts = 0
                existing.updated_at = now_shanghai()
                out_rows.append(existing)
            except Exception as e:
                log.warning(
                    "图片派生存储失败 file_id=%s kind=%s error=%s", rec.id, kind, e
                )
                if existing is None:
                    existing = ImageVariant(id=gen_id(), file_id=rec.id, variant=kind)
                    session.add(existing)
                existing.status = "failed"
                existing.error = str(e)[:500]
                existing.attempts = int(existing.attempts or 0) + 1
                existing.updated_at = now_shanghai()
        await session.commit()
        if out_rows:
            try:
                await usage_service.refresh_owner(session, rec.owner_id)
            except Exception as e:
                log.warning("派生生成后刷新占用快照失败 owner=%s error=%s", rec.owner_id, e)
            log.info(
                "图片派生生成完成 file_id=%s variants=%s",
                file_id, [r.variant for r in out_rows],
            )
        return out_rows


async def list_variants(session: AsyncSession, file_id: int) -> list[ImageVariant]:
    res = await session.execute(
        select(ImageVariant)
        .where(ImageVariant.file_id == file_id)
        .order_by(ImageVariant.variant.asc())
    )
    return list(res.scalars().all())


async def get_variant(
    session: AsyncSession, file_id: int, kind: str
) -> ImageVariant | None:
    res = await session.execute(
        select(ImageVariant).where(
            ImageVariant.file_id == file_id, ImageVariant.variant == kind
        )
    )
    return res.scalars().first()


async def backfill_missing(
    session: AsyncSession, limit: int = 20, owner_id: int | None = None
) -> list[int]:
    """找出尚未生成缩略图的图片（最多 limit 个）并逐个生成，返回处理的文件 ID。

    传入 owner_id 时只处理该用户自己的图片（管理员手动触发时互不越界）。
    """
    done = select(ImageVariant.file_id).where(ImageVariant.variant == "thumb")
    cond = [
        RustfsMetaData.status == 1,
        ~RustfsMetaData.object_key.like("derived/%"),
        RustfsMetaData.ext.in_(list(PROCESSABLE_EXTS)),
        ~RustfsMetaData.id.in_(done),
    ]
    if owner_id is not None:
        cond.append(RustfsMetaData.owner_id == owner_id)
    stmt = (
        select(RustfsMetaData.id)
        .where(*cond)
        .order_by(RustfsMetaData.created_at.desc())
        .limit(max(1, min(int(limit or 20), 100)))
    )
    ids = list((await session.execute(stmt)).scalars().all())
    for fid in ids:
        await generate_variants(fid)
    return ids


async def cleanup_variants(
    session: AsyncSession, file_id: int, owner_id: int | None = None
) -> None:
    """删除文件时清理派生对象与记录（best-effort，失败仅告警）。"""
    rows = await list_variants(session, file_id)
    for row in rows:
        if row.object_key:
            try:
                await rustfs.delete_object(
                    row.object_key, bucket=row.bucket, owner_id=owner_id
                )
            except Exception as e:
                log.warning(
                    "清理派生对象失败 file_id=%s kind=%s error=%s", file_id, row.variant, e
                )
        await session.delete(row)
    if rows:
        await session.commit()
        if owner_id is not None:
            try:
                await usage_service.refresh_owner(session, owner_id)
            except Exception as e:
                log.warning("派生清理后刷新占用快照失败 owner=%s error=%s", owner_id, e)


async def sweep_pending(limit: int = 5) -> list[int]:
    """巡检补生成：兜底 BackgroundTasks 因进程重启丢失或失败的任务。

    只处理两类文件（避免与刚上传的后台任务抢跑）：
    1. 入库超过 2 分钟、尚未生成任何派生记录的图片；
    2. 派生失败且重试次数未超上限、距上次失败超过 10 分钟的图片。
    """
    now = now_shanghai()
    created_cutoff = now - timedelta(seconds=120)
    retry_cutoff = now - timedelta(minutes=10)
    has_any_variant = exists().where(ImageVariant.file_id == RustfsMetaData.id)
    failed_retryable = exists().where(
        ImageVariant.file_id == RustfsMetaData.id,
        ImageVariant.status == "failed",
        ImageVariant.attempts < MAX_VARIANT_ATTEMPTS,
        ImageVariant.updated_at < retry_cutoff,
    )
    stmt = (
        select(RustfsMetaData.id)
        .where(
            RustfsMetaData.status == 1,
            ~RustfsMetaData.object_key.like("derived/%"),
            RustfsMetaData.ext.in_(list(PROCESSABLE_EXTS)),
            or_(
                (~has_any_variant) & (RustfsMetaData.created_at < created_cutoff),
                failed_retryable,
            ),
        )
        .order_by(RustfsMetaData.created_at.desc())
        .limit(max(1, min(int(limit or 5), 50)))
    )
    async with AsyncSessionLocal() as session:
        ids = [int(i) for i in (await session.execute(stmt)).scalars().all()]
    for fid in ids:
        await generate_variants(fid)
    if ids:
        log.info("派生巡检补生成 processed=%s", ids)
    return ids
