import tempfile
import unittest
import os
import sys
from pathlib import Path
from unittest.mock import patch

from app.services import printer_service


class PrinterServiceTests(unittest.TestCase):
    def test_sumatra_nonzero_exit_is_not_reported_as_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake_sumatra = Path(tmp) / "fake_sumatra.cmd"
            fake_sumatra.write_text("@echo off\nexit /b 2\n", encoding="utf-8")

            result = printer_service._print_via_sumatra(
                str(fake_sumatra),
                "missing-preview.pdf",
                "Missing Printer",
                copies=1,
            )

        self.assertEqual(result, "failed")

    def test_sumatra_print_settings_include_orientation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake_sumatra = root / "fake_sumatra.cmd"
            args_file = root / "args.txt"
            fake_sumatra.write_text(
                f"@echo off\necho %* > \"{args_file}\"\nexit /b 0\n",
                encoding="utf-8",
            )

            result = printer_service._print_via_sumatra(
                str(fake_sumatra),
                "preview.pdf",
                "Printer",
                copies=2,
                page_range="3-4",
                orientation="landscape",
            )

            self.assertEqual(result, "success")
            self.assertIn("-print-settings 2x,landscape,3-4", args_file.read_text(encoding="utf-8"))

    def test_find_sumatra_skips_bundled_exe_without_rendering_library(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle_dir = root / "bundle"
            install_dir = root / "local" / "SumatraPDF"
            bundle_dir.mkdir()
            install_dir.mkdir(parents=True)

            (bundle_dir / "SumatraPDF.exe").write_text("stub", encoding="utf-8")
            (install_dir / "SumatraPDF.exe").write_text("stub", encoding="utf-8")
            (install_dir / "libmupdf.dll").write_text("stub", encoding="utf-8")

            old_executable = sys.executable
            old_frozen = getattr(sys, "frozen", None)
            sys.executable = str(bundle_dir / "PrintBridge.exe")
            sys.frozen = True
            try:
                with (
                    patch.dict(os.environ, {"LOCALAPPDATA": str(root / "local")}),
                    patch.object(printer_service, "PROJECT_DIR", root / "project"),
                    patch.object(printer_service, "SUMATRA_PDF_PATH", str(root / "missing.exe")),
                    patch.object(printer_service.logger, "warning"),
                ):
                    self.assertEqual(
                        printer_service._find_sumatra(),
                        str(install_dir / "SumatraPDF.exe"),
                    )
            finally:
                sys.executable = old_executable
                if old_frozen is None:
                    delattr(sys, "frozen")
                else:
                    sys.frozen = old_frozen

    def test_find_sumatra_supports_pyinstaller_internal_sumatra_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle_dir = root / "bundle"
            internal_sumatra = root / "_internal" / "sumatra"
            bundle_dir.mkdir()
            internal_sumatra.mkdir(parents=True)

            (internal_sumatra / "SumatraPDF.exe").write_text("stub", encoding="utf-8")
            (internal_sumatra / "libmupdf.dll").write_text("stub", encoding="utf-8")

            old_executable = sys.executable
            old_frozen = getattr(sys, "frozen", None)
            old_meipass = getattr(sys, "_MEIPASS", None)
            sys.executable = str(bundle_dir / "PrintBridge.exe")
            sys.frozen = True
            sys._MEIPASS = str(root / "_internal")
            try:
                with (
                    patch.dict(os.environ, {"LOCALAPPDATA": str(root / "local")}),
                    patch.object(printer_service, "PROJECT_DIR", root / "project"),
                    patch.object(printer_service, "SUMATRA_PDF_PATH", str(root / "missing.exe")),
                ):
                    self.assertEqual(
                        printer_service._find_sumatra(),
                        str(internal_sumatra / "SumatraPDF.exe"),
                    )
            finally:
                sys.executable = old_executable
                if old_frozen is None:
                    delattr(sys, "frozen")
                else:
                    sys.frozen = old_frozen
                if old_meipass is None:
                    delattr(sys, "_MEIPASS")
                else:
                    sys._MEIPASS = old_meipass


if __name__ == "__main__":
    unittest.main()
