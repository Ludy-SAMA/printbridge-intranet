"""安全中间件 — IP 白名单检查"""

import ipaddress
import logging

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from ..config import ALLOWED_SUBNETS

logger = logging.getLogger("print-bridge.security")


class IPWhitelistMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        # 本地请求放行
        client_ip = request.client.host if request.client else "unknown"
        if client_ip in ("127.0.0.1", "::1", "localhost"):
            return await call_next(request)

        # 未配置白名单则放行
        if not ALLOWED_SUBNETS:
            return await call_next(request)

        # 检查是否在白名单内
        try:
            addr = ipaddress.ip_address(client_ip)
            for subnet_str in ALLOWED_SUBNETS:
                if addr in ipaddress.ip_network(subnet_str, strict=False):
                    return await call_next(request)
        except ValueError:
            pass

        logger.warning(f"拒绝访问: {client_ip} 不在白名单 {ALLOWED_SUBNETS}")
        return JSONResponse(
            {"success": False, "message": "访问被拒绝：IP 不在允许范围内"},
            status_code=403,
        )
