@echo off
REM Generic one-click launcher for LYWSD02MMC daily clock sync.
REM On first run, discovers the device MAC over BLE and saves it to the user
REM environment variable LYWSD02MMC_MAC (stored only on this machine).
REM Optional: set LYWSD02MMC_PYTHON to a specific python.exe if auto-detection fails.
REM Extra arguments are forwarded, e.g. run-sync.bat --verify --hold-seconds 25

setlocal
cd /d "%~dp0"

REM Resolve a Python interpreter that has bleak installed.
set "PY_CMD=%LYWSD02MMC_PYTHON%"
if not defined PY_CMD (
    for %%C in ("py -3" "python" "python3") do (
        if not defined PY_CMD (
            %%~C -c "import bleak" >nul 2>&1 && set "PY_CMD=%%~C"
        )
    )
)
if not defined PY_CMD (
    echo [LYWSD02MMC] No Python with bleak found.
    echo Install it with: python -m pip install bleak
    echo Or set LYWSD02MMC_PYTHON to the full path of your python.exe.
    echo.
    pause
    exit /b 1
)

if defined LYWSD02MMC_MAC goto :sync

echo [LYWSD02MMC] No saved MAC found; scanning for the device...
set "DISCOVER_OUT=%TEMP%\lywsd02mmc_discover.tmp"
%PY_CMD% "%~dp0lywsd02mmc_clock.py" --discover > "%DISCOVER_OUT%" 2>&1
set "RC=%ERRORLEVEL%"
set "FOUND_MAC="
if "%RC%"=="0" set /p FOUND_MAC=<"%DISCOVER_OUT%"
if defined FOUND_MAC (
    del "%DISCOVER_OUT%" >nul 2>&1
    setx LYWSD02MMC_MAC "%FOUND_MAC%" >nul
    set "LYWSD02MMC_MAC=%FOUND_MAC%"
    echo [LYWSD02MMC] Saved MAC to user environment: %FOUND_MAC%
    echo.
    goto :sync
)

echo [LYWSD02MMC] Discovery failed (exit=%RC%). Details:
type "%DISCOVER_OUT%"
del "%DISCOVER_OUT%" >nul 2>&1
echo [LYWSD02MMC] Make sure Bluetooth is on and the sensor is nearby, then try again.
echo.
pause
exit /b 1

:sync
%PY_CMD% "%~dp0lywsd02mmc_clock.py" --mac "%LYWSD02MMC_MAC%" --console %*
echo.
pause
