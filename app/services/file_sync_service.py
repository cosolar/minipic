"""文件同步、批量回填与存储差异比对。

从 file_service 拆分而来：负责 RustFS ↔ 数据库的同步（sync_from_rustfs）、
差异分析（diff_with_rustfs / repair_diff）以及历史 md5 回填。
"""
import asyncio
import hashlib

import anyio
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from tenacity import retry, stop_after_attempt, wait_exponential

from app.clients import rustfs
from app.db.base import AsyncSessionLocal
from app.db.models import RustfsMetaData
from app.services import usage_service
from app.services.file_service import _EXT_CONTENT_TYPE, _MD5_RE
from app.utils.hash import md5_of_bytes
from app.utils.image import (
    PROBE_HEAD_BYTES,
    dimensions_from_metadata,
    image_size_from_bytes,
)
from app.utils.log import get_logger
from app.utils.snowflake import gen_id
from app.utils.time import now_shanghai, to_shanghai
from app.utils.url import build_output_url, get_ext

log = get_logger("file-sync")


def _etag_to_md5(etag: str) -> str | None:
    """从 S3 ETag 推导 MD5。

    S3 单分片上传对象的 ETag 即内容 MD5（32 位十六进制）；
    多分片上传的 ETag 形如 "xxxx-N"，不是 MD5，此时返回 None。
    """
    if not etag:
        return None
    return etag if _MD5_RE.match(etag) else None


async def backfill_md5_from_etag(session: AsyncSession, batch_size: int = 2000) -> int:
    """为 md5 缺失的历史记录回填内容 MD5（零下载，仅用库内数据）。

    老版本上传/同步未落 md5 字段，导致新上传的内容去重（get_by_md5）
    查不到这些记录，同一张图会被重复入库。S3 单分片上传的 ETag 即内容
    MD5（32 位十六进制），可直接补写 md5，无需访问 RustFS。

    多分片上传的 ETag 形如 "xxx-N"（非 MD5）以及 etag 缺失的记录
    无法由此推导，保持跳过。返回实际回填条数。
    """
    filled = 0
    offset = 0
    while True:
        stmt = (
            select(RustfsMetaData)
            .where(or_(RustfsMetaData.md5.is_(None), RustfsMetaData.md5 == ""))
            .order_by(RustfsMetaData.id)
            .offset(offset)
            .limit(batch_size)
        )
        rows = list((await session.execute(stmt)).scalars().all())
        if not rows:
            break
        offset += len(rows)
        changed = []
        for rec in rows:
            md5 = _etag_to_md5((rec.etag or "").strip('"'))
            if md5:
                changed.append({"id": rec.id, "md5": md5})
        if changed:
            await session.run_sync(
                lambda s: s.bulk_update_mappings(RustfsMetaData, changed)
            )
            await session.commit()
            filled += len(changed)
        if len(rows) < batch_size:
            break
    return filled


async def backfill_md5_from_storage(
    session: AsyncSession, batch_size: int = 2000, max_workers: int = 8
) -> dict:
    """为仍缺失 md5 的历史记录回填：从 RustFS 下载对象计算内容 MD5。

    仅处理 etag 无法推导 md5 的记录（多分片上传 etag 形如 "xxx-N"、或 etag 缺失），
    逐对象下载计算后批量落库。best-effort：单个对象失败仅记日志跳过，不中断整体。
    首次运行后残留集合为空，后续启动零开销。返回 {"filled": n, "failed": n}。
    """
    filled = failed = 0
    offset = 0
    sem = asyncio.Semaphore(max_workers)

    async def _hash_one(rec: RustfsMetaData) -> dict | None:
        async with sem:
            try:
                chunks: list[bytes] = []
                async for chunk in rustfs.iter_object(
                    rec.object_key, bucket=rec.bucket, owner_id=rec.owner_id
                ):
                    chunks.append(chunk)
                return {"id": rec.id, "md5": md5_of_bytes(b"".join(chunks))}
            except Exception as e:
                log.warning(
                    "md5 下载回填失败 id=%s key=%s error=%s", rec.id, rec.object_key, e
                )
                return None

    while True:
        stmt = (
            select(RustfsMetaData)
            .where(or_(RustfsMetaData.md5.is_(None), RustfsMetaData.md5 == ""))
            .order_by(RustfsMetaData.id)
            .offset(offset)
            .limit(batch_size)
        )
        rows = list((await session.execute(stmt)).scalars().all())
        if not rows:
            break
        offset += len(rows)
        results = await asyncio.gather(*(_hash_one(r) for r in rows))
        updates = [r for r in results if r]
        if updates:
            await session.run_sync(
                lambda s: s.bulk_update_mappings(RustfsMetaData, updates)
            )
            await session.commit()
            filled += len(updates)
        failed += len(rows) - len(updates)
        if len(rows) < batch_size:
            break
    return {"filled": filled, "failed": failed}


