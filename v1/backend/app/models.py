"""SQLite 数据模型 — 文件表 + 打印任务表"""

import sqlite3
import threading
from datetime import datetime, timedelta
from pathlib import Path

from .config import DB_PATH, FILE_EXPIRE_HOURS

# 线程本地连接（SQLite 单写多读）
_local = threading.local()

SCHEMA = """
CREATE TABLE IF NOT EXISTS uploaded_files (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    file_id         TEXT NOT NULL UNIQUE,
    original_name   TEXT NOT NULL,
    original_path   TEXT NOT NULL,
    preview_path    TEXT NOT NULL,
    file_ext        TEXT NOT NULL,
    file_size       INTEGER NOT NULL,
    page_count      INTEGER DEFAULT 0,
    upload_ip       TEXT,
    created_at      TEXT NOT NULL,
    expires_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS print_jobs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id          TEXT NOT NULL UNIQUE,
    file_id         TEXT NOT NULL,
    printer_name    TEXT NOT NULL,
    copies          INTEGER NOT NULL DEFAULT 1,
    orientation     TEXT NOT NULL DEFAULT 'portrait',
    page_mode       TEXT NOT NULL DEFAULT 'all',
    page_range      TEXT DEFAULT '',
    duplex          TEXT NOT NULL DEFAULT 'simplex',
    paper_size      TEXT NOT NULL DEFAULT 'A4',
    scale_mode      TEXT NOT NULL DEFAULT 'fit',
    scale_percent   INTEGER DEFAULT 100,
    status          TEXT NOT NULL DEFAULT 'pending',
    error_message   TEXT,
    submit_ip       TEXT,
    created_at      TEXT NOT NULL,
    finished_at     TEXT
);

CREATE INDEX IF NOT EXISTS idx_files_file_id ON uploaded_files(file_id);
CREATE INDEX IF NOT EXISTS idx_jobs_job_id ON print_jobs(job_id);
CREATE INDEX IF NOT EXISTS idx_jobs_file_id ON print_jobs(file_id);
CREATE INDEX IF NOT EXISTS idx_files_expires ON uploaded_files(expires_at);
"""


def get_conn() -> sqlite3.Connection:
    if not hasattr(_local, "conn") or _local.conn is None:
        Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
        _local.conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
        _local.conn.row_factory = sqlite3.Row
        _local.conn.execute("PRAGMA journal_mode=WAL")
        _local.conn.execute("PRAGMA foreign_keys=ON")
    return _local.conn


def init_db():
    conn = get_conn()
    conn.executescript(SCHEMA)
    conn.commit()


def close_db():
    if hasattr(_local, "conn") and _local.conn:
        _local.conn.close()
        _local.conn = None


# ---------------------------------------------------------------------------
# 文件操作
# ---------------------------------------------------------------------------
def add_file(file_id: str, original_name: str, original_path: str,
             preview_path: str, file_ext: str, file_size: int,
             page_count: int = 0, upload_ip: str = "") -> dict:
    now = datetime.now().isoformat()
    expires = (datetime.now() + timedelta(hours=FILE_EXPIRE_HOURS)).isoformat()
    conn = get_conn()
    conn.execute(
        """INSERT INTO uploaded_files
           (file_id, original_name, original_path, preview_path,
            file_ext, file_size, page_count, upload_ip, created_at, expires_at)
           VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (file_id, original_name, original_path, preview_path,
         file_ext, file_size, page_count, upload_ip, now, expires),
    )
    conn.commit()
    return dict(file_id=file_id, original_name=original_name,
                file_ext=file_ext, file_size=file_size, page_count=page_count)


def get_file(file_id: str) -> dict | None:
    conn = get_conn()
    row = conn.execute(
        "SELECT * FROM uploaded_files WHERE file_id = ?", (file_id,)
    ).fetchone()
    return dict(row) if row else None


def get_expired_files() -> list[dict]:
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM uploaded_files WHERE expires_at < ?",
        (datetime.now().isoformat(),),
    ).fetchall()
    return [dict(r) for r in rows]


def delete_file(file_id: str):
    conn = get_conn()
    conn.execute("DELETE FROM uploaded_files WHERE file_id = ?", (file_id,))
    conn.commit()


# ---------------------------------------------------------------------------
# 打印任务操作
# ---------------------------------------------------------------------------
def add_job(job_id: str, file_id: str, printer_name: str, copies: int,
            orientation: str, page_mode: str, page_range: str,
            duplex: str, paper_size: str, scale_mode: str,
            scale_percent: int, submit_ip: str = "") -> dict:
    now = datetime.now().isoformat()
    conn = get_conn()
    conn.execute(
        """INSERT INTO print_jobs
           (job_id, file_id, printer_name, copies, orientation,
            page_mode, page_range, duplex, paper_size, scale_mode,
            scale_percent, status, submit_ip, created_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (job_id, file_id, printer_name, copies, orientation,
         page_mode, page_range, duplex, paper_size, scale_mode,
         scale_percent, "pending", submit_ip, now),
    )
    conn.commit()
    return dict(job_id=job_id, status="pending")


def update_job_status(job_id: str, status: str, error_message: str = ""):
    conn = get_conn()
    conn.execute(
        "UPDATE print_jobs SET status=?, error_message=?, finished_at=? WHERE job_id=?",
        (status, error_message, datetime.now().isoformat(), job_id),
    )
    conn.commit()


def get_job(job_id: str) -> dict | None:
    conn = get_conn()
    row = conn.execute(
        "SELECT * FROM print_jobs WHERE job_id = ?", (job_id,)
    ).fetchone()
    return dict(row) if row else None
