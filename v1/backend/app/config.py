"""Load runtime configuration from config.yaml."""

import os
from pathlib import Path

import yaml

import sys

BASE_DIR = Path(__file__).resolve().parent.parent  # backend/
DEFAULT_PROXY_HOST_NAME = "PrintBridge-Agent"
MOJIBAKE_MARKERS = (
    "\u7f03",
    "\u620c",
    "\u621e",
    "\u58a6",
    "\u9357",
    "\u9881",
    "\u552c",
    "\u941e",
    "\u93c1",
    "\u9225",
    "\u99c3",
)

# PyInstaller resolves bundled resources relative to the executable.
if getattr(sys, "frozen", False):
    PROJECT_DIR = Path(sys.executable).parent
else:
    PROJECT_DIR = BASE_DIR.parent  # v1/

_default_config = {
    "server": {"host": "0.0.0.0", "port": 8080},
    "security": {
        "allowed_subnets": [],
        "max_file_size_mb": 50,
        "file_expire_hours": 24,
    },
    "printer": {
        "default_printer": None,
        "proxy_host_name": DEFAULT_PROXY_HOST_NAME,
    },
    "tools": {
        "libreoffice_path": r"C:\Program Files\LibreOffice\program\soffice.exe",
        "sumatra_pdf_path": r"C:\Tools\SumatraPDF\SumatraPDF.exe",
    },
    "storage": {
        "upload_dir": "./storage/uploads",
        "preview_dir": "./storage/previews",
        "db_path": "./data/print_bridge.db",
    },
    "cleanup": {
        "enabled": True,
        "interval_minutes": 60,
    },
}


def _clean_config_text(value, fallback: str) -> str:
    if not isinstance(value, str) or not value.strip():
        return fallback
    if any(marker in value for marker in MOJIBAKE_MARKERS):
        return fallback
    return value


def _config_candidates() -> list[Path]:
    if getattr(sys, "frozen", False):
        return [
            Path(sys.executable).parent / "config.yaml",
            BASE_DIR / "config.yaml",
        ]
    return [BASE_DIR / "config.yaml"]


def _load() -> dict:
    cfg_path = next((path for path in _config_candidates() if path.exists()), None)
    if cfg_path is None:
        return _default_config
    with open(cfg_path, "r", encoding="utf-8") as f:
        user = yaml.safe_load(f) or {}
    # 深度合并
    merged = _default_config.copy()
    for key in merged:
        if key in user and isinstance(merged[key], dict):
            merged[key] = {**merged[key], **user.get(key, {})}
    return merged


_cfg = _load()

# 对外暴露的运行时变量
SERVER_HOST = _cfg["server"]["host"]
SERVER_PORT = _cfg["server"]["port"]

ALLOWED_SUBNETS = _cfg["security"]["allowed_subnets"]
MAX_FILE_SIZE_MB = _cfg["security"]["max_file_size_mb"]
MAX_FILE_SIZE_B = MAX_FILE_SIZE_MB * 1024 * 1024
FILE_EXPIRE_HOURS = _cfg["security"]["file_expire_hours"]

DEFAULT_PRINTER = _cfg["printer"]["default_printer"]
PROXY_HOST_NAME = _clean_config_text(_cfg["printer"]["proxy_host_name"], DEFAULT_PROXY_HOST_NAME)

LIBREOFFICE_PATH = os.environ.get("LIBREOFFICE_PATH", _cfg["tools"]["libreoffice_path"])
SUMATRA_PDF_PATH = os.environ.get("SUMATRA_PDF_PATH", _cfg["tools"]["sumatra_pdf_path"])

UPLOAD_DIR = PROJECT_DIR / _cfg["storage"]["upload_dir"] if not Path(_cfg["storage"]["upload_dir"]).is_absolute() else Path(_cfg["storage"]["upload_dir"])
PREVIEW_DIR = PROJECT_DIR / _cfg["storage"]["preview_dir"] if not Path(_cfg["storage"]["preview_dir"]).is_absolute() else Path(_cfg["storage"]["preview_dir"])
DB_PATH = PROJECT_DIR / _cfg["storage"]["db_path"] if not Path(_cfg["storage"]["db_path"]).is_absolute() else Path(_cfg["storage"]["db_path"])

LOG_DIR = PROJECT_DIR / "logs"
CLEANUP_ENABLED = _cfg["cleanup"]["enabled"]
CLEANUP_INTERVAL_MINUTES = _cfg["cleanup"]["interval_minutes"]

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".xlsx", ".xls", ".csv", ".jpg", ".jpeg", ".png"}
ALLOWED_MIME = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.ms-excel",
    "text/csv",
    "image/jpeg",
    "image/png",
    "application/octet-stream",
}
