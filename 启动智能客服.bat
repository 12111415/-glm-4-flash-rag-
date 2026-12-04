@echo off
chcp 65001 >nul
title RAG 智能客服
cd /d "%~dp0"

echo ============================================
echo   RAG 智能客服  启动中...
echo ============================================
echo.

if not exist ".env" (
    echo [提示] 未找到 .env，正在从模板复制...
    copy ".env.example" ".env" >nul
    echo [注意] 请先用记事本打开 .env 填入 LLM_API_KEY 后重新运行本脚本。
    notepad ".env"
    pause
    exit /b 1
)

set "UV=uv"
where uv >nul 2>nul
if errorlevel 1 (
    if exist "%USERPROFILE%\.local\bin\uv.exe" (
        set "UV=%USERPROFILE%\.local\bin\uv.exe"
    ) else (
        echo [错误] 未找到 uv 命令。
        echo        请先安装 uv：https://docs.astral.sh/uv/
        pause
        exit /b 1
    )
)

if not exist ".venv" (
    echo [1/2] 首次运行，正在安装依赖（可能需要几分钟）...
    "%UV%" sync
    if errorlevel 1 (
        echo [错误] 依赖安装失败。
        pause
        exit /b 1
    )
)

echo [2/2] 启动服务，稍后会自动打开浏览器...
echo       关闭本窗口即可停止服务。
echo.
start "" cmd /c "timeout /t 6 >nul & start http://127.0.0.1:8000"
"%UV%" run uvicorn app.main:app --host 127.0.0.1 --port 8000

pause
