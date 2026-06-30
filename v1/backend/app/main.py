"""
PrintBridge — FastAPI 主入口
=================================
组装路由、中间件、启动清理服务
支持 PyInstaller 打包和源码运行两种模式
"""

import logging
import os
import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

# 确保 app 包可导入
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import SERVER_HOST, SERVER_PORT, UPLOAD_DIR, PREVIEW_DIR, LOG_DIR
from app.models import init_db
from app.services.cleanup_service import start_cleanup_service
from app.middleware.security import IPWhitelistMiddleware
from app.api import files, printers, print_jobs

# PyInstaller 打包后路径
_FROZEN = getattr(sys, "frozen", False)
if _FROZEN:
    _BASE = Path(sys._MEIPASS)
else:
    _BASE = Path(__file__).resolve().parent.parent.parent  # v1/

# ---------------------------------------------------------------------------
# 初始化
# ---------------------------------------------------------------------------
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
LOG_DIR.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.FileHandler(LOG_DIR / "app.log", encoding="utf-8"),
        logging.StreamHandler(),
    ],
)

init_db()
start_cleanup_service()

# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------
app = FastAPI(title="PrintBridge", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(IPWhitelistMiddleware)

app.include_router(files.router)
app.include_router(printers.router)
app.include_router(print_jobs.router)

# ---------------------------------------------------------------------------
# 前端静态页面
# ---------------------------------------------------------------------------
FRONTEND_DIR = _BASE / "frontend" / "dist"


def _add_no_store_headers(response):
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response


def _frontend_file_response(path: Path):
    return _add_no_store_headers(FileResponse(path))


class NoCacheStaticFiles(StaticFiles):
    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        return _add_no_store_headers(response)

# 静态资源 (/assets/*)
assets_dir = FRONTEND_DIR / "assets"
if assets_dir.is_dir():
    app.mount("/assets", NoCacheStaticFiles(directory=str(assets_dir)), name="assets")


@app.get("/upload")
@app.get("/")
async def serve_spa():
    index = FRONTEND_DIR / "index.html"
    if index.exists():
        return _frontend_file_response(index)
    return JSONResponse({"message": "前端尚未构建"}, status_code=503)


@app.get("/print/{file_id}")
async def serve_print_spa(file_id: str):
    index = FRONTEND_DIR / "index.html"
    if index.exists():
        return _frontend_file_response(index)
    return JSONResponse({"message": "前端尚未构建"}, status_code=503)


# ---------------------------------------------------------------------------
# 健康检查
# ---------------------------------------------------------------------------
@app.get("/health")
async def health():
    return {"status": "healthy", "version": "1.0.0"}


# ---------------------------------------------------------------------------
# 启动
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=0, help="HTTP 端口（0=使用 config.yaml 配置）")
    args = parser.parse_args()
    port = args.port if args.port else SERVER_PORT
    import uvicorn
    uvicorn.run(app, host=SERVER_HOST, port=port)
