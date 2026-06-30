"""打印机服务 — 枚举真实打印机（含 IP/网络段识别 + 实时状态）+ 执行打印"""

import logging
import os
import sys
import subprocess
import re

from fastapi import HTTPException

from ..config import PROXY_HOST_NAME, SUMATRA_PDF_PATH, PROJECT_DIR

logger = logging.getLogger("print-bridge.printer")

# Windows 打印机状态位掩码
PRINTER_STATUS = {
    0x00000001: "暂停",
    0x00000002: "错误",
    0x00000004: "待删除",
    0x00000008: "卡纸",
    0x00000010: "缺纸",
    0x00000020: "手动送纸",
    0x00000040: "纸张问题",
    0x00000080: "离线",
    0x00000100: "IO 活动",
    0x00000200: "忙",
    0x00000400: "正在打印",
    0x00000800: "输出纸盒已满",
    0x00001000: "不可用",
    0x00002000: "等待",
    0x00004000: "处理中",
    0x00008000: "初始化",
    0x00010000: "预热中",
    0x00020000: "墨粉不足",
    0x00040000: "无墨粉",
    0x00080000: "页面送出中",
    0x00100000: "需要用户干预",
    0x00200000: "内存不足",
    0x00400000: "门打开",
    0x00800000: "服务器未知",
    0x01000000: "节能模式",
    0x02000000: "打印机错误",
    0x04000000: "打印机正忙",
    0x08000000: "维护中",
}

# 需要警告的关键状态
WARNING_STATUS = {
    0x00000080: ("打印机离线", "error"),
    0x00000010: ("打印机缺纸", "error"),
    0x00000008: ("打印机卡纸", "error"),
    0x00020000: ("墨粉不足", "warning"),
    0x00040000: ("无墨粉", "error"),
    0x00400000: ("打印机门未关", "warning"),
    0x00100000: ("需要用户干预", "warning"),
    0x00000040: ("纸张问题", "error"),
    0x00200000: ("内存不足", "error"),
    0x00001000: ("打印机不可用", "error"),
}

# 虚拟打印机过滤关键词（名称中包含这些词的将被过滤）
VIRTUAL_KEYWORDS = [
    "xps", "pdf", "fax", "onenote", "microsoft",
    "snagit", "adobe pdf", "microsoft print to",
    "document writer", "截图", "截屏",
]


def _is_virtual_printer(name: str, port: str) -> bool:
    """判断是否为虚拟打印机"""
    lower = name.lower()
    for kw in VIRTUAL_KEYWORDS:
        if kw in lower:
            return True
    # 虚拟端口
    virtual_ports = {"por:prompt:", "shrfax:", "nul:", "file:", "lpt1:"}
    if port.lower().strip() in virtual_ports or port.lower().startswith("por"):
        return True
    return False


def _get_printer_port(printer_name: str) -> str:
    """通过 win32print 获取打印机端口名"""
    try:
        import win32print
        h = win32print.OpenPrinter(printer_name)
        info = win32print.GetPrinter(h, 2)
        win32print.ClosePrinter(h)
        return info.get("pPortName", "")
    except Exception:
        return ""


def _resolve_hostname(host: str) -> str:
    """通过 DNS/NetBIOS 解析主机名到 IP"""
    try:
        import socket
        ip = socket.gethostbyname(host)
        if ip and not ip.startswith("127."):
            return ip
    except Exception:
        pass
    return ""


def _get_port_ip(port_name: str, printer_name: str = "") -> str:
    """从 Windows 注册表读取 TCP/IP/WSD 端口对应的 IP 地址"""
    if not port_name:
        return ""

    # IP_192.168.x.x 格式（标准 TCP/IP 端口）
    m = re.match(r"IP_(\d+\.\d+\.\d+\.\d+)", port_name)
    if m:
        return m.group(1)

    # 打印机名第一段作为主机名
    if printer_name:
        candidate = printer_name.split(" ")[0].split("(")[0].strip()
        if candidate and not candidate.startswith("\\"):
            ip = _resolve_hostname(candidate)
            if ip:
                return ip

    return ""


def _classify_network(ip: str) -> str:
    """根据 IP 判断网络段"""
    if not ip:
        return "未知"
    try:
        parts = ip.split(".")
        if len(parts) != 4:
            return "未知"
        second = int(parts[1])
        third = int(parts[2])
        # 示例打印网: 192.168.2.0/24
        if second == 168 and third == 2:
            return "打印网"
        # 示例提交网: 192.168.0.0/24
        if second == 168 and third == 0:
            return "提交网"
        # 其他私有段
        if parts[0] in ("10", "172"):
            return "内网"
        if parts[0] == "192" and second == 168:
            return f"内网 (192.168.{third}.x)"
        return "外网/其他"
    except Exception:
        return "未知"