def _source_changed(rec, obj: dict, file_time) -> bool:
    """判断 RustFS 源对象是否相比库中记录发生了变化。

    仅比较 etag / size：这两项是对象内容的指纹，覆盖上传必然改变其中之一，
    足以判定内容是否变更，用于 force=False 时的增量同步——
    未变动的记录保留原有已富集元数据（宽高/备注等）并跳过。

    注意：不要把 updated_at 纳入比较。MySQL DATETIME 默认精度为秒，
    而 RustFS 的 LastModified 带微秒，入库时会被截断，导致下次比对必然不等，
    增量同步会退化成"每次全量覆写"，并连带覆盖原始 created_at。
    """
    if (rec.etag or "").strip('"') != (obj["etag"] or "").strip('"'):
        return True
    if rec.size != obj["size"]:
        return True
    return False


# 平台自用命名空间：这些前缀下的对象由平台生成，不属于用户对象，
# 同步/差异分析/图库查询都必须隔离，否则会把缩略图当用户图导入并循环膨胀。
INTERNAL_PREFIXES = ("derived/",)


def is_internal_key(key: str) -> bool:
    return any((key or "").startswith(p) for p in INTERNAL_PREFIXES)


async def _existing_by_key(
    session: AsyncSession, bucket: str, prefix: str = "", owner_id: int | None = None
) -> dict:
    """返回 {object_key: RustfsMetaData}，包含全部状态（回收站/缺失也占着 key）。

    必须包含非正常状态：unique(owner_id, bucket, object_key) 约束下，若忽略
    回收站/缺失记录，同步会尝试重新插入同 key 记录而冲突；调用方再按状态区分处理。
    多租户：同步只处理该租户（owner_id）名下的记录，不同租户同名桶互不干扰。
    """
    stmt = select(RustfsMetaData).where(
        RustfsMetaData.bucket == bucket,
        ~RustfsMetaData.object_key.like("derived/%"),
    )
    if owner_id is not None:
        stmt = stmt.where(RustfsMetaData.owner_id == owner_id)
    if prefix:
        stmt = stmt.where(RustfsMetaData.object_key.like(f"{prefix}%"))
    res = await session.execute(stmt)
    return {r.object_key: r for r in res.scalars().all()}


_IMAGE_DIM_EXTS = frozenset(
    {"jpg", "jpeg", "png", "gif", "webp", "bmp", "tif", "tiff", "avif", "ico", "svg", "heic", "heif"}
)


def is_dimension_probe_ext(ext: str | None) -> bool:
    """只有这些扩展名的对象才需要读取图片头提取分辨率。"""
    return (ext or "").lower() in _IMAGE_DIM_EXTS


async def _download_md5_with_head(
    bucket: str, key: str, owner_id: int | None = None
) -> tuple[str | None, bytes]:
    """流式下载对象计算 MD5，同时保留前 PROBE_HEAD_BYTES 字节用于提取分辨率。

    一次下载同时完成 md5 与宽高解析，避免对同一对象重复请求。
    """
    try:
        h = hashlib.md5()
        head = bytearray()
        async for chunk in rustfs.iter_object(key, bucket=bucket, owner_id=owner_id):
            h.update(chunk)
            if len(head) < PROBE_HEAD_BYTES:
                head.extend(chunk[: PROBE_HEAD_BYTES - len(head)])
        return h.hexdigest(), bytes(head)
    except Exception as e:
        log.warning("同步下载计算 md5 失败 bucket=%s key=%s error=%s", bucket, key, e)
        return None, b""


