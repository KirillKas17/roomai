@echo off
setlocal enabledelayedexpansion

cd /d "%~dp0"

echo Starting RoomAI Local Runtime...
echo Working directory: %CD%

:: 1. Free port 8000 if occupied (only this port, not all Python)
echo Checking port 8000...
for /f "tokens=5" %%a in ('netstat -aon ^| findstr ":8000" ^| findstr "LISTENING"') do (
    echo Stopping process on port 8000 PID=%%a
    taskkill /f /pid %%a >nul 2>&1
)

:: 2. Check Python
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo ERROR: Python not found. Install Python 3.10+ and add to PATH.
    pause
    exit /b 1
)

:: 3. Initialize directories
echo Initializing directories...
if not exist "data" mkdir data
if not exist "logs" mkdir logs
if not exist "cache" mkdir cache
if not exist "data\assets" mkdir data\assets
if not exist "data\projects" mkdir data\projects
if not exist "data\uploads" mkdir data\uploads
if not exist "data\masks" mkdir data\masks
if not exist "models" mkdir models

:: 4. DB migration (versions table etc.)
echo Ensuring database schema...
python scripts\migrate_db.py
if %errorlevel% neq 0 (
    echo WARNING: migrate_db failed, continuing anyway...
)

:: 5. Runtime Validator (non-blocking warnings OK)
echo Running Environment Validator...
python scripts\runtime_validator.py
if %errorlevel% neq 0 (
    echo WARNING: Environment validation reported issues. Backend may still start.
)

:: 6. Start Backend (no reload — stable for bat launch)
echo Starting RoomAI Backend on http://127.0.0.1:8000 ...
start "RoomAI Backend" /b python -m uvicorn main:app --host 127.0.0.1 --port 8000 > logs\startup.log 2>&1

:: 7. Wait for /health (up to 60 sec)
echo Waiting for backend...
set /a tries=0
:wait_loop
set /a tries+=1
powershell -NoProfile -Command "try { (Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:8000/api/v1/health' -TimeoutSec 2).StatusCode -eq 200 } catch { exit 1 }" >nul 2>&1
if %errorlevel% equ 0 goto backend_ready
if !tries! geq 30 (
    echo ERROR: Backend did not start. See logs\startup.log
    type logs\startup.log
    pause
    exit /b 1
)
timeout /t 2 /nobreak >nul
goto wait_loop

:backend_ready
echo Backend is ready.

:: 8. Open test UI (served by FastAPI static mount)
echo Opening RoomAI test UI...
start "" "http://127.0.0.1:8000/frontend/index.html"

echo.
echo ========================================================
echo RoomAI is running!
echo --------------------------------------------------------
echo UI:      http://127.0.0.1:8000/frontend/index.html
echo API:     http://127.0.0.1:8000/api/v1/health
echo Logs:    http://127.0.0.1:8000/frontend/logs.html
echo Debug:   http://127.0.0.1:8000/frontend/debug.html
echo Startup: logs\startup.log
echo Engine:  logs\engine.log
echo ========================================================
echo.
echo Press any key to stop the server...
pause >nul

:: Stop only uvicorn on port 8000
for /f "tokens=5" %%a in ('netstat -aon ^| findstr ":8000" ^| findstr "LISTENING"') do (
    taskkill /f /pid %%a >nul 2>&1
)
echo Stopped.
