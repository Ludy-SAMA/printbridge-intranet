"""打印任务 API 路由"""

import uuid
import logging
from datetime import datetime

from fastapi import APIRouter, HTTPException, Request

from .. import models
from ..services import printer_service, file_service

logger = logging.getLogger("print-bridge.jobs")
router = APIRouter(prefix="/api", tags=["print_jobs"])


def _parse_page_range(text: str, total_pages: int) -> list[int]:
    """解析页码范围，返回排序后的页号列表。
    支持格式：1-5,8,11-13 或 1,3,5"""
    text = text.replace(" ", "")
    if not text:
        return list(range(1, total_pages + 1))

    pages = set()
    for part in text.split(","):
        if "-" in part:
            s, e = part.split("-", 1)
            start, end = int(s), int(e)
            if start > end:
                raise HTTPException(400, f"页码范围错误: {start} > {end}")
            for p in range(start, end + 1):
                pages.add(p)
        else:
            pages.add(int(part))

    result = sorted(pages)
    if any(p < 1 or p > total_pages for p in result):
        raise HTTPException(400, f"页码超出文件范围 (1-{total_pages})")
    return result


@router.post("/print")
async def submit_print(request: Request, payload: dict):
    file_id = payload.get("file_id", "")
    printer_name = payload.get("printer_name", "")
    copies = int(payload.get("copies", 1))
    orientation = payload.get("orientation", "portrait")
    page_mode = payload.get("page_mode", "all")
    page_range = payload.get("page_range", "")
    duplex = payload.get("duplex", "simplex")
    paper_size = payload.get("paper_size", "A4")
    scale_mode = payload.get("scale_mode", "fit_width")
    scale_percent = int(payload.get("scale_percent", 100))
    margin_preset = payload.get("margin_preset", "custom")
    margin_top_mm = payload.get("margin_top_mm")
    margin_right_mm = payload.get("margin_right_mm")
    margin_bottom_mm = payload.get("margin_bottom_mm")
    margin_left_mm = payload.get("margin_left_mm")
    client_ip = request.client.host if request.client else ""

    # 校验
    info = models.get_file(file_id)
    if not info:
        raise HTTPException(404, "文件不存在或已过期")
    orientation = file_service.normalize_orientation(orientation)
    preview_path = file_service.get_preview_path(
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

    if not printer_name:
        raise HTTPException(400, "请选择打印机")

    if not 1 <= copies <= 99:
        raise HTTPException(400, "份数必须在 1-99 之间")

    if page_mode == "range" and page_range:
        total = file_service.count_pdf_pages(preview_path)
        _parse_page_range(page_range, total)

    # 生成任务 ID
    job_id = f"JOB_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:4]}"

    # 执行打印
    try:
        status = printer_service.execute_print(
            pdf_path=str(preview_path),
            printer_name=printer_name,
            copies=copies,
            duplex=duplex,
            orientation=orientation,
            paper_size=paper_size,
            page_range=page_range if page_mode == "range" else "",
        )
    except HTTPException:
        status = "failed"

    # 记录任务
    models.add_job(
        job_id=job_id, file_id=file_id, printer_name=printer_name,
        copies=copies, orientation=orientation,
        page_mode=page_mode, page_range=page_range,
        duplex=duplex, paper_size=paper_size,
        scale_mode=scale_mode, scale_percent=scale_percent,
        submit_ip=client_ip,
    )
    models.update_job_status(job_id, status)

    # 日志
    log_entry = (
        f"JOB:{job_id} | FILE:{file_id} | {info['original_name']} | "
        f"PRINTER:{printer_name} | COPIES:{copies} | "
        f"ORIENT:{orientation} | DUPLEX:{duplex} | PAPER:{paper_size} | "
        f"PAGES:{page_mode}{f'({page_range})' if page_range else ''} | "
        f"STATUS:{status}"
    )
    logger.info(log_entry)

    if status == "failed":
        raise HTTPException(500, "打印执行失败，请检查日志")

    return {
        "success": True,
        "job_id": job_id,
        "message": "打印任务已提交",
    }
