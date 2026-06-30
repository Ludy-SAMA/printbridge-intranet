"""文件相关 API 路由"""

import logging
import time
from pathlib import Path

from fastapi import APIRouter, UploadFile, File, Request
from fastapi.responses import FileResponse

from ..services import file_service

logger = logging.getLogger("print-bridge.api")
router = APIRouter(prefix="/api/files", tags=["files"])


@router.post("/upload")
async def upload(request: Request, file: UploadFile = File(...)):
    t0 = time.time()
    client_ip = request.client.host if request.client else ""
    result = await file_service.handle_upload(file, client_ip)
    elapsed = time.time() - t0
    logger.info(f"上传耗时: {file.filename} — {elapsed:.1f}s")
    return result


@router.get("/info/{file_id}")
async def info(
    file_id: str,
    orientation: str = "portrait",
    scale_mode: str = "fit_width",
    scale_percent: int = 100,
    margin_preset: str = "custom",
    margin_top_mm: float | None = None,
    margin_right_mm: float | None = None,
    margin_bottom_mm: float | None = None,
    margin_left_mm: float | None = None,
):
    return file_service.get_file_info(
        file_id,
        orientation=orientation,
        scale_mode=scale_mode,
        scale_percent=scale_percent,
        margin_preset=margin_preset,
        margin_top_mm=margin_top_mm,
        margin_right_mm=margin_right_mm,
        margin_bottom_mm=margin_bottom_mm,
        margin_left_mm=margin_left_mm,
    )


@router.get("/preview/{file_id}")
async def preview(
    file_id: str,
    orientation: str = "portrait",
    scale_mode: str = "fit_width",
    scale_percent: int = 100,
    margin_preset: str = "custom",
    margin_top_mm: float | None = None,
    margin_right_mm: float | None = None,
    margin_bottom_mm: float | None = None,
    margin_left_mm: float | None = None,
):
    path = file_service.get_preview_path(
        file_id,
        orientation=orientation,
        scale_mode=scale_mode,
        scale_percent=scale_percent,
        margin_preset=margin_preset,
        margin_top_mm=margin_top_mm,
        margin_right_mm=margin_right_mm,
        margin_bottom_mm=margin_bottom_mm,
        margin_left_mm=margin_left_mm,
    )
    orientation = file_service.normalize_orientation(orientation)
    return FileResponse(
        path,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"inline; filename={file_id}_{orientation}.pdf",
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )
