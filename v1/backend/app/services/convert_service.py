"""文件转换服务 — DOCX/Excel/CSV/JPG/PNG → PDF"""

import csv
import io
import os
import re
import shutil
import subprocess
import logging
import uuid
from dataclasses import dataclass
from pathlib import Path

from fastapi import HTTPException

from ..config import LIBREOFFICE_PATH

logger = logging.getLogger("print-bridge.convert")

EXCEL_A4_MARGIN_MM = 10
MM_PER_INCH = 25.4
XL_PAPER_A4 = 9
XL_ORIENTATION_PORTRAIT = 1
XL_ORIENTATION_LANDSCAPE = 2
XL_SHEET_VISIBLE = -1
XL_CORRUPT_LOAD_NORMAL = 0
XL_CORRUPT_LOAD_REPAIR = 1
MSO_AUTOMATION_SECURITY_FORCE_DISABLE = 3
WPS_SPREADSHEET_PROG_IDS = ("KET.Application", "ET.Application", "ket.Application", "et.Application")
VALID_ORIENTATIONS = {"portrait", "landscape"}
VALID_SCALE_MODES = {"fit_width", "fit_page", "fit_height", "actual", "custom"}
LEGACY_SCALE_MODES = {
    "fit": "fit_width",
    "fit_sheet": "fit_page",
    "none": "actual",
}
DEFAULT_CUSTOM_MARGIN_MM = 10.0
MARGIN_PRESETS_MM = {
    "normal": {"top": 25.4, "right": 19.1, "bottom": 25.4, "left": 19.1},
    "narrow": {"top": 19.1, "right": 6.4, "bottom": 19.1, "left": 6.4},
    "wide": {"top": 25.4, "right": 25.4, "bottom": 25.4, "left": 25.4},
    "custom": {
        "top": DEFAULT_CUSTOM_MARGIN_MM,
        "right": DEFAULT_CUSTOM_MARGIN_MM,
        "bottom": DEFAULT_CUSTOM_MARGIN_MM,
        "left": DEFAULT_CUSTOM_MARGIN_MM,
    },
}


@dataclass(frozen=True)
class ExcelPrintOptions:
    orientation: str = "portrait"
    scale_mode: str = "fit_width"
    scale_percent: int = 100
    margin_preset: str = "custom"
    margin_top_mm: float = DEFAULT_CUSTOM_MARGIN_MM
    margin_right_mm: float = DEFAULT_CUSTOM_MARGIN_MM
    margin_bottom_mm: float = DEFAULT_CUSTOM_MARGIN_MM
    margin_left_mm: float = DEFAULT_CUSTOM_MARGIN_MM

    @property
    def uses_default_preview(self) -> bool:
        return (
            self.orientation == "portrait"
            and self.scale_mode == "fit_width"
            and self.scale_percent == 100
            and self.margin_preset == "custom"
            and self.margin_top_mm == DEFAULT_CUSTOM_MARGIN_MM
            and self.margin_right_mm == DEFAULT_CUSTOM_MARGIN_MM
            and self.margin_bottom_mm == DEFAULT_CUSTOM_MARGIN_MM
            and self.margin_left_mm == DEFAULT_CUSTOM_MARGIN_MM
        )

    @property
    def cache_key(self) -> str:
        margins = "_".join(
            _format_cache_number(v)
            for v in (
                self.margin_top_mm,
                self.margin_right_mm,
                self.margin_bottom_mm,
                self.margin_left_mm,
            )
        )
        return (
            f"{self.orientation}_{self.scale_mode}_{self.scale_percent}_"
            f"{self.margin_preset}_{margins}"
        )

    def as_kwargs(self) -> dict:
        return {
            "orientation": self.orientation,
            "scale_mode": self.scale_mode,
            "scale_percent": self.scale_percent,
            "margin_preset": self.margin_preset,
            "margin_top_mm": self.margin_top_mm,
            "margin_right_mm": self.margin_right_mm,
            "margin_bottom_mm": self.margin_bottom_mm,
            "margin_left_mm": self.margin_left_mm,
        }


def _normalize_orientation(orientation: str | None) -> str:
    return "landscape" if orientation == "landscape" else "portrait"


def _normalize_scale_mode(scale_mode: str | None) -> str:
    mode = str(scale_mode or "fit_width")
    mode = LEGACY_SCALE_MODES.get(mode, mode)
    return mode if mode in VALID_SCALE_MODES else "fit_width"


