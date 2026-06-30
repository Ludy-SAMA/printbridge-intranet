import importlib
import sys
import tempfile
import unittest
from pathlib import Path


class ConfigLoadingTests(unittest.TestCase):
    def test_frozen_build_prefers_external_config_next_to_exe(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe_dir = Path(tmp)
            (exe_dir / "config.yaml").write_text(
                "server:\n  host: \"0.0.0.0\"\n  port: 8123\n",
                encoding="utf-8",
            )

            old_executable = sys.executable
            old_frozen = getattr(sys, "frozen", None)
            sys.executable = str(exe_dir / "PrintBridge.exe")
            sys.frozen = True
            try:
                sys.modules.pop("app.config", None)
                config = importlib.import_module("app.config")
                self.assertEqual(config.SERVER_PORT, 8123)
            finally:
                sys.executable = old_executable
                if old_frozen is None:
                    delattr(sys, "frozen")
                else:
                    sys.frozen = old_frozen
                sys.modules.pop("app.config", None)

    def test_mojibake_proxy_host_name_falls_back_to_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe_dir = Path(tmp)
            mojibake_name = "B\u7f03\u620c\u58a6\u9357\u9881\u552c\u941e-PC01"
            (exe_dir / "config.yaml").write_text(
                "printer:\n"
                f"  proxy_host_name: \"{mojibake_name}\"\n",
                encoding="utf-8",
            )

            old_executable = sys.executable
            old_frozen = getattr(sys, "frozen", None)
            sys.executable = str(exe_dir / "PrintBridge.exe")
            sys.frozen = True
            try:
                sys.modules.pop("app.config", None)
                config = importlib.import_module("app.config")
                self.assertEqual(config.PROXY_HOST_NAME, "PrintBridge-Agent")
            finally:
                sys.executable = old_executable
                if old_frozen is None:
                    delattr(sys, "frozen")
                else:
                    sys.frozen = old_frozen
                sys.modules.pop("app.config", None)


if __name__ == "__main__":
    unittest.main()
