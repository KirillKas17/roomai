@echo off
setlocal enabledelayedexpansion

cd /d "%~dp0"

echo ========================================================
echo        RoomAI: Запуск среды разработки для Android
echo ========================================================
echo Рабочая директория: %CD%

:: 1. Поиск путей к adb.exe и emulator.exe
echo Поиск Android SDK...

set ADB=
set EMULATOR=

:: Проверяем, есть ли adb/emulator в PATH
where adb.exe >nul 2>&1
if %errorlevel% equ 0 (
    set ADB=adb.exe
)
where emulator.exe >nul 2>&1
if %errorlevel% equ 0 (
    set EMULATOR=emulator.exe
)

:: Если не найдены в PATH, ищем по стандартным путям SDK
if not defined ADB (
    if defined ANDROID_HOME (
        if exist "%ANDROID_HOME%\platform-tools\adb.exe" (
            set ADB="%ANDROID_HOME%\platform-tools\adb.exe"
        )
    ) else if defined ANDROID_SDK_ROOT (
        if exist "%ANDROID_SDK_ROOT%\platform-tools\adb.exe" (
            set ADB="%ANDROID_SDK_ROOT%\platform-tools\adb.exe"
        )
    ) else (
        if exist "%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe" (
            set ADB="%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe"
        )
    )
)

if not defined EMULATOR (
    if defined ANDROID_HOME (
        if exist "%ANDROID_HOME%\emulator\emulator.exe" (
            set EMULATOR="%ANDROID_HOME%\emulator\emulator.exe"
        )
    ) else if defined ANDROID_SDK_ROOT (
        if exist "%ANDROID_SDK_ROOT%\emulator\emulator.exe" (
            set EMULATOR="%ANDROID_SDK_ROOT%\emulator\emulator.exe"
        )
    ) else (
        if exist "%LOCALAPPDATA%\Android\Sdk\emulator\emulator.exe" (
            set EMULATOR="%LOCALAPPDATA%\Android\Sdk\emulator\emulator.exe"
        )
    )
)

:: Если пути все еще не найдены, сообщаем об ошибке
if not defined ADB (
    echo ОШИБКА: adb.exe не найден. Убедитесь, что Android SDK установлен.
    pause
    exit /b 1
)
if not defined EMULATOR (
    echo ОШИБКА: emulator.exe не найден. Убедитесь, что Android SDK установлен.
    pause
    exit /b 1
)

echo ADB найден: %ADB%
echo Emulator найден: %EMULATOR%
echo.

:: 2. Запуск или перезапуск эмулятора
echo Проверка запущенных эмуляторов...
%ADB% devices | findstr /i "emulator-" >nul
if %errorlevel% equ 0 (
    goto :emulator_running
)

echo Запущенный эмулятор не найден. Ищем доступные AVD (Virtual Devices)...
set AVD_NAME=
for /f "tokens=*" %%i in ('%EMULATOR% -list-avds 2^>nul') do (
    set AVD_NAME=%%i
    goto :found_avd
)

:found_avd
if not defined AVD_NAME (
    echo ОШИБКА: В Android Studio не создано ни одного эмулятора (AVD).
    echo Откройте Android Studio -> Tools -> Device Manager и создайте эмулятор.
    pause
    exit /b 1
)

echo Запуск эмулятора с AVD: !AVD_NAME! ...
start "Android Emulator" %EMULATOR% -avd !AVD_NAME! -netdelay none -netspeed full
goto :wait_boot

:emulator_running
echo Обнаружен запущенный эмулятор. Выполняю перезагрузку...
%ADB% reboot
echo Команда перезапуска отправлена. Ожидаем начала перезагрузки...
ping 127.0.0.1 -n 6 >nul

:wait_boot
echo Ожидание полной загрузки эмулятора (это может занять до 1-2 минут)...
set /a boot_tries=0

:wait_boot_loop
set /a boot_tries+=1
if !boot_tries! geq 90 (
    echo.
    echo ОШИБКА: Превышено время ожидания загрузки эмулятора.
    pause
    exit /b 1
)

:: Ждем 2 секунды перед следующей проверкой
ping 127.0.0.1 -n 3 >nul

set boot_completed=0
for /f "tokens=*" %%a in ('%ADB% shell getprop sys.boot_completed 2^>nul') do (
    set boot_completed=%%a
)

:: Обрезка символов возврата каретки (CRLF)
set boot_completed=%boot_completed:~0,1%

if "%boot_completed%"=="1" (
    goto :boot_finished
)

:: Дополнительно выводим прогресс
<nul set /p =.
goto :wait_boot_loop

