@echo off
setlocal enabledelayedexpansion

echo ========================================================
echo    Expo Android Production Build - Bundle Fix
echo ========================================================
set "MOBILE_DIR=%~dp0"
set "NODE=%MOBILE_DIR%node_modules\.bin\npx.cmd"
if not exist "%NODE%" (
    echo ERROR: node/npx not found. Install Node.js 18+ first.
    pause
    exit /b 1
)

echo [1/4] Cleaning old bundles...
if exist "%MOBILE_DIR%dist" rmdir /s /q "%MOBILE_DIR%dist"
if exist "%MOBILE_DIR%android\app\src\main\assets" rmdir /s /q "%MOBILE_DIR%android\app\src\main\assets"
mkdir "%MOBILE_DIR%android\app\src\main\assets" >nul 2>&1
echo done.

echo [2/4] Exporting web-compatible static bundles (Expo ^>= SDK 46)...
cd /d "%MOBILE_DIR%"
call npx expo export --platform android --output-dir dist --dump-sourcemap
if errorlevel 1 (
    echo ERROR: expo export failed.
    pause
    exit /b 1
)

echo [3/4] Checking dist output...
if not exist "%MOBILE_DIR%dist\android-index.json" (
    echo ERROR: dist/android-index.json not found. Expo export did not produce Android bundle.
    pause
    exit /b 1
)

echo [4/4] Build complete. dist/ ready.
echo.
echo Next: build APK with:
echo   cd mobile ^&^& npx expo run:android --variant release
echo Or inside Android Studio open: ^%MOBILE_DIR^%android
echo.
pause