def _get_printer_status_bits(printer_name: str) -> int:
    """获取打印机实时状态位掩码（带 2 秒超时保护）"""
    import threading

    result = [0]  # 默认 0（无状态 = 正常）

    def _query():
        try:
            import win32print
            h = win32print.OpenPrinter(printer_name)
            try:
                info = win32print.GetPrinter(h, 2)
                result[0] = info.get("Status", 0)
            finally:
                win32print.ClosePrinter(h)
        except Exception:
            pass

    t = threading.Thread(target=_query, daemon=True)
    t.start()
    t.join(timeout=2)  # 最多等 2 秒

    if t.is_alive():
        logger.debug(f"打印机状态查询超时: {printer_name}")
        return 0  # 超时视为正常，不阻塞

    return result[0]


def _decode_printer_status(status_bits: int) -> dict:
    """解析打印机状态位掩码为人可读信息"""
    alerts = []
    overall = "online"

    if status_bits == 0:
        return {"status": "online", "alerts": [], "warnings": []}

    for mask, label in PRINTER_STATUS.items():
        if status_bits & mask:
            alerts.append(label)

    # 判断是否有需要警告的关键状态
    warnings = []
    offline = bool(status_bits & 0x00000080) or bool(status_bits & 0x00001000)
    if offline:
        overall = "offline"
    elif status_bits & (0x00000010 | 0x00000008 | 0x00040000):  # 缺纸/卡纸/无墨
        overall = "error"
    elif status_bits & (0x00020000 | 0x00400000 | 0x00100000):  # 墨粉低/门开/需干预
        overall = "warning"

    for mask, (msg, level) in WARNING_STATUS.items():
        if status_bits & mask:
            warnings.append({"message": msg, "level": level})

    return {"status": overall, "alerts": alerts, "warnings": warnings}


def get_printers() -> dict:
    """获取本机已安装的打印机列表，含端口 IP 和网络段标注"""
    printers = []
    try:
        import win32print

        # level 2: 包含 Status 字段，不需要逐个 OpenPrinter
        flags = win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
        all_infos = win32print.EnumPrinters(flags, None, 2)
        default_name = win32print.GetDefaultPrinter()

        for info in all_infos:
            name = info["pPrinterName"]
            port = info.get("pPortName", "")
            raw_status = info.get("Status", 0)
            ip = _get_port_ip(port, name)

            # 过滤虚拟打印机
            if _is_virtual_printer(name, port):
                logger.debug(f"过滤虚拟打印机: {name} (port={port})")
                continue

            network = _classify_network(ip)
            real_status = _decode_printer_status(raw_status)

            printers.append({
                "name": name,
                "status": real_status["status"],
                "is_default": (name == default_name),
                "duplex_supported": True,
                "paper_sizes": ["A4", "A3", "A5"],
                "color_supported": False,
                "port": port,
                "ip": ip,
                "network": network,
                "alerts": real_status["alerts"],
                "warnings": real_status["warnings"],
            })

    except ImportError:
        printers = [
            {"name": "Generic Laser Printer", "status": "online",
             "is_default": True, "duplex_supported": True,
             "paper_sizes": ["A4", "A5"], "color_supported": False,
             "network": "打印网"},
        ]
    except Exception as e:
        logger.error(f"获取打印机列表失败: {e}")
        printers = []

    return {
        "success": True,
        "proxy_host": PROXY_HOST_NAME,
        "printers": printers,
    }


def execute_print(
    pdf_path: str,
    printer_name: str,
    copies: int = 1,
    duplex: str = "simplex",
    orientation: str = "portrait",
    paper_size: str = "A4",
    page_range: str = "",
) -> str:
    """执行真实打印。优先 SumatraPDF 静默打印"""
    if not os.path.exists(pdf_path):
        raise HTTPException(400, "打印文件不存在")

    # 设置双面打印（通过 DEVMODE）
    old_duplex = _set_printer_duplex(printer_name, duplex)

    try:
        exe = _find_sumatra()
        if not exe:
            raise HTTPException(500, "未找到 SumatraPDF.exe，无法执行静默打印")

        logger.info(f"使用 SumatraPDF: {exe}")
        result = _print_via_sumatra(exe, pdf_path, printer_name, copies, page_range, orientation)
        if result == "success":
            return "success"
        raise HTTPException(500, "SumatraPDF 打印失败，请检查打印机和日志")
    finally:
        # 恢复双面设置
        if old_duplex is not None:
            _set_printer_duplex(printer_name, old_duplex)