:boot_finished
echo.
echo Эмулятор успешно загружен!
echo.

:: 4. Копирование тестовых изображений в память эмулятора
echo Ожидание монтирования внешней памяти эмулятора (10 секунд)...
ping 127.0.0.1 -n 11 >nul

echo Копирование тестовых файлов в эмулятор (/storage/emulated/0/Download/)...
set LOCAL_TEST_DIR=C:\Users\1\Desktop\roomai\foranrstud

:: Убедимся, что папка Download существует в эмуляторе
%ADB% shell mkdir -p /storage/emulated/0/Download/

if exist "%LOCAL_TEST_DIR%\input.jpg" (
    echo Копирование input.jpg...
    %ADB% push "%LOCAL_TEST_DIR%\input.jpg" /storage/emulated/0/Download/input.jpg
    %ADB% shell am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d file:///storage/emulated/0/Download/input.jpg >nul
    echo Изображение input.jpg успешно скопировано в Галерею.
) else (
    echo ПРЕДУПРЕЖДЕНИЕ: Файл "%LOCAL_TEST_DIR%\input.jpg" не найден.
)

if exist "%LOCAL_TEST_DIR%\backgroundlogin.png" (
    echo Копирование backgroundlogin.png...
    %ADB% push "%LOCAL_TEST_DIR%\backgroundlogin.png" /storage/emulated/0/Download/backgroundlogin.png >nul 2>&1
    echo Изображение backgroundlogin.png скопировано в память для фона авторизации.
) else (
    echo ПРЕДУПРЕЖДЕНИЕ: Файл "%LOCAL_TEST_DIR%\backgroundlogin.png" не найден.
)
echo.

:: 5. Освобождение порта 8000, если он занят
echo Проверка порта 8000...
for /f "tokens=5" %%a in ('netstat -aon ^| findstr ":8000" ^| findstr "LISTENING"') do (
    echo Порт 8000 занят процессом PID=%%a. Завершаем процесс...
    taskkill /f /pid %%a >nul 2>&1
)

:: 6. Запуск FastAPI бэкенда в новом окне
echo Запуск RoomAI FastAPI бэкенда...
if not exist "logs" mkdir logs
start "RoomAI Backend" cmd /k "python -m uvicorn main:app --host 0.0.0.0 --port 8000"

:: Ждем готовности бэкенда
echo Ожидание готовности бэкенда (проверка /health)...
set /a backend_tries=0

:wait_backend_loop
set /a backend_tries+=1
if !backend_tries! geq 30 (
    echo.
    echo ОШИБКА: Бэкенд не запустился вовремя. Проверьте окно "RoomAI Backend" на наличие ошибок.
    pause
    exit /b 1
)

powershell -NoProfile -Command "try { (Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:8000/api/v1/health' -TimeoutSec 2).StatusCode -eq 200 } catch { exit 1 }" >nul 2>&1
if %errorlevel% equ 0 (
    goto :backend_ready
)

ping 127.0.0.1 -n 3 >nul
goto :wait_backend_loop

:backend_ready
echo Бэкенд запущен и отвечает по адресу http://localhost:8000!
echo.

:: 8. Запуск админ-панелей в браузере
echo Запуск админ-панелей...
start http://localhost:8000/frontend/admin_stats.html
start http://localhost:8000/frontend/affiliate_admin.html

:: 7. Запуск Expo Dev Server (Metro) и сборка/развертывание на эмулятор
echo Запуск Expo Dev Server и развертывание приложения на эмулятор...
start "RoomAI Mobile (Expo)" cmd /k "cd mobile && npm run android"

echo ========================================================
echo Все сервисы запускаются!
echo --------------------------------------------------------
echo 1. Эмулятор: Перезапущен и готов к работе.
echo 2. Файлы: input.jpg и backgroundlogin.png загружены в /sdcard/Download/.
echo 3. Бэкенд: Работает в отдельном окне на порту 8000.
echo 4. Админ-панели: Открыты в браузере (Мониторинг API и Affiliate).
echo 5. Мобильное приложение: Собирается и устанавливается на эмулятор в отдельном окне.
echo ========================================================
echo.
echo Не закрывайте это окно, если хотите остановить бэкенд по завершении работы.
echo Для остановки бэкенда нажмите любую клавишу...
pause >nul

:: Завершение работы
echo Остановка бэкенда на порту 8000...
for /f "tokens=5" %%a in ('netstat -aon ^| findstr ":8000" ^| findstr "LISTENING"') do (
    taskkill /f /pid %%a >nul 2>&1
)
echo Готово. Разработка завершена!
pause
