"""按内容 MD5 清理网关元数据与存储中的历史重复文件。

背景：内容去重功能上线前上传的同一内容，会以多个 key/对象真实存在于
RustFS 与元数据表（同桶内 (bucket, md5) 分组 >1 条）。本工具按
(bucket, md5) 分组，每组保留「对象真实存在且最早」的一条，其余删除。

删除顺序固定为「先删存储对象、再删元数据记录」：若先删记录而对象还在，
下次定时同步会把对象重新捞回，重复问题复发。

默认 dry-run 只打印将删除的清单；确认无误后加 --yes 真正执行。

用法：
    python tools/dedupe_duplicates.py                  # 预览
    python tools/dedupe_duplicates.py --bucket img     # 只预览某桶
    python tools/dedupe_duplicates.py --yes            # 执行
"""
import argparse
import asyncio
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import func, select

from app.clients import rustfs
from app.db.base import AsyncSessionLocal
from app.db.models import RustfsMetaData
from app.services import storage_config
from app.utils.log import get_logger

log = get_logger("dedupe")


def _is_missing(e: Exception) -> bool:
    """存储端对象/桶不存在（网关把上游 404 映射为 HTTPException(404)）。"""
    return isinstance(e, HTTPException) and e.status_code == 404


async def _object_state(key: str, bucket: str) -> bool | None:
    """对象状态：True=存在 / False=不存在 / None=存储异常（无法判定）。"""
    try:
        await rustfs.head_object(key, bucket=bucket)
        return True
    except HTTPException as e:
        return False if _is_missing(e) else None
    except Exception:
        return None


async def _delete_object(key: str, bucket: str) -> bool:
    """删除存储对象；已不存在视为成功。返回是否可继续删记录。"""
    try:
        await rustfs.delete_object(key, bucket=bucket)
        return True
    except HTTPException as e:
        return _is_missing(e)
    except Exception:
        return False


async def dedupe(bucket: str | None = None, execute: bool = False) -> dict:
    """按 (bucket, md5) 清理重复：保留真实存在且最早的一条，其余删除。

    返回统计 {groups, deleted_objects, deleted_records, skipped}；
    execute=False 时仅预览不删除。
    """
    # 存储协议配置存于数据库（由前端「系统设置」维护），独立运行脚本需先加载
    await storage_config.load_storage_config()
    async with AsyncSessionLocal() as session:
        stmt = select(RustfsMetaData).where(
            RustfsMetaData.status == 1,
            RustfsMetaData.md5.is_not(None),
            RustfsMetaData.md5 != "",
        )
        if bucket:
            stmt = stmt.where(RustfsMetaData.bucket == bucket)
        rows = (await session.execute(stmt)).scalars().all()
        md5_empty = (
            await session.execute(
                select(func.count()).select_from(RustfsMetaData).where(
                    RustfsMetaData.status == 1,
                    (RustfsMetaData.md5.is_(None)) | (RustfsMetaData.md5 == ""),
                )
            )
        ).scalar_one()

    groups: dict[tuple[str, str], list[RustfsMetaData]] = {}
    for r in rows:
        groups.setdefault((r.bucket, r.md5), []).append(r)

    mode = "执行" if execute else "预览（dry-run）"
    print(f"===== 重复内容清理 [{mode}] =====")
    print(f"扫描 {len(rows)} 条记录，md5 为空的记录 {md5_empty} 条（去重依赖 md5，空值由启动时回填）")

    deleted_objects = deleted_records = skipped = groups_n = 0
    for (bk, md5), recs in sorted(groups.items()):
        if len(recs) < 2:
            continue
        groups_n += 1
        # 判定各记录对象是否真实存在；存储异常按不存在处理并提示
        states: dict[int, bool | None] = {}
        for r in recs:
            states[r.id] = await _object_state(r.object_key, bk)

        live = [r for r in recs if states.get(r.id) is True]
        pool = live or recs
        keep = min(pool, key=lambda r: (r.created_at or datetime.min, r.id))
        others = [r for r in recs if r.id != keep.id]

        print(f"\n[bucket={bk}] md5={md5} 共 {len(recs)} 条"
              f"（真实对象 {len(live)} 条）保留 {keep.object_key} id={keep.id}")
        for r in others:
            state = states.get(r.id)
            note = {True: "对象存在", False: "对象缺失", None: "存储异常"}[state]
            print(f"  删除 {r.object_key} id={r.id} size={r.size} created={r.created_at} [{note}]")
            if not execute:
                continue
            # 存储异常无法判定：不删，避免误删或残留后被同步捞回
            if state is None:
                skipped += 1
                print("    ✗ 存储状态无法判定，跳过（请检查存储可用性后重跑）")
                continue
            ok = True
            if state is True:
                ok = await _delete_object(r.object_key, bk)
            if not ok:
                skipped += 1
                print("    ✗ 存储删除失败，保留记录（避免同步重建）")
                continue
            async with AsyncSessionLocal() as s:
                rec = await s.get(RustfsMetaData, r.id)
                if rec:
                    await s.delete(rec)
                    await s.commit()
            if state is True:
                deleted_objects += 1
            deleted_records += 1
            print("    ✓ 已删除对象+记录" if state is True else "    ✓ 已删除记录（对象本就缺失）")

    print(f"\n===== 汇总：分组 {groups_n}，删除对象 {deleted_objects}，删除记录 {deleted_records}，跳过 {skipped} =====")
    if not execute:
        print("（dry-run，未做任何删除；确认后加 --yes 执行）")
    elif md5_empty:
        print(f"提示：还有 {md5_empty} 条记录 md5 为空，去重查不到它们；"
              f"重启服务会触发启动时回填，或对该桶执行一次「全量同步」补算。")

    return {
        "groups": groups_n,
        "deleted_objects": deleted_objects,
        "deleted_records": deleted_records,
        "skipped": skipped,
        "md5_empty": md5_empty,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="按内容 MD5 清理历史重复文件（默认仅预览，加 --yes 执行）"
    )
    parser.add_argument("--bucket", help="只处理指定桶")
    parser.add_argument("--yes", action="store_true", help="真正执行删除")
    args = parser.parse_args()
    asyncio.run(dedupe(args.bucket, args.yes))


if __name__ == "__main__":
    main()
