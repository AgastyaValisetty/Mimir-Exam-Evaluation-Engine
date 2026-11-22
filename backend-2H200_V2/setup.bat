@echo off
REM ─── Server setup script (Windows) ──────────────────────────
REM Run ONCE after uploading/cloning the backend folder.
REM
REM   cd backend
REM   setup.bat
REM

echo ==^> Installing Python dependencies ...
pip install -r requirements.txt --upgrade

echo.
echo ==^> Checking cloudflared ...
where cloudflared >nul 2>&1
if %ERRORLEVEL% equ 0 (
    echo     cloudflared found
) else (
    echo     NOT FOUND. Download from:
    echo     https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe
    echo     Rename to cloudflared.exe and place in this folder.
)

echo.
echo ============================================
echo   Setup complete!
echo   To start the server:
echo     python run_backend.py
echo ============================================
pause