async def _probe_dimensions(
    bucket: str, key: str, owner_id: int | None = None
) -> tuple[int | None, int | None]:
    """解析对象图片分辨率：优先读对象元数据（零字节下载），缺失再 Range 取头部。"""
    try:
        head_meta = await rustfs.head_object(key, bucket=bucket, owner_id=owner_id)
        w, h = dimensions_from_metadata((head_meta or {}).get("Metadata"))
        if w and h:
            return w, h
    except Exception as e:
        log.debug("同步读取对象元数据失败 bucket=%s key=%s error=%s", bucket, key, e)
    head = bytearray()
    try:
        async for chunk in rustfs.iter_object(
            key, bucket=bucket, byte_range=(0, PROBE_HEAD_BYTES - 1), owner_id=owner_id
        ):
            head.extend(chunk)
            if len(head) >= PROBE_HEAD_BYTES:
                break
    except Exception as e:
        log.debug("同步探测分辨率失败 bucket=%s key=%s error=%s", bucket, key, e)
        return None, None
    return image_size_from_bytes(bytes(head))


async def _resolve_sync_owner(
    session: AsyncSession, bucket: str, owner_id: int | None
) -> int | None:
    """确定某个桶的同步归属用户：个人专属桶按桶名反推用户，其余用传入的 owner。

    管理员可对任意桶发起同步/差异修复。个人专属桶 u{uid} 内的对象归属该用户，
    若仍按管理员 owner_id 查重会找不到用户已有记录并重复导入一份管理员名下记录，
    导致元数据重复与配额重复计算，因此这里必须优先按桶名还原真实归属。
    """
    from app.utils.bucket import personal_bucket_owner_id

    uid = personal_bucket_owner_id(bucket)
    if uid is not None:
        return uid
    if owner_id is None:
        from app.services import user_service

        return await user_service.platform_owner_id(session)
    return owner_id


