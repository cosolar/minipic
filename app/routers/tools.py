"""图片工坊接口：压缩 / 格式转换 / 尺寸调整（无状态，不写库、不写存储）。

- GET  /api/tools/image/info     返回当前处理引擎、支持格式与各项限制
- POST /api/tools/image/process  处理单张图片，返回二进制图片，元信息放在 X-Tool-* 响应头

需要登录（后台面板内使用）；批量由前端逐张并发调用，再在浏览器端打包下载。
"""
import asyncio

from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile
from fastapi import File as UploadFileDep
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool

from app.config import settings
from app.routers.auth import get_current_user
from app.services import toolbox
from app.utils.log import get_logger

log = get_logger("tools")

router = APIRouter(prefix="/api/tools", tags=["tools"])

_CHUNK_SIZE = 1024 * 1024
# 图片处理是 CPU 密集型任务：限制同进程并发数，避免多人同时提交大图打满线程池。
# 信号量按事件循环隔离（测试可能为每个用例创建新的 loop）。
_process_semaphores: dict[int, asyncio.Semaphore] = {}


def _process_semaphore() -> asyncio.Semaphore:
    lid = id(asyncio.get_running_loop())
    sem = _process_semaphores.get(lid)
    if sem is None:
        sem = asyncio.Semaphore(max(1, int(settings.TOOL_MAX_CONCURRENCY or 1)))
        _process_semaphores[lid] = sem
    return sem


@router.get("/image/info", summary="图片工坊能力信息（处理引擎、支持格式与限制）")
async def image_tool_info(_user=Depends(get_current_user)):
    return toolbox.capabilities()


@router.post("/image/process", summary="压缩 / 转格式 / 缩放单张图片")
async def image_tool_process(
    file: UploadFile = UploadFileDep(...),
    fmt: str = Form("auto"),
    quality: int = Form(82),
    max_width: int = Form(0),
    max_height: int = Form(0),
    resize: str = Form("fit"),
    allow_upscale: bool = Form(False),
    target_kb: int = Form(0),
    gravity: str = Form("ce"),
    _user=Depends(get_current_user),
):
    max_bytes, max_mb = toolbox.max_file_bytes()
    # 分块读取并即时限流，避免超大文件完整进内存
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(_CHUNK_SIZE)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(status_code=413, detail=f"文件过大，最大支持 {max_mb}MB")
        chunks.append(chunk)
    data = b"".join(chunks)
    if not data:
        raise HTTPException(status_code=400, detail="文件为空")

    try:
        # pyvips 是 CPU 密集的同步调用，放到线程池执行，避免阻塞事件循环；
        # 超出并发上限的请求在此排队，防止同时处理多张大图耗尽 CPU/内存
        async with _process_semaphore():
            result = await run_in_threadpool(
                toolbox.process,
                data,
                fmt=fmt,
                quality=quality,
                max_width=max_width,
                max_height=max_height,
                resize=resize,
                allow_upscale=allow_upscale,
                target_kb=target_kb,
                gravity=gravity,
            )
    except toolbox.ToolError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    headers = toolbox.result_headers(result)
    headers["Cache-Control"] = "no-store"
    headers["X-Content-Type-Options"] = "nosniff"
    return Response(content=result.data, media_type=result.mime, headers=headers)