def _normalize_margin_preset(margin_preset: str | None) -> str:
    preset = str(margin_preset or "custom")
    return preset if preset in MARGIN_PRESETS_MM else "custom"


def _clamp_scale_percent(value: int | str | None) -> int:
    try:
        percent = int(value if value is not None else 100)
    except (TypeError, ValueError):
        percent = 100
    return max(10, min(400, percent))


def _normalize_margin_mm(value: float | str | None, default: float) -> float:
    try:
        margin = float(value if value is not None else default)
    except (TypeError, ValueError):
        margin = default
    return max(0.0, min(50.0, round(margin, 2)))


def _format_cache_number(value: float) -> str:
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return text.replace(".", "p")


def build_excel_print_options(
    orientation: str | None = "portrait",
    scale_mode: str | None = "fit_width",
    scale_percent: int | str | None = 100,
    margin_preset: str | None = "custom",
    margin_top_mm: float | str | None = None,
    margin_right_mm: float | str | None = None,
    margin_bottom_mm: float | str | None = None,
    margin_left_mm: float | str | None = None,
) -> ExcelPrintOptions:
    preset = _normalize_margin_preset(margin_preset)
    defaults = MARGIN_PRESETS_MM[preset]
    return ExcelPrintOptions(
        orientation=_normalize_orientation(orientation),
        scale_mode=_normalize_scale_mode(scale_mode),
        scale_percent=_clamp_scale_percent(scale_percent),
        margin_preset=preset,
        margin_top_mm=_normalize_margin_mm(margin_top_mm, defaults["top"]),
        margin_right_mm=_normalize_margin_mm(margin_right_mm, defaults["right"]),
        margin_bottom_mm=_normalize_margin_mm(margin_bottom_mm, defaults["bottom"]),
        margin_left_mm=_normalize_margin_mm(margin_left_mm, defaults["left"]),
    )


def count_pdf_pages(file_path: Path) -> int:
    """读取 PDF 页数"""
    try:
        raw = file_path.read_bytes()
        pages = re.findall(b'/Type\\s*/Page[^s]', raw)
        return max(len(pages), 1)
    except Exception:
        return 1


