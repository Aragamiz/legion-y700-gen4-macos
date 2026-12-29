@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

where py >nul 2>&1
if %errorlevel%==0 (
  set "PYCMD=py -3"
) else (
  where python >nul 2>&1
  if %errorlevel%==0 (
    set "PYCMD=python"
  ) else (
    echo 未检测到 Python 3，请先从微软商店或 https://www.python.org 安装 Python 3.11+ 后重试。
    pause
    exit /b 1
  )
)

if "%~1"=="--cli" (
  shift
  %PYCMD% "%~dp0elden.py" %*
) else (
  %PYCMD% "%~dp0elden_gui.py" --app-window %*
)
set "RC=%errorlevel%"
echo.
pause
exit /b %RC%
