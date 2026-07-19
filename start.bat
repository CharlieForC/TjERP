@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"
echo ========================================
echo   TjERP
echo ========================================
echo.

REM === Auto-generate SECRET_KEY if not set ===
if "%TIANJI_SECRET_KEY%"=="" (
    echo [*] Generating random SECRET_KEY...
    for /f "delims=" %%k in ('python -c "import secrets; print(secrets.token_hex(32))"') do set "TIANJI_SECRET_KEY=%%k"
    echo [OK] Key generated.
    echo.
)

REM === Prompt for admin password if not set ===
if "%TIANJI_ADMIN_PASSWORD%"=="" (
    set /p TIANJI_ADMIN_PASSWORD="Enter admin password (min 8 chars): "
)

if "!TIANJI_ADMIN_PASSWORD!"=="" (
    echo [ERROR] Password cannot be empty.
    pause
    exit /b 1
)

echo [1/3] Installing Python dependencies...
pip install -r requirements.txt
if errorlevel 1 (
    echo [ERROR] pip install failed.
    pause
    exit /b 1
)
echo.
echo [2/3] Initializing database...
python init_db.py
if errorlevel 1 (
    echo [ERROR] Database init failed.
    pause
    exit /b 1
)
echo.
echo [3/3] Starting server...
echo   URL: http://localhost:5000
echo   Press Ctrl+C to stop
echo.
python app.py
pause