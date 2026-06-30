@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ==========================================
echo   跨网打印助手 V1
echo   PrintBridge V1 Server
echo ==========================================
echo.

python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [错误] 未找到 Python 3.10+
    pause & exit /b 1
)

if not exist "venv\" (
    echo [1/3] 创建虚拟环境...
    python -m venv venv
)

echo [2/3] 安装依赖...
call venv\Scripts\activate.bat >nul 2>&1
pip install -r requirements.txt -q

echo [3/3] 启动服务...
echo.
echo   打开浏览器: http://localhost:8080/upload
echo   按 Ctrl+C 停止
echo.

python -m app.main
pause
