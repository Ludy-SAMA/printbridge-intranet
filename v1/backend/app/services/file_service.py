"""文件管理服务 — 上传校验、存储、清理"""

import uuid
import logging
from datetime import datetime
from pathlib import Path

from fastapi import HTTPException, UploadFile

from ..config import (
    UPLOAD_DIR, PREVIEW_DIR, ALLOWED_EXTENSIONS,
    ALLOWED_MIME, MAX_FILE_SIZE_B, MAX_FILE_SIZE_MB,
)
from .. import models
from .convert_service import build_excel_print_options, convert_to_pdf, count_pdf_pages

logger = logging.getLogger("print-bridge.files")

EXCEL_EXTENSIONS = {".xlsx", ".xls"}
VALID_ORIENTATIONS = {"portrait", "landscape"}


def generate_file_id() -> str:
    date_part = datetime.now().strftime("%Y%m%d_%H%M%S")
    return f"{date_part}_{uuid.uuid4().hex[:8]}"


def normalize_orientation(orientation: str | None) -> str:
    return "landscape" if orientation == "landscape" else "portrait"


def _preview_options(
    orientation: str = "portrait",
    scale_mode: str = "fit_width",
    scale_percent: int = 100,
    margin_preset: str = "custom",
    margin_top_mm: float | None = None,
    margin_right_mm: float | None = None,
    margin_bottom_mm: float | None = None,
    margin_left_mm: float | None = None,
):
    return build_excel_print_options(
        orientation=orientation,
        scale_mode=scale_mode,
        scale_percent=scale_percent,
        margin_preset=margin_preset,
        margin_top_mm=margin_top_mm,
        margin_right_mm=margin_right_mm,
        margin_bottom_mm=margin_bottom_mm,
        margin_left_mm=margin_left_mm,
    )


def validate_file(filename: str, content_type: str | None, size: int):
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(400, f"格式不支持：{ext}。仅支持 PDF、DOCX、JPG、PNG")
    if size > MAX_FILE_SIZE_B:
        raise HTTPException(400, f"文件超过 {MAX_FILE_SIZE_MB}MB，请压缩后重新上传")
    if size == 0:
        raise HTTPException(400, "文件内容为空，请重新选择文件")
    if content_type and content_type not in ALLOWED_MIME:
        raise HTTPException(400, f"不支持的文件类型：{content_type}")


async def handle_upload(file: UploadFile, client_ip: str = "") -> dict:
    """处理上传完整流程：校验→存原始→转 PDF→写库"""
    original_name = file.filename or "unknown"
    validate_file(original_name, file.content_type, file.size or 0)

    file_id = generate_file_id()
    ext = Path(original_name).suffix.lower()

    # 保存原始
    original_path = UPLOAD_DIR / f"{file_id}{ext}"
    content = await file.read()
    with open(original_path, "wb") as f:
        f.write(content)

    # 转换
    preview_path = PREVIEW_DIR / f"{file_id}.pdf"
    try:
        convert_to_pdf(original_path, ext, preview_path)
    except HTTPException:
        if original_path.exists():
            original_path.unlink(missing_ok=True)
        raise
    except Exception as e:
        if original_path.exists():
            original_path.unlink(missing_ok=True)
        logger.error(f"转换失败: {original_name} — {e}")
        raise HTTPException(500, f"文件转换失败: {e}")

    # 页数
    page_count = count_pdf_pages(preview_path)

    # 入库
    info = models.add_file(
        file_id=file_id,
        original_name=original_name,
        original_path=str(original_path),
        preview_path=str(preview_path),
        file_ext=ext,
        file_size=len(content),
        page_count=page_count,
        upload_ip=client_ip,
    )

    logger.info(f"上传成功: {original_name} → {file_id} ({page_count}页)")

    return {
        "success": True,
        "file_id": file_id,
        "file_name": original_name,
        "file_ext": ext,
        "page_count": page_count,
        "preview_url": f"/api/files/preview/{file_id}",
        "message": "上传成功",
    }


def get_file_info(file_id: str, orientation: str = "portrait") -> dict:
    info = models.get_file(file_id)
    if not info:
        raise HTTPException(404, "文件不存在或已过期")
    orientation = normalize_orientation(orientation)
    preview_path = get_preview_path(file_id, orientation)
    return {
        "success": True,
        "file_id": info["file_id"],
        "file_name": info["original_name"],
        "file_ext": info["file_ext"],
        "file_size": info["file_size"],
        "page_count": count_pdf_pages(preview_path),
        "preview_url": f"/api/files/preview/{file_id}?orientation={orientation}",
    }


