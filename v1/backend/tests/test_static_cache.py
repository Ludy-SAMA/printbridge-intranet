import unittest

from fastapi.responses import Response

from app import main


class StaticCacheTests(unittest.TestCase):
    def test_no_store_headers_disable_stale_frontend_assets(self):
        response = Response()

        main._add_no_store_headers(response)

        self.assertEqual(
            response.headers["Cache-Control"],
            "no-store, no-cache, must-revalidate, max-age=0",
        )
        self.assertEqual(response.headers["Pragma"], "no-cache")
        self.assertEqual(response.headers["Expires"], "0")


if __name__ == "__main__":
    unittest.main()