async def sync_from_rustfs(
    session: AsyncSession,
    bucket: str,
    prefix: str = "",
    force: bool = False,
    batch_size: int = 2000,
    max_workers: int = 8,
    owner_id: int | None = None,
    fill_image_size: bool = True,
) -> dict:
    """从 RustFS 全量同步元数据到 MySQL（并发分批写入，适配十万级对象）。

    - 仅同步用户对象：`derived/` 等平台内部前缀一律忽略
    - 桶内对象在 MySQL 不存在：批量插入新记录（md5 为空时同步补算）
    - fill_image_size=True 时读取图片头部（S3 Range 前 64KB）提取 width/height 写入表字段；
      需要补算 md5 时复用同一次全量下载，不额外发请求
    - 记录在回收站（status=0）：不触碰，保持回收站状态
    - 记录标记为缺失（status=2）且对象重新出现：恢复为正常并更新字段
    - 已存在且 force=True：不论是否变化，批量覆盖 size/etag/md5/时间等字段
    - 已存在且 force=False：智能增量——etag/size 变化、md5 为空、或图片分辨率缺失时更新；
      未变化的保留原有已富集元数据（md5/宽高/备注等）并跳过
    - 对账：本次列举中未出现的正常记录标记为 status=2（缺失），不再静默保留假数据
    返回 created/updated/skipped/total/missing/dimensions（dimensions=本次写入分辨率的条数）。
    """
    owner_id = await _resolve_sync_owner(session, bucket, owner_id)

    existing = await _existing_by_key(session, bucket, prefix, owner_id=owner_id)

    now = now_shanghai()
    created = skipped = updated = total = missing = dimensions = 0
    seen: set[str] = set()

    limiter = anyio.CapacityLimiter(max_workers)
    tasks: set[asyncio.Task] = set()
    pending_create: list[dict] = []
    pending_update: list[dict] = []
    probe_entries: list[tuple[dict, str]] = []
    dims_cache: dict[str, tuple[int | None, int | None]] = {}

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=0.5, min=0.5, max=5),
        reraise=True,
    )
    async def _flush(items: list[dict], is_update: bool) -> None:
        async with limiter:
            async with AsyncSessionLocal() as s:
                if is_update:
                    await s.run_sync(
                        lambda sess: sess.bulk_update_mappings(RustfsMetaData, items)
                    )
                else:
                    await s.run_sync(
                        lambda sess: sess.bulk_insert_mappings(RustfsMetaData, items)
                    )
                await s.commit()

    async def _resolve_dims() -> None:
        """并发探测待写入行的分辨率，原地补进 bulk mapping（命中缓存则不重复请求）。"""
        nonlocal dimensions
        if not probe_entries:
            return
        to_probe = list(dict.fromkeys(key for _, key in probe_entries if key not in dims_cache))
        if to_probe:
            async def _one(key: str):
                async with limiter:
                    return key, await _probe_dimensions(bucket, key, owner_id=owner_id)

            pairs = await asyncio.gather(*(_one(k) for k in to_probe))
            dims_cache.update(pairs)
        for row, key in probe_entries:
            w, h = dims_cache.get(key, (None, None))
            if w and h:
                row["width"] = w
                row["height"] = h
                dimensions += 1
        probe_entries.clear()

    async for obj in rustfs.iter_objects(bucket, prefix, owner_id=owner_id):
        key = obj["key"]
        if is_internal_key(key):
            continue
        total += 1
        seen.add(key)
        ext = get_ext(key, None)
        probe_ext = fill_image_size and is_dimension_probe_ext(ext)
        url = build_output_url(key, bucket, owner_id=owner_id)
        content_type = _EXT_CONTENT_TYPE.get(ext or "")
        rec = existing.get(key)
        md5 = _etag_to_md5(obj["etag"])
        need_md5 = rec is not None and not (rec.md5 or "").strip()
        if need_md5 and not md5:
            md5, head = await _download_md5_with_head(bucket, key, owner_id=owner_id)
            if probe_ext:
                dims_cache[key] = image_size_from_bytes(head)
        file_time = to_shanghai(obj.get("last_modified")) or now

        if rec is not None and rec.status == 0:
            # 回收站中的对象仍在桶里：保持软删状态，等恢复或到期清理
            skipped += 1
            continue

        if rec is None:
            if not md5:
                md5, head = await _download_md5_with_head(bucket, key, owner_id=owner_id)
                if probe_ext:
                    dims_cache[key] = image_size_from_bytes(head)
            row = {
                "id": gen_id(),
                "bucket": bucket,
                "object_key": key,
                "file_name": key.split("/")[-1],
                "ext": ext,
                "md5": md5,
                "etag": obj["etag"],
                "size": obj["size"],
                "content_type": content_type,
                "url": url,
                "acl": "public-read",
                "owner_id": owner_id,
                "status": 1,
                "created_at": file_time,
                "updated_at": file_time,
            }
            pending_create.append(row)
            created += 1
            if probe_ext:
                probe_entries.append((row, key))
        elif (
            rec.status == 2
            or force
            or _source_changed(rec, obj, file_time)
            or (need_md5 and md5)
            or (probe_ext and (rec.width is None or rec.height is None))
        ):
            row = {
                "id": rec.id,
                "md5": md5,
                "etag": obj["etag"],
                "size": obj["size"],
                "ext": ext,
                "content_type": content_type or rec.content_type,
                "url": url,
                "status": 1,
                "deleted_at": None,
                "deleted_by": None,
                "updated_at": file_time,
            }
            pending_update.append(row)
            updated += 1
            if probe_ext and (
                force
                or _source_changed(rec, obj, file_time)
                or rec.width is None
                or rec.height is None
            ):
                probe_entries.append((row, key))
        else:
            skipped += 1

        # 触发落库前必须先解析完分辨率，避免写出缺宽高的半成品
        if (
            len(probe_entries) >= 128
            or len(pending_create) >= batch_size
            or len(pending_update) >= batch_size
        ):
            await _resolve_dims()
        if len(pending_create) >= batch_size:
            tasks.add(asyncio.create_task(_flush(pending_create, False)))
            pending_create = []
        if len(pending_update) >= batch_size:
            tasks.add(asyncio.create_task(_flush(pending_update, True)))
            pending_update = []

    await _resolve_dims()
    if pending_create:
        tasks.add(asyncio.create_task(_flush(pending_create, False)))
    if pending_update:
        tasks.add(asyncio.create_task(_flush(pending_update, True)))

    # 对账：范围内的正常记录在存储端已不存在 → 标记缺失（status=2），不再当作可用图片
    gone = [
        {
            "id": r.id,
            "status": 2,
            "updated_at": now,
        }
        for key, r in existing.items()
        if r.status == 1 and key not in seen
    ]
    if gone:
        missing = len(gone)
        tasks.add(asyncio.create_task(_flush(gone, True)))

    if tasks:
        await asyncio.gather(*tasks)

    # 同步会批量新增/更新/标记缺失记录，完成后刷新相关用户的占用快照
    try:
        if owner_id is not None:
            await usage_service.refresh_owner(session, owner_id)
        else:
            await usage_service.refresh_all(session)
    except Exception as e:
        log.warning("同步后刷新存储占用快照失败：%s", e)

    return {
        "total": total,
        "created": created,
        "updated": updated,
        "skipped": skipped,
        "missing": missing,
        "dimensions": dimensions,
    }