def _oriented_preview_path(file_id: str, orientation: str) -> Path:
    return PREVIEW_DIR / f"{file_id}_{orientation}.pdf"


def get_preview_path(file_id: str, orientation: str = "portrait") -> Path:
    info = models.get_file(file_id)
    if not info:
        raise HTTPException(404, "文件不存在或已过期")

    orientation = normalize_orientation(orientation)
    file_ext = (info["file_ext"] or "").lower()

    if orientation != "portrait" and file_ext in EXCEL_EXTENSIONS:
        oriented_path = _oriented_preview_path(file_id, orientation)
        if not oriented_path.exists():
            original_path = Path(info["original_path"])
            if not original_path.exists():
                raise HTTPException(404, "原始文件已被清理，无法生成横向预览")
            convert_to_pdf(original_path, file_ext, oriented_path, orientation=orientation)
            logger.info(f"生成{orientation}预览: {file_id} → {oriented_path.name}")
        return oriented_path

    p = Path(info["preview_path"])
    if not p.exists():
        raise HTTPException(404, "预览文件已被清理")
    return p


def _preview_query(options) -> str:
    from urllib.parse import urlencode

    return urlencode(options.as_kwargs())


def _oriented_preview_path(file_id: str, options) -> Path:
    return PREVIEW_DIR / f"{file_id}_{options.cache_key}.pdf"


def get_preview_path(
    file_id: str,
    orientation: str = "portrait",
    scale_mode: str = "fit_width",
    scale_percent: int = 100,
    margin_preset: str = "custom",
    margin_top_mm: float | None = None,
    margin_right_mm: float | None = None,
    margin_bottom_mm: float | None = None,
    margin_left_mm: float | None = None,
) -> Path:
    info = models.get_file(file_id)
    if not info:
        raise HTTPException(404, "文件不存在或已过期")

    options = _preview_options(
        orientation=orientation,
        scale_mode=scale_mode,
        scale_percent=scale_percent,
        margin_preset=margin_preset,
        margin_top_mm=margin_top_mm,
        margin_right_mm=margin_right_mm,
        margin_bottom_mm=margin_bottom_mm,
        margin_left_mm=margin_left_mm,
    )
    file_ext = (info["file_ext"] or "").lower()

    if file_ext in EXCEL_EXTENSIONS and not options.uses_default_preview:
        preview_path = _oriented_preview_path(file_id, options)
        if not preview_path.exists():
            original_path = Path(info["original_path"])
            if not original_path.exists():
                raise HTTPException(404, "原始文件已被清理，无法生成当前打印预览")
            convert_to_pdf(original_path, file_ext, preview_path, **options.as_kwargs())
            logger.info(f"生成预览({options.cache_key}): {file_id} -> {preview_path.name}")
        return preview_path

    preview_path = Path(info["preview_path"])
    if not preview_path.exists():
        raise HTTPException(404, "预览文件已被清理")
    return preview_path


def get_file_info(
    file_id: str,
    orientation: str = "portrait",
    scale_mode: str = "fit_width",
    scale_percent: int = 100,
    margin_preset: str = "custom",
    margin_top_mm: float | None = None,
    margin_right_mm: float | None = None,
    margin_bottom_mm: float | None = None,
    margin_left_mm: float | None = None,
) -> dict:
    info = models.get_file(file_id)
    if not info:
        raise HTTPException(404, "文件不存在或已过期")

    options = _preview_options(
        orientation=orientation,
        scale_mode=scale_mode,
        scale_percent=scale_percent,
        margin_preset=margin_preset,
        margin_top_mm=margin_top_mm,
        margin_right_mm=margin_right_mm,
        margin_bottom_mm=margin_bottom_mm,
        margin_left_mm=margin_left_mm,
    )
    preview_path = get_preview_path(file_id, **options.as_kwargs())
    return {
        "success": True,
        "file_id": info["file_id"],
        "file_name": info["original_name"],
        "file_ext": info["file_ext"],
        "file_size": info["file_size"],
        "page_count": count_pdf_pages(preview_path),
        "preview_url": f"/api/files/preview/{file_id}?{_preview_query(options)}",
    }


def cleanup_expired():
    """清理过期文件"""
    expired = models.get_expired_files()
    for item in expired:
        for path_key in ("original_path", "preview_path"):
            p = Path(item[path_key])
            if p.exists():
                p.unlink(missing_ok=True)
        for p in PREVIEW_DIR.glob(f"{item['file_id']}_*.pdf"):
            p.unlink(missing_ok=True)
        models.delete_file(item["file_id"])
    if expired:
        logger.info(f"清理了 {len(expired)} 个过期文件")
