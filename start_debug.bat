@echo off
setlocal enabledelayedexpansion

echo ========================================================
echo      ROOMAI - SIMPLE GENERATION DEBUG MODE
echo ========================================================
echo.

:: 1. Kill existing processes to free port
echo [*] Cleaning up existing Python processes...
taskkill /f /im python.exe >nul 2>&1

:: 2. Set environment variable for debug mode
echo [*] Setting MINIMAL_PIPELINE_DEBUG=true
set MINIMAL_PIPELINE_DEBUG=true

:: 3. Start the server
echo [*] Starting FastAPI server...
echo.
echo ========================================================
echo  Access the Debug UI here:
echo  http://127.0.0.1:8000/frontend/debug_inpaint.html
echo.
echo  Check logs/debug_generation.log for detailed tracebacks.
echo ========================================================
echo.

:: Run the server directly so output is visible in this console
python main.py

echo.
echo Server stopped.
pause
