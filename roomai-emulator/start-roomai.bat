@echo off
chcp 65001 >nul
echo ===============================================
echo    RoomAI Interactive Emulator
echo ===============================================
echo.

cd /d "%~dp0"

if not exist "package.json" (
    echo [ОШИБКА] package.json не найден!
    echo Сначала выполни команду:
    echo npx create-next-app@latest roomai-emulator --typescript --tailwind --eslint --app --yes
    pause
    exit /b
)

echo [✓] Проект успешно найден.

if not exist "node_modules" (
    echo Устанавливаем пакеты...
    call npm install
)

echo.
echo ===============================================
echo    Запускаем RoomAI...
echo    Ожидайте, сейчас откроется браузер
echo ===============================================
echo.

start http://localhost:3000
npm run dev

pause