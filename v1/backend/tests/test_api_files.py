import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.api import files


class FilesApiTests(unittest.TestCase):
    def test_preview_response_disables_pdf_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            preview_pdf = Path(tmp) / "preview.pdf"
            preview_pdf.write_bytes(b"%PDF-1.4")

            with patch.object(files.file_service, "get_preview_path", return_value=preview_pdf):
                response = asyncio.run(files.preview("file123", orientation="landscape"))

            self.assertEqual(
                response.headers["Cache-Control"],
                "no-store, no-cache, must-revalidate, max-age=0",
            )
            self.assertEqual(response.headers["Pragma"], "no-cache")
            self.assertEqual(response.headers["Expires"], "0")


if __name__ == "__main__":
    unittest.main()
