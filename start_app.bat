@echo off
chcp 65001 >nul
title ImageSearchAI Server

echo ========================================
echo   ImageSearchAI - Starting...
echo ========================================
echo.

REM Check Python
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python not found
    pause
    exit /b 1
)

echo [OK] Python found
echo.

REM Start browser after 3 seconds
start /B cmd /c "timeout /t 3 /nobreak >nul 2>&1 && start http://localhost:8502"

REM Start Streamlit
echo Starting Streamlit on port 8502...
echo Press Ctrl+C to stop
echo.
echo | python -m streamlit run src/ui/app.py --server.port 8502 --server.headless false

pause
