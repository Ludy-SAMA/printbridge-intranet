import tempfile
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import openpyxl

from app.services import convert_service


class ConvertServiceExcelFitTests(unittest.TestCase):
    def test_excel_cleanup_errors_do_not_fail_successful_conversion(self):
        class Workbook:
            def Close(self, *_args):
                raise RuntimeError("Workbook.Close")

        class Excel:
            def Quit(self):
                raise RuntimeError("Excel.Application.Quit")

        convert_service._safe_excel_close(Workbook())
        convert_service._safe_excel_quit(Excel())

    def test_excel_to_pdf_returns_pdf_when_com_cleanup_raises_after_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "workbook.xls"
            src.write_bytes(b"fake excel")
            exported_pdf = root / "workbook.pdf"

            class PageSetup:
                pass

            class Sheet:
                Visible = -1

                def __init__(self):
                    self.PageSetup = PageSetup()

            class Workbook:
                Worksheets = [Sheet()]

                def ExportAsFixedFormat(self, _kind, output_path):
                    Path(output_path).write_bytes(b"%PDF-1.4")

                def Close(self, *_args):
                    raise RuntimeError("Workbook.Close")

            class Workbooks:
                def Open(self, **_kwargs):
                    return Workbook()

            class Excel:
                Visible = True
                DisplayAlerts = True

                def __init__(self):
                    self.Workbooks = Workbooks()

                @staticmethod
                def InchesToPoints(value):
                    return value * 72

                def Quit(self):
                    raise RuntimeError("Excel.Application.Quit")

            pythoncom = types.ModuleType("pythoncom")
            pythoncom.CoInitialize = lambda: None
            pythoncom.CoUninitialize = lambda: None
            win32com = types.ModuleType("win32com")
            win32_client = types.ModuleType("win32com.client")
            win32_client.Dispatch = lambda _name: Excel()
            win32com.client = win32_client

            with (
                patch.object(convert_service, "_office_to_pdf_via_libreoffice", return_value=None),
                patch.dict(sys.modules, {
                    "pythoncom": pythoncom,
                    "win32com": win32com,
                    "win32com.client": win32_client,
                }),
            ):
                result = convert_service.excel_to_pdf(src, root, "portrait")

            self.assertEqual(result, exported_pdf)
            self.assertEqual(exported_pdf.read_bytes(), b"%PDF-1.4")

    def test_excel_to_pdf_continues_when_excel_visibility_properties_are_locked(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "workbook.xls"
            src.write_bytes(b"fake excel")
            exported_pdf = root / "workbook.pdf"

            class PageSetup:
                pass

            class Sheet:
                Visible = -1

                def __init__(self):
                    self.PageSetup = PageSetup()

            class Workbook:
                Worksheets = [Sheet()]

                def ExportAsFixedFormat(self, _kind, output_path):
                    Path(output_path).write_bytes(b"%PDF-1.4")

                def Close(self, *_args):
                    pass

            class Workbooks:
                def Open(self, **_kwargs):
                    return Workbook()

            class Excel:
                def __init__(self):
                    self.Workbooks = Workbooks()

                def __setattr__(self, name, value):
                    if name in {"Visible", "DisplayAlerts"}:
                        raise RuntimeError(f"Excel.Application.{name} can not be set")
                    super().__setattr__(name, value)

                @staticmethod
                def InchesToPoints(value):
                    return value * 72

                def Quit(self):
                    pass

            pythoncom = types.ModuleType("pythoncom")
            pythoncom.CoInitialize = lambda: None
            pythoncom.CoUninitialize = lambda: None
            win32com = types.ModuleType("win32com")
            win32_client = types.ModuleType("win32com.client")
            win32_client.Dispatch = lambda _name: Excel()
            win32com.client = win32_client

            with (
                patch.object(convert_service, "_office_to_pdf_via_libreoffice", return_value=None),
                patch.dict(sys.modules, {
                    "pythoncom": pythoncom,
                    "win32com": win32com,
                    "win32com.client": win32_client,
                }),
            ):
                result = convert_service.excel_to_pdf(src, root, "portrait")

            self.assertEqual(result, exported_pdf)
            self.assertEqual(exported_pdf.read_bytes(), b"%PDF-1.4")

    def test_excel_to_pdf_uses_wps_when_microsoft_excel_is_unavailable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "workbook.xls"
            src.write_bytes(b"fake excel")
            exported_pdf = root / "workbook.pdf"
            dispatched = []
            opened_paths = []

            class PageSetup:
                pass

            class Sheet:
                Visible = -1

                def __init__(self):
                    self.PageSetup = PageSetup()

            class Workbook:
                Worksheets = [Sheet()]

                def ExportAsFixedFormat(self, _kind, output_path):
                    Path(output_path).write_bytes(b"%PDF-1.4")

                def Close(self, *_args):
                    pass

            class Workbooks:
                def Open(self, *args, **_kwargs):
                    opened_paths.append(args[0])
                    return Workbook()

            class WpsSpreadsheet:
                def __init__(self):
                    self.Workbooks = Workbooks()

                @staticmethod
                def InchesToPoints(value):
                    return value * 72

                def Quit(self):
                    pass

            def dispatch(prog_id):
                dispatched.append(prog_id)
                if prog_id == "KET.Application":
                    return WpsSpreadsheet()
                if prog_id == "Excel.Application":
                    raise RuntimeError("Microsoft Excel should not be required")
                raise RuntimeError(f"{prog_id} unavailable")

            pythoncom = types.ModuleType("pythoncom")
            pythoncom.CoInitialize = lambda: None
            pythoncom.CoUninitialize = lambda: None
            win32com = types.ModuleType("win32com")
            win32_client = types.ModuleType("win32com.client")
            win32_client.Dispatch = dispatch
            win32com.client = win32_client

            with (
                patch.object(convert_service, "_office_to_pdf_via_libreoffice", return_value=None),
                patch.dict(sys.modules, {
                    "pythoncom": pythoncom,
                    "win32com": win32com,
                    "win32com.client": win32_client,
                }),
            ):
                result = convert_service.excel_to_pdf(src, root, "portrait")

            self.assertEqual(result, exported_pdf)
            self.assertEqual(exported_pdf.read_bytes(), b"%PDF-1.4")
            self.assertEqual(dispatched[0], "KET.Application")
            self.assertNotIn("Excel.Application", dispatched)
            self.assertEqual(opened_paths, [str(src.resolve())])

    def test_excel_com_open_uses_absolute_path_and_safe_options(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "workbook.xlsx"
            src.write_bytes(b"fake excel")

            class Workbooks:
                def __init__(self):
                    self.kwargs = None

                def Open(self, **kwargs):
                    self.kwargs = kwargs
                    return "workbook"

            class Excel:
                def __init__(self):
                    self.Workbooks = Workbooks()
                    self.AutomationSecurity = None

            excel = Excel()
            workbook = convert_service._open_excel_workbook(excel, src)

            self.assertEqual(workbook, "workbook")
            self.assertEqual(excel.Workbooks.kwargs["Filename"], str(src.resolve()))
            self.assertTrue(excel.Workbooks.kwargs["ReadOnly"])
            self.assertEqual(excel.Workbooks.kwargs["UpdateLinks"], 0)
            self.assertTrue(excel.Workbooks.kwargs["IgnoreReadOnlyRecommended"])
            self.assertFalse(excel.Workbooks.kwargs["AddToMru"])
            self.assertEqual(excel.AutomationSecurity, 3)

    def test_excel_com_fallback_opens_prepared_xlsx_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "original.xlsx"
            prepared = root / "prepared.xlsx"
            src.write_bytes(b"original")
            prepared.write_bytes(b"prepared")
            opened_paths = []

            class PageSetup:
                pass

            class Sheet:
                Visible = -1

                def __init__(self):
                    self.PageSetup = PageSetup()

            class Workbook:
                Worksheets = [Sheet()]

                def ExportAsFixedFormat(self, _kind, output_path):
                    Path(output_path).write_bytes(b"%PDF-1.4")

                def Close(self, *_args):
                    pass

            class Workbooks:
                def Open(self, **kwargs):
                    opened_paths.append(kwargs["Filename"])
                    return Workbook()

            class Excel:
                Visible = True
                DisplayAlerts = True

                def __init__(self):
                    self.Workbooks = Workbooks()

                @staticmethod
                def InchesToPoints(value):
                    return value * 72

                def Quit(self):
                    pass

            pythoncom = types.ModuleType("pythoncom")
            pythoncom.CoInitialize = lambda: None
            pythoncom.CoUninitialize = lambda: None
            win32com = types.ModuleType("win32com")
            win32_client = types.ModuleType("win32com.client")
            win32_client.Dispatch = lambda _name: Excel()
            win32com.client = win32_client

            with (
                patch.object(convert_service, "_prepare_xlsx_for_print_options", return_value=prepared),
                patch.object(convert_service, "_office_to_pdf_via_libreoffice", return_value=None),
                patch.dict(sys.modules, {
                    "pythoncom": pythoncom,
                    "win32com": win32com,
                    "win32com.client": win32_client,
                }),
            ):
                result = convert_service.excel_to_pdf(src, root, "portrait")

            self.assertEqual(result, root / "original.pdf")
            self.assertEqual(opened_paths, [str(prepared.resolve())])
            self.assertFalse(prepared.exists())

    def test_xlsx_preprocess_sets_a4_portrait_and_fit_to_one_page_wide(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "wide.xlsx"
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "预算审批"
            ws.merge_cells("A1:E1")
            ws["A1"] = "采购预算审批"
            for index, title in enumerate(["预算用途", "产品名称", "数量", "预算金额", "备注"], start=1):
                ws.cell(row=2, column=index, value=title)
                ws.column_dimensions[openpyxl.utils.get_column_letter(index)].width = 28
            wb.save(src)

            prepared = convert_service._prepare_xlsx_for_a4_fit_to_width(src, Path(tmp))
            prepared_wb = openpyxl.load_workbook(prepared)
            prepared_ws = prepared_wb["预算审批"]

            self.assertTrue(prepared_ws.sheet_properties.pageSetUpPr.fitToPage)
            self.assertEqual(prepared_ws.page_setup.fitToWidth, 1)
            self.assertEqual(prepared_ws.page_setup.fitToHeight, 0)
            self.assertEqual(prepared_ws.page_setup.orientation, "portrait")
            self.assertEqual(prepared_ws.page_setup.paperSize, 9)
            self.assertAlmostEqual(prepared_ws.page_margins.left, 10 / 25.4, places=3)
            self.assertAlmostEqual(prepared_ws.page_margins.right, 10 / 25.4, places=3)

    def test_xlsx_preprocess_sets_a4_landscape_and_fit_to_one_page_wide(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "wide.xlsx"
            wb = openpyxl.Workbook()
            ws = wb.active
            ws["A1"] = "Project Status"
            for index in range(1, 9):
                ws.cell(row=2, column=index, value=f"Column {index}")
                ws.column_dimensions[openpyxl.utils.get_column_letter(index)].width = 24
            wb.save(src)

            prepared = convert_service._prepare_xlsx_for_a4_fit_to_width(src, Path(tmp), "landscape")
            prepared_wb = openpyxl.load_workbook(prepared)
            prepared_ws = prepared_wb.active

            self.assertTrue(prepared_ws.sheet_properties.pageSetUpPr.fitToPage)
            self.assertEqual(prepared_ws.page_setup.fitToWidth, 1)
            self.assertEqual(prepared_ws.page_setup.fitToHeight, 0)
            self.assertEqual(prepared_ws.page_setup.orientation, "landscape")
            self.assertEqual(prepared_ws.page_setup.paperSize, 9)

    def test_xlsx_preprocess_supports_fit_page_and_custom_margins(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "wide.xlsx"
            wb = openpyxl.Workbook()
            wb.active["A1"] = "Budget"
            wb.save(src)

            options = convert_service.build_excel_print_options(
                orientation="landscape",
                scale_mode="fit_page",
                margin_preset="custom",
                margin_top_mm=5,
                margin_right_mm=6,
                margin_bottom_mm=7,
                margin_left_mm=8,
            )
            prepared = convert_service._prepare_xlsx_for_print_options(src, Path(tmp), options)
            prepared_ws = openpyxl.load_workbook(prepared).active

            self.assertTrue(prepared_ws.sheet_properties.pageSetUpPr.fitToPage)
            self.assertEqual(prepared_ws.page_setup.fitToWidth, 1)
            self.assertEqual(prepared_ws.page_setup.fitToHeight, 1)
            self.assertEqual(prepared_ws.page_setup.orientation, "landscape")
            self.assertAlmostEqual(prepared_ws.page_margins.top, 5 / 25.4, places=3)
            self.assertAlmostEqual(prepared_ws.page_margins.right, 6 / 25.4, places=3)
            self.assertAlmostEqual(prepared_ws.page_margins.bottom, 7 / 25.4, places=3)
            self.assertAlmostEqual(prepared_ws.page_margins.left, 8 / 25.4, places=3)

    def test_excel_com_page_setup_supports_custom_scale_and_narrow_margins(self):
        class PageSetup:
            pass

        class Sheet:
            Visible = -1

            def __init__(self):
                self.PageSetup = PageSetup()

        class Workbook:
            def __init__(self):
                self.Worksheets = [Sheet()]

        class Excel:
            @staticmethod
            def InchesToPoints(value):
                return value * 72

        options = convert_service.build_excel_print_options(
            orientation="portrait",
            scale_mode="custom",
            scale_percent=68,
            margin_preset="narrow",
        )
        workbook = Workbook()
        convert_service._apply_excel_com_print_options(workbook, Excel(), options)
        page_setup = workbook.Worksheets[0].PageSetup

        self.assertEqual(page_setup.Zoom, 68)
        self.assertEqual(page_setup.FitToPagesWide, False)
        self.assertEqual(page_setup.FitToPagesTall, False)
        self.assertAlmostEqual(page_setup.LeftMargin, 6.4 / 25.4 * 72, places=3)
        self.assertAlmostEqual(page_setup.RightMargin, 6.4 / 25.4 * 72, places=3)

    def test_excel_com_page_setup_fits_width_without_forcing_height(self):
        class PageSetup:
            pass

        class Sheet:
            Visible = -1

            def __init__(self):
                self.PageSetup = PageSetup()

        class Workbook:
            def __init__(self):
                self.Worksheets = [Sheet()]

        class Excel:
            @staticmethod
            def InchesToPoints(value):
                return value * 72

        workbook = Workbook()
        convert_service._apply_excel_com_a4_fit_to_width(workbook, Excel(), "portrait")
        page_setup = workbook.Worksheets[0].PageSetup

        self.assertFalse(page_setup.Zoom)
        self.assertEqual(page_setup.FitToPagesWide, 1)
        self.assertEqual(page_setup.FitToPagesTall, False)
        self.assertEqual(page_setup.Orientation, 1)
        self.assertEqual(page_setup.PaperSize, 9)
        self.assertAlmostEqual(page_setup.LeftMargin, 10 / 25.4 * 72, places=3)
        self.assertAlmostEqual(page_setup.RightMargin, 10 / 25.4 * 72, places=3)
        self.assertTrue(page_setup.CenterHorizontally)

    def test_excel_com_page_setup_supports_landscape(self):
        class PageSetup:
            pass

        class Sheet:
            Visible = -1

            def __init__(self):
                self.PageSetup = PageSetup()

        class Workbook:
            def __init__(self):
                self.Worksheets = [Sheet()]

        class Excel:
            @staticmethod
            def InchesToPoints(value):
                return value * 72

        workbook = Workbook()
        convert_service._apply_excel_com_a4_fit_to_width(workbook, Excel(), "landscape")
        page_setup = workbook.Worksheets[0].PageSetup

        self.assertFalse(page_setup.Zoom)
        self.assertEqual(page_setup.FitToPagesWide, 1)
        self.assertEqual(page_setup.FitToPagesTall, False)
        self.assertEqual(page_setup.Orientation, 2)
        self.assertEqual(page_setup.PaperSize, 9)


if __name__ == "__main__":
    unittest.main()