async def diff_with_rustfs(
    session: AsyncSession, bucket: str, prefix: str = "", owner_id: int | None = None
) -> dict:
    """对比 MySQL 与 RustFS 的对象差异（仅用户对象，忽略 derived/ 前缀）：

    - only_in_mysql：仅 MySQL 有（存储端已删）的正常记录，孤儿元数据
    - only_in_rustfs：仅 RustFS 有（MySQL 缺失元数据）
    - mismatch：两侧都有但 size/etag 不一致
    - missing_dimensions：图片记录中 width/height 为空的条数（一键修复可补全）
    - derived_metadata：历史误入元数据表的平台派生对象记录（修复时清理元数据）
    """
    owner_id = await _resolve_sync_owner(session, bucket, owner_id)
    objects = [
        o
        for o in await rustfs.list_objects(bucket, prefix, owner_id=owner_id)
        if not is_internal_key(o["key"])
    ]
    rustfs_map = {o["key"]: o for o in objects}
    existing = await _existing_by_key(session, bucket, prefix, owner_id=owner_id)

    polluted_stmt = select(func.count()).select_from(RustfsMetaData).where(
        RustfsMetaData.bucket == bucket,
        RustfsMetaData.object_key.like("derived/%"),
    )
    if owner_id is not None:
        polluted_stmt = polluted_stmt.where(
            or_(RustfsMetaData.owner_id == owner_id, RustfsMetaData.owner_id.is_(None))
        )
    polluted = int((await session.execute(polluted_stmt)).scalar_one() or 0)

    only_in_mysql: list[str] = []
    only_in_rustfs: list[str] = []
    mismatch: list[dict] = []
    missing_dimensions = 0

    for key, rec in existing.items():
        if key not in rustfs_map:
            # 回收站/缺失记录本来就不在正常集合里，不算差异
            if rec.status == 1:
                only_in_mysql.append(key)
        elif rec.status == 1:
            o = rustfs_map[key]
            mysql_etag = (rec.etag or "").strip('"')
            if rec.size != o["size"] or mysql_etag != o["etag"]:
                mismatch.append(
                    {
                        "key": key,
                        "mysql_size": rec.size,
                        "rustfs_size": o["size"],
                        "mysql_etag": rec.etag,
                        "rustfs_etag": o["etag"],
                    }
                )
            if is_dimension_probe_ext(rec.ext or get_ext(key, None)) and (
                rec.width is None or rec.height is None
            ):
                missing_dimensions += 1

    for key in rustfs_map:
        # 存储端重新出现但库中仍是「缺失」状态（status=2）也计入，修复时可复活
        if key not in existing or existing[key].status == 2:
            only_in_rustfs.append(key)

    return {
        "bucket": bucket,
        "prefix": prefix,
        "rustfs_count": len(rustfs_map),
        "mysql_count": sum(1 for r in existing.values() if r.status == 1),
        "only_in_mysql": only_in_mysql,
        "only_in_rustfs": only_in_rustfs,
        "mismatch": mismatch,
        "counts": {
            "only_in_mysql": len(only_in_mysql),
            "only_in_rustfs": len(only_in_rustfs),
            "mismatch": len(mismatch),
            "missing_dimensions": missing_dimensions,
            "derived_metadata": polluted,
        },
    }