# ---------------------------------------------------------------------------
# 通用 LibreOffice 转换（DOCX / XLSX / XLS / CSV 均适用）
# ---------------------------------------------------------------------------
def _office_to_pdf_via_libreoffice(input_path: Path, output_dir: Path) -> Path | None:
    if not os.path.exists(LIBREOFFICE_PATH):
        return None
    cmd = [
        LIBREOFFICE_PATH, "--headless",
        "--convert-to", "pdf",
        "--outdir", str(output_dir),
        str(input_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if result.returncode == 0:
        pdf = output_dir / (input_path.stem + ".pdf")
        if pdf.exists():
            return pdf
    logger.warning(f"LibreOffice 转换失败: {result.stderr.strip()}")
    return None


# ---------------------------------------------------------------------------
# DOCX
# ---------------------------------------------------------------------------
def docx_to_pdf(input_path: Path, output_dir: Path) -> Path:
    """DOCX → PDF：优先 LibreOffice，后备用 Word COM"""
    result = _office_to_pdf_via_libreoffice(input_path, output_dir)
    if result:
        return result

    try:
        import pythoncom
        import win32com.client
        pythoncom.CoInitialize()
        word = None
        try:
            word = win32com.client.Dispatch("Word.Application")
            word.Visible = False
            word.DisplayAlerts = 0
            doc = word.Documents.Open(str(input_path))
            pdf = output_dir / (input_path.stem + ".pdf")
            doc.SaveAs2(str(pdf), FileFormat=17)
            doc.Close()
            return pdf
        finally:
            if word is not None:
                word.Quit()
            pythoncom.CoUninitialize()
    except ImportError:
        raise HTTPException(500, "DOCX 转换需要 LibreOffice 或 Microsoft Word")
    except Exception as e:
        raise HTTPException(500, f"DOCX 转换失败: {e}")


# ---------------------------------------------------------------------------
# Excel (XLSX / XLS)
# ---------------------------------------------------------------------------
def _prepare_xlsx_for_a4_fit_to_width(input_path: Path, output_dir: Path, orientation: str = "portrait") -> Path:
    """Copy XLSX and set print layout to A4 portrait, 10mm margins, fit width."""
    import openpyxl
    from openpyxl.worksheet.properties import PageSetupProperties

    orientation = _normalize_orientation(orientation)
    output_dir.mkdir(parents=True, exist_ok=True)
    prepared_path = output_dir / f"{input_path.stem}_a4fit_{orientation}_{uuid.uuid4().hex[:8]}{input_path.suffix}"
    wb = openpyxl.load_workbook(input_path)
    margin_inches = EXCEL_A4_MARGIN_MM / MM_PER_INCH

    for ws in wb.worksheets:
        if getattr(ws, "sheet_state", "visible") != "visible":
            continue

        if ws.sheet_properties.pageSetUpPr is None:
            ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
        else:
            ws.sheet_properties.pageSetUpPr.fitToPage = True

        ws.page_setup.paperSize = XL_PAPER_A4
        ws.page_setup.orientation = orientation
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.page_setup.scale = None
        ws.page_margins.left = margin_inches
        ws.page_margins.right = margin_inches
        ws.page_margins.top = margin_inches
        ws.page_margins.bottom = margin_inches
        ws.print_options.horizontalCentered = True

    wb.save(prepared_path)
    logger.info(f"Excel A4宽度适配({orientation}): {input_path.name} → {prepared_path.name}")
    return prepared_path


def _page_fit_values(scale_mode: str) -> tuple[bool, int, int, int | None]:
    if scale_mode == "fit_page":
        return True, 1, 1, None
    if scale_mode == "fit_height":
        return True, 0, 1, None
    if scale_mode == "fit_width":
        return True, 1, 0, None
    return False, 0, 0, 100


def _prepare_xlsx_for_print_options(input_path: Path, output_dir: Path, options: ExcelPrintOptions) -> Path:
    """Copy XLSX and apply configurable print layout before PDF conversion."""
    import openpyxl
    from openpyxl.worksheet.properties import PageSetupProperties

    output_dir.mkdir(parents=True, exist_ok=True)
    prepared_path = output_dir / f"{input_path.stem}_print_{options.cache_key}_{uuid.uuid4().hex[:8]}{input_path.suffix}"
    wb = openpyxl.load_workbook(input_path)
    fit_to_page, fit_width, fit_height, scale = _page_fit_values(options.scale_mode)

    for ws in wb.worksheets:
        if getattr(ws, "sheet_state", "visible") != "visible":
            continue

        if ws.sheet_properties.pageSetUpPr is None:
            ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=fit_to_page)
        else:
            ws.sheet_properties.pageSetUpPr.fitToPage = fit_to_page

        ws.page_setup.paperSize = XL_PAPER_A4
        ws.page_setup.orientation = options.orientation
        ws.page_setup.fitToWidth = fit_width
        ws.page_setup.fitToHeight = fit_height
        ws.page_setup.scale = options.scale_percent if options.scale_mode == "custom" else scale
        ws.page_margins.left = options.margin_left_mm / MM_PER_INCH
        ws.page_margins.right = options.margin_right_mm / MM_PER_INCH
        ws.page_margins.top = options.margin_top_mm / MM_PER_INCH
        ws.page_margins.bottom = options.margin_bottom_mm / MM_PER_INCH
        ws.print_options.horizontalCentered = True

    wb.save(prepared_path)
    logger.info(f"Excel print layout({options.cache_key}): {input_path.name} -> {prepared_path.name}")
    return prepared_path


def _iter_excel_com_sheets(workbook):
    try:
        return list(workbook.Worksheets)
    except TypeError:
        return [workbook.Worksheets(i) for i in range(1, workbook.Worksheets.Count + 1)]


def _safe_excel_close(workbook):
    if workbook is None:
        return
    try:
        workbook.Close(False)
    except Exception as e:
        logger.warning(f"Excel workbook close failed after export: {e}")


def _safe_excel_quit(excel_app):
    if excel_app is None:
        return
    try:
        excel_app.Quit()
    except Exception as e:
        logger.warning(f"Excel application quit failed after export: {e}")


def _safe_set_excel_property(excel_app, name: str, value):
    try:
        setattr(excel_app, name, value)
    except Exception as e:
        logger.warning(f"Excel application property setup skipped: {name}={value!r}; {e}")


def _dispatch_first_available_com_app(win32_client, prog_ids: tuple[str, ...], app_label: str):
    errors = []
    for prog_id in prog_ids:
        try:
            return win32_client.Dispatch(prog_id)
        except Exception as e:
            errors.append(f"{prog_id}: {e}")
    raise RuntimeError(f"{app_label} COM 不可用: {'; '.join(errors)}")


def _office_inches_to_points(office_app, inches: float) -> float:
    try:
        return office_app.InchesToPoints(inches)
    except Exception:
        return inches * 72


def _open_wps_workbook(wps_app, input_path: Path):
    """Open a workbook through WPS Spreadsheets COM."""
    path = Path(input_path).resolve()
    if not path.exists():
        raise FileNotFoundError(f"WPS source file not found: {path}")

    try:
        return wps_app.Workbooks.Open(str(path))
    except Exception as first_error:
        try:
            return wps_app.Workbooks.Open(Filename=str(path))
        except Exception as second_error:
            raise RuntimeError(
                f"WPS 打开文件失败: {path} (size={path.stat().st_size}, cwd={Path.cwd()}); "
                f"positional={first_error}; keyword={second_error}"
            ) from second_error


def _open_excel_workbook(excel_app, input_path: Path):
    """Open a workbook through Excel COM with options suitable for a service process."""
    path = Path(input_path).resolve()
    if not path.exists():
        raise FileNotFoundError(f"Excel source file not found: {path}")

    try:
        excel_app.AutomationSecurity = MSO_AUTOMATION_SECURITY_FORCE_DISABLE
    except Exception as e:
        logger.warning(f"Excel automation security setup failed: {e}")

    open_kwargs = {
        "Filename": str(path),
        "UpdateLinks": 0,
        "ReadOnly": True,
        "IgnoreReadOnlyRecommended": True,
        "AddToMru": False,
        "Local": True,
        "CorruptLoad": XL_CORRUPT_LOAD_NORMAL,
    }
    try:
        return excel_app.Workbooks.Open(**open_kwargs)
    except Exception as first_error:
        size = path.stat().st_size if path.exists() else 0
        logger.warning(
            "Excel Workbooks.Open failed: path=%s size=%s cwd=%s error=%s; retrying repair mode",
            path,
            size,
            Path.cwd(),
            first_error,
        )
        repair_kwargs = {**open_kwargs, "CorruptLoad": XL_CORRUPT_LOAD_REPAIR}
        try:
            return excel_app.Workbooks.Open(**repair_kwargs)
        except Exception as second_error:
            raise RuntimeError(
                f"Excel 打开文件失败: {path} (size={size}, cwd={Path.cwd()}); "
                f"normal={first_error}; repair={second_error}"
            ) from second_error


def _apply_excel_com_a4_fit_to_width(workbook, excel_app, orientation: str = "portrait"):
    """Apply the same A4 fit-width page setup through Excel COM."""
    orientation = _normalize_orientation(orientation)
    margin_points = _office_inches_to_points(excel_app, EXCEL_A4_MARGIN_MM / MM_PER_INCH)
    excel_orientation = (
        XL_ORIENTATION_LANDSCAPE
        if orientation == "landscape"
        else XL_ORIENTATION_PORTRAIT
    )

    for sheet in _iter_excel_com_sheets(workbook):
        if getattr(sheet, "Visible", XL_SHEET_VISIBLE) != XL_SHEET_VISIBLE:
            continue

        setup = sheet.PageSetup
        setup.Zoom = False
        setup.FitToPagesWide = 1
        setup.FitToPagesTall = False
        setup.Orientation = excel_orientation
        setup.PaperSize = XL_PAPER_A4
        setup.LeftMargin = margin_points
        setup.RightMargin = margin_points
        setup.TopMargin = margin_points
        setup.BottomMargin = margin_points
        setup.CenterHorizontally = True


def _apply_excel_com_print_options(workbook, excel_app, options: ExcelPrintOptions):
    """Apply configurable Excel print options through COM before PDF export."""
    excel_orientation = (
        XL_ORIENTATION_LANDSCAPE
        if options.orientation == "landscape"
        else XL_ORIENTATION_PORTRAIT
    )
    fit_to_page, fit_width, fit_height, scale = _page_fit_values(options.scale_mode)
    margins = {
        "left": _office_inches_to_points(excel_app, options.margin_left_mm / MM_PER_INCH),
        "right": _office_inches_to_points(excel_app, options.margin_right_mm / MM_PER_INCH),
        "top": _office_inches_to_points(excel_app, options.margin_top_mm / MM_PER_INCH),
        "bottom": _office_inches_to_points(excel_app, options.margin_bottom_mm / MM_PER_INCH),
    }

    for sheet in _iter_excel_com_sheets(workbook):
        if getattr(sheet, "Visible", XL_SHEET_VISIBLE) != XL_SHEET_VISIBLE:
            continue

        setup = sheet.PageSetup
        if fit_to_page:
            setup.Zoom = False
            setup.FitToPagesWide = fit_width if fit_width else False
            setup.FitToPagesTall = fit_height if fit_height else False
        else:
            setup.Zoom = options.scale_percent if options.scale_mode == "custom" else scale
            setup.FitToPagesWide = False
            setup.FitToPagesTall = False

        setup.Orientation = excel_orientation
        setup.PaperSize = XL_PAPER_A4
        setup.LeftMargin = margins["left"]
        setup.RightMargin = margins["right"]
        setup.TopMargin = margins["top"]
        setup.BottomMargin = margins["bottom"]
        setup.CenterHorizontally = True


def _excel_to_pdf_via_wps_com(
    input_path: Path,
    output_dir: Path,
    output_stem: str,
    options: ExcelPrintOptions,
) -> Path | None:
    """Convert Excel to PDF through WPS Spreadsheets COM if WPS is installed."""
    try:
        import pythoncom
        import win32com.client
    except ImportError:
        return None

    pythoncom.CoInitialize()
    wps = None
    wb = None
    try:
        wps = _dispatch_first_available_com_app(
            win32com.client,
            WPS_SPREADSHEET_PROG_IDS,
            "WPS 表格",
        )
        _safe_set_excel_property(wps, "Visible", False)
        _safe_set_excel_property(wps, "DisplayAlerts", False)
        wb = _open_wps_workbook(wps, input_path)
        pdf = output_dir / f"{output_stem}.pdf"
        _apply_excel_com_print_options(wb, wps, options)
        wb.ExportAsFixedFormat(0, str(pdf))
        _safe_excel_close(wb)
        wb = None
        logger.info(f"WPS Excel→PDF: {input_path.name} -> {pdf.name}")
        return pdf
    except Exception as e:
        logger.warning(f"WPS Excel 转换失败，继续尝试其它转换方式: {e}")
        return None
    finally:
        _safe_excel_close(wb)
        if wps is not None:
            _safe_excel_quit(wps)
        pythoncom.CoUninitialize()


def excel_to_pdf(
    input_path: Path,
    output_dir: Path,
    orientation: str = "portrait",
    scale_mode: str = "fit_width",
    scale_percent: int = 100,
    margin_preset: str = "custom",
    margin_top_mm: float | None = None,
    margin_right_mm: float | None = None,
    margin_bottom_mm: float | None = None,
    margin_left_mm: float | None = None,
) -> Path:
    """Excel → PDF：优先 LibreOffice，后备用 Excel COM"""
    orientation = _normalize_orientation(orientation)
    options = build_excel_print_options(
        orientation=orientation,
        scale_mode=scale_mode,
        scale_percent=scale_percent,
        margin_preset=margin_preset,
        margin_top_mm=margin_top_mm,
        margin_right_mm=margin_right_mm,
        margin_bottom_mm=margin_bottom_mm,
        margin_left_mm=margin_left_mm,
    )
    prepared_path: Path | None = None
    libreoffice_input = input_path

    if input_path.suffix.lower() == ".xlsx":
        try:
            prepared_path = _prepare_xlsx_for_print_options(input_path, output_dir, options)
            libreoffice_input = prepared_path
        except ImportError:
            logger.warning("XLSX A4宽度适配需要 openpyxl，已回退为原文件转换")
        except Exception as e:
            logger.warning(f"XLSX A4宽度适配失败，已回退为原文件转换: {e}")

    wps_result = _excel_to_pdf_via_wps_com(libreoffice_input, output_dir, input_path.stem, options)
    if wps_result:
        if prepared_path and prepared_path.exists():
            prepared_path.unlink(missing_ok=True)
        return wps_result

    result = _office_to_pdf_via_libreoffice(libreoffice_input, output_dir)
    if result:
        if prepared_path and prepared_path.exists():
            prepared_path.unlink(missing_ok=True)
        return result

    try:
        import pythoncom
        import win32com.client
        pythoncom.CoInitialize()
        excel = None
        wb = None
        try:
            excel = win32com.client.Dispatch("Excel.Application")
            _safe_set_excel_property(excel, "Visible", False)
            _safe_set_excel_property(excel, "DisplayAlerts", False)
            com_input = prepared_path if prepared_path and prepared_path.exists() else input_path
            wb = _open_excel_workbook(excel, com_input)
            pdf = output_dir / (input_path.stem + ".pdf")
            _apply_excel_com_print_options(wb, excel, options)
            wb.ExportAsFixedFormat(0, str(pdf))  # 0 = xlTypePDF
            _safe_excel_close(wb)
            wb = None
            return pdf
        finally:
            _safe_excel_close(wb)
            if excel is not None:
                _safe_excel_quit(excel)
            if prepared_path and prepared_path.exists():
                prepared_path.unlink(missing_ok=True)
            pythoncom.CoUninitialize()
    except ImportError:
        raise HTTPException(500, "Excel 转换需要 WPS Office、LibreOffice 或 Microsoft Excel")
    except Exception as e:
        raise HTTPException(500, f"Excel 转换失败: {e}")


# ---------------------------------------------------------------------------
# CSV → PDF（纯 Python，不依赖 Office）
# ---------------------------------------------------------------------------
def csv_to_pdf(input_path: Path, output_path: Path):
    """CSV → 表格 PDF，使用内置 csv + 纯文本排版"""
    try:
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib import colors
        from reportlab.lib.units import mm
    except ImportError:
        # 无 reportlab 时回退：尝试 LibreOffice
        result = _office_to_pdf_via_libreoffice(input_path, output_path.parent)
        if result:
            shutil.move(str(result), str(output_path))
            return
        raise HTTPException(500, "CSV 转换需要安装 reportlab: pip install reportlab")

    # 读取 CSV
    rows = []
    with open(input_path, "r", encoding="utf-8-sig", errors="replace") as f:
        reader = csv.reader(f)
        for row in reader:
            rows.append(row)

    if not rows:
        raise HTTPException(400, "CSV 文件为空")

    # 检测是否宽表（列多 → 横向 A4）
    max_cols = max(len(r) for r in rows)
    page_size = landscape(A4) if max_cols > 6 else A4

    doc = SimpleDocTemplate(
        str(output_path), pagesize=page_size,
        leftMargin=10*mm, rightMargin=10*mm,
        topMargin=10*mm, bottomMargin=10*mm,
    )

    # 构建表格
    styles = getSampleStyleSheet()
    data = []
    for r in rows:
        data.append([Paragraph(cell or "", styles["Normal"]) for cell in r])

    t = Table(data, repeatRows=1)
    t.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8e8e8")),
        ("FONTSIZE", (0, 0), (-1, -1), 7),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))

    doc.build([t])
    logger.info(f"CSV→PDF: {input_path.name} ({len(rows)}行 × {max_cols}列)")