# DMDUP 常量映射
_DMDUP_MAP = {
    "simplex": 1,             # DMDUP_SIMPLEX
    "duplex_long_edge": 2,    # DMDUP_VERTICAL (长边翻转)
    "duplex_short_edge": 3,   # DMDUP_HORIZONTAL (短边翻转)
}


def _set_printer_duplex(printer_name: str, duplex: str) -> str | None:
    """通过 DocumentProperties 合并 DEVMODE 双面设置（无需管理员权限）"""
    try:
        import win32print
        import win32con

        dm_duplex = _DMDUP_MAP.get(duplex)
        if dm_duplex is None:
            return None

        # 获取打印机默认 DEVMODE 大小
        handle = win32print.OpenPrinter(printer_name)
        try:
            # Step 1: 获取当前 DEVMODE（从 GetPrinter level 2）
            info = win32print.GetPrinter(handle, 2)
            devmode = info["pDevMode"]
            old_duplex = getattr(devmode, "Duplex", 1)

            # Step 2: 修改
            devmode.Duplex = dm_duplex
            devmode.Fields = devmode.Fields | win32con.DM_DUPLEX

            # Step 3: 通过 DocumentProperties 合并（不需要 SetPrinter 的管理员权限）
            win32print.DocumentProperties(
                0, handle, printer_name,
                devmode, devmode,
                win32con.DM_IN_BUFFER | win32con.DM_OUT_BUFFER,
            )

            logger.info(
                f"双面设置成功: {printer_name} → {duplex}"
                f" (DMDUP {old_duplex}→{dm_duplex})"
            )

            for k, v in _DMDUP_MAP.items():
                if v == old_duplex:
                    return k
            return "simplex"
        finally:
            win32print.ClosePrinter(handle)
    except Exception as e:
        logger.warning(f"双面设置失败（将继续打印但使用默认设置）: {e}")
        return None


def _is_usable_sumatra(exe_path: str) -> bool:
    """SumatraPDF 3.6+ needs libmupdf.dll next to the executable."""
    exe = os.path.abspath(exe_path)
    if not os.path.exists(exe):
        return False
    dll = os.path.join(os.path.dirname(exe), "libmupdf.dll")
    if not os.path.exists(dll):
        logger.warning(f"跳过 SumatraPDF: 缺少渲染库 libmupdf.dll ({exe})")
        return False
    return True


def _find_sumatra() -> str | None:
    """查找可用的 SumatraPDF，优先同目录完整自带版本"""
    bundled_internal = None
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        bundled_internal = os.path.join(sys._MEIPASS, "sumatra", "SumatraPDF.exe")

    candidates = [
        os.path.join(os.path.dirname(sys.executable), "SumatraPDF.exe") if getattr(sys, "frozen", False) else None,
        bundled_internal,
        os.path.join(str(PROJECT_DIR), "SumatraPDF.exe"),
        os.path.expandvars(r"%LOCALAPPDATA%\SumatraPDF\SumatraPDF.exe"),
        SUMATRA_PDF_PATH,
    ]
    for p in candidates:
        if p and _is_usable_sumatra(p):
            return p
    return None


def _print_via_sumatra(
    exe: str,
    pdf_path: str,
    printer_name: str,
    copies: int,
    page_range: str = "",
    orientation: str = "portrait",
) -> str:
    orientation = "landscape" if orientation == "landscape" else "portrait"
    settings = f"{copies}x,{orientation}"
    if page_range:
        settings += "," + page_range
    cmd = [
        exe,
        "-print-to", printer_name,
        "-print-settings", settings,
        "-silent",
        pdf_path,
    ]
    logger.info(f"SumatraPDF: {printer_name} settings='{settings}'")
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    stderr = (result.stderr or "").strip()
    stdout = (result.stdout or "").strip()
    logger.info(f"SumatraPDF exit={result.returncode}")
    if stdout:
        logger.info(f"SumatraPDF stdout: {stdout}")
    if stderr:
        logger.warning(f"SumatraPDF stderr: {stderr}")
    return "success" if result.returncode == 0 else "failed"
