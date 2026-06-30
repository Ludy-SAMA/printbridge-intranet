"""打印机相关 API 路由"""

from fastapi import APIRouter

from ..services import printer_service

router = APIRouter(prefix="/api", tags=["printers"])


@router.get("/printers")
async def list_printers():
    return printer_service.get_printers()


@router.get("/status")
async def status():
    return {
        "success": True,
        "status": "online",
        "proxy_host": printer_service.PROXY_HOST_NAME,
        "message": "已连接打印代理，可提交打印",
    }