# ---------------------------------------------------------------------------
# 图片
# ---------------------------------------------------------------------------
def image_to_pdf(input_path: Path, output_path: Path):
    """JPG/PNG → 单页 PDF"""
    from PIL import Image

    image = Image.open(input_path)
    if image.mode in ("RGBA", "P"):
        image = image.convert("RGB")

    w, h = image.size
    max_dim = 3508
    if w > max_dim or h > max_dim:
        ratio = max_dim / max(w, h)
        image = image.resize((int(w * ratio), int(h * ratio)), Image.LANCZOS)

    image.save(str(output_path), "PDF", resolution=100.0)
    logger.info(f"图片→PDF: {input_path.name} ({w}x{h})")


# ---------------------------------------------------------------------------
# 统一入口
# ---------------------------------------------------------------------------
def convert_to_pdf(
    input_path: Path,
    ext: str,
    output_path: Path,
    orientation: str = "portrait",
    scale_mode: str = "fit_width",
    scale_percent: int = 100,
    margin_preset: str = "custom",
    margin_top_mm: float | None = None,
    margin_right_mm: float | None = None,
    margin_bottom_mm: float | None = None,
    margin_left_mm: float | None = None,
):
    """根据扩展名调度转换"""
    if ext == ".pdf":
        shutil.copy2(input_path, output_path)
    elif ext == ".docx":
        converted = docx_to_pdf(input_path, output_path.parent)
        if converted != output_path:
            shutil.move(str(converted), str(output_path))
    elif ext in (".xlsx", ".xls"):
        converted = excel_to_pdf(
            input_path,
            output_path.parent,
            orientation=orientation,
            scale_mode=scale_mode,
            scale_percent=scale_percent,
            margin_preset=margin_preset,
            margin_top_mm=margin_top_mm,
            margin_right_mm=margin_right_mm,
            margin_bottom_mm=margin_bottom_mm,
            margin_left_mm=margin_left_mm,
        )
        if converted != output_path:
            shutil.move(str(converted), str(output_path))
    elif ext == ".csv":
        csv_to_pdf(input_path, output_path)
    elif ext in (".jpg", ".jpeg", ".png"):
        image_to_pdf(input_path, output_path)