async def repair_diff(
    session: AsyncSession,
    bucket: str,
    prefix: str = "",
    operator: str | None = None,
    owner_id: int | None = None,
) -> dict:
    """一键修复差异：导入存储端新增对象、更新不一致字段、标记存储端缺失记录、
    复活重新出现的缺失记录，并清理历史上误入库的 derived/ 元数据记录（只删元数据，不动对象）。"""
    owner_id = await _resolve_sync_owner(session, bucket, owner_id)

    objects = [
        o
        for o in await rustfs.list_objects(bucket, prefix, owner_id=owner_id)
        if not is_internal_key(o["key"])
    ]
    rustfs_map = {o["key"]: o for o in objects}
    existing = await _existing_by_key(session, bucket, prefix, owner_id=owner_id)
    now = now_shanghai()

    imported = updated = missing = revived = dimensions = 0
    dims_cache: dict[str, tuple[int | None, int | None]] = {}

    async def _dimensions(key: str) -> tuple[int | None, int | None]:
        if key not in dims_cache:
            dims_cache[key] = await _probe_dimensions(bucket, key, owner_id=owner_id)
        return dims_cache[key]

    for key, o in rustfs_map.items():
        rec = existing.get(key)
        ext = get_ext(key, None)
        probe_ext = is_dimension_probe_ext(ext)
        content_type = _EXT_CONTENT_TYPE.get(ext or "")
        md5 = _etag_to_md5(o["etag"])
        if rec is not None and rec.status == 0:
            continue
        if rec is None:
            if not md5:
                md5, head = await _download_md5_with_head(bucket, key, owner_id=owner_id)
                if probe_ext:
                    dims_cache[key] = image_size_from_bytes(head)
            w, h = await _dimensions(key) if probe_ext else (None, None)
            file_time = to_shanghai(o.get("last_modified")) or now
            session.add(
                RustfsMetaData(
                    id=gen_id(),
                    bucket=bucket,
                    object_key=key,
                    file_name=key.split("/")[-1],
                    ext=ext,
                    md5=md5,
                    etag=o["etag"],
                    size=o["size"],
                    content_type=content_type,
                    width=w,
                    height=h,
                    url=build_output_url(key, bucket, owner_id=owner_id),
                    acl="public-read",
                    owner_id=owner_id,
                    status=1,
                    created_at=file_time,
                    updated_at=file_time,
                )
            )
            imported += 1
            if w and h:
                dimensions += 1
            continue
        changed_content = (
            rec.size != o["size"]
            or (rec.etag or "").strip('"') != o["etag"]
        )
        changed = (
            changed_content
            or (rec.md5 or "") != (md5 or rec.md5 or "")
            or (probe_ext and (rec.width is None or rec.height is None))
        )
        was_missing = rec.status == 2
        if was_missing:
            rec.status = 1
            rec.deleted_at = None
            rec.deleted_by = None
            revived += 1
        if changed or was_missing:
            if probe_ext and (
                rec.width is None or rec.height is None or changed_content
            ):
                w, h = await _dimensions(key)
                if w and h:
                    rec.width = w
                    rec.height = h
                    dimensions += 1
            rec.size = o["size"]
            rec.etag = o["etag"]
            rec.md5 = md5 or rec.md5
            rec.ext = ext or rec.ext
            rec.content_type = content_type or rec.content_type
            rec.url = build_output_url(key, bucket, owner_id=owner_id)
            rec.updated_at = to_shanghai(o.get("last_modified")) or now
            updated += 1

    for key, rec in existing.items():
        if rec.status == 1 and key not in rustfs_map:
            rec.status = 2
            rec.updated_at = now
            missing += 1

    # 历史污染记录：派生对象被同步入库的元数据，删除记录即可（派生对象仍被真实文件使用，不删对象）
    polluted_stmt = select(RustfsMetaData).where(
        RustfsMetaData.bucket == bucket,
        RustfsMetaData.object_key.like("derived/%"),
    )
    if owner_id is not None:
        polluted_stmt = polluted_stmt.where(
            or_(RustfsMetaData.owner_id == owner_id, RustfsMetaData.owner_id.is_(None))
        )
    polluted_rows = (await session.execute(polluted_stmt)).scalars().all()
    cleaned = len(polluted_rows)
    for row in polluted_rows:
        await session.delete(row)

    await session.commit()
    try:
        if owner_id is not None:
            await usage_service.refresh_owner(session, owner_id)
        else:
            await usage_service.refresh_all(session)
    except Exception as e:
        log.warning("修复后刷新存储占用快照失败：%s", e)
    log.info(
        "差异修复完成 operator=%s bucket=%s imported=%d updated=%d missing=%d revived=%d cleaned=%d dimensions=%d",
        operator, bucket, imported, updated, missing, revived, cleaned, dimensions,
    )
    return {
        "imported": imported,
        "updated": updated,
        "missing": missing,
        "revived": revived,
        "cleaned_derived": cleaned,
        "dimensions": dimensions,
    }
