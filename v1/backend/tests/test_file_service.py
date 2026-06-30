import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.services import file_service


class FileServiceOrientationPreviewTests(unittest.TestCase):
    def test_landscape_excel_preview_is_generated_from_original_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            original = root / "upload.xlsx"
            portrait = root / "file123.pdf"
            original.write_bytes(b"xlsx")
            portrait.write_bytes(b"portrait")

            info = {
                "file_id": "file123",
                "file_ext": ".xlsx",
                "original_path": str(original),
                "preview_path": str(portrait),
            }

            def fake_convert(input_path, ext, output_path, **kwargs):
                self.assertEqual(Path(input_path), original)
                self.assertEqual(ext, ".xlsx")
                self.assertEqual(kwargs["orientation"], "landscape")
                Path(output_path).write_bytes(b"landscape")

            with (
                patch.object(file_service.models, "get_file", return_value=info),
                patch.object(file_service, "PREVIEW_DIR", root),
                patch.object(file_service, "convert_to_pdf", side_effect=fake_convert),
            ):
                path = file_service.get_preview_path("file123", "landscape")

            self.assertIn("file123_landscape_fit_width", path.name)
            self.assertEqual(path.read_bytes(), b"landscape")

    def test_excel_preview_cache_includes_scale_and_margin_options(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            original = root / "upload.xlsx"
            portrait = root / "file123.pdf"
            original.write_bytes(b"xlsx")
            portrait.write_bytes(b"portrait")

            info = {
                "file_id": "file123",
                "file_ext": ".xlsx",
                "original_path": str(original),
                "preview_path": str(portrait),
            }

            def fake_convert(input_path, ext, output_path, **kwargs):
                self.assertEqual(Path(input_path), original)
                self.assertEqual(ext, ".xlsx")
                self.assertEqual(kwargs["orientation"], "landscape")
                self.assertEqual(kwargs["scale_mode"], "fit_page")
                self.assertEqual(kwargs["margin_preset"], "custom")
                self.assertEqual(kwargs["margin_left_mm"], 8)
                Path(output_path).write_bytes(b"custom preview")

            with (
                patch.object(file_service.models, "get_file", return_value=info),
                patch.object(file_service, "PREVIEW_DIR", root),
                patch.object(file_service, "convert_to_pdf", side_effect=fake_convert),
            ):
                path = file_service.get_preview_path(
                    "file123",
                    orientation="landscape",
                    scale_mode="fit_page",
                    margin_preset="custom",
                    margin_top_mm=5,
                    margin_right_mm=6,
                    margin_bottom_mm=7,
                    margin_left_mm=8,
                )

            self.assertNotEqual(path, portrait)
            self.assertIn("landscape_fit_page", path.name)
            self.assertEqual(path.read_bytes(), b"custom preview")

    def test_non_excel_landscape_preview_uses_existing_pdf(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            portrait = root / "file123.pdf"
            portrait.write_bytes(b"pdf")
            info = {
                "file_id": "file123",
                "file_ext": ".pdf",
                "original_path": str(portrait),
                "preview_path": str(portrait),
            }

            with (
                patch.object(file_service.models, "get_file", return_value=info),
                patch.object(file_service, "convert_to_pdf") as convert_mock,
            ):
                path = file_service.get_preview_path("file123", "landscape")

            self.assertEqual(path, portrait)
            convert_mock.assert_not_called()


if __name__ == "__main__":
    unittest.main()
