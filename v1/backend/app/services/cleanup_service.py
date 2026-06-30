"""定时清理服务 — 后台线程定期删除过期文件"""

import time
import logging
import threading

from ..config import CLEANUP_ENABLED, CLEANUP_INTERVAL_MINUTES

logger = logging.getLogger("print-bridge.cleanup")

_cleanup_thread: threading.Thread | None = None


def _cleanup_loop():
    from .file_service import cleanup_expired
    while True:
        time.sleep(CLEANUP_INTERVAL_MINUTES * 60)
        try:
            cleanup_expired()
        except Exception as e:
            logger.error(f"清理任务异常: {e}")


def start_cleanup_service():
    if not CLEANUP_ENABLED:
        return
    global _cleanup_thread
    if _cleanup_thread and _cleanup_thread.is_alive():
        return
    _cleanup_thread = threading.Thread(target=_cleanup_loop, daemon=True)
    _cleanup_thread.start()
    logger.info(f"清理服务已启动（间隔 {CLEANUP_INTERVAL_MINUTES} 分钟）")
