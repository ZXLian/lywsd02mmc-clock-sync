@echo off
REM Generic one-click launcher for LYWSD02MMC daily clock sync.
REM No MAC address is stored in this file: set LYWSD02MMC_MAC on your machine.
REM Example (run once, then reopen the terminal / Explorer):
REM   setx LYWSD02MMC_MAC "AA:BB:CC:DD:EE:FF"
REM Extra arguments are forwarded, e.g. run-sync.bat --verify --hold-seconds 25

setlocal
cd /d "%~dp0"

if "%LYWSD02MMC_MAC%"=="" (
    echo [LYWSD02MMC] Environment variable LYWSD02MMC_MAC is not set.
    echo Run this once in a terminal, then reopen this window:
    echo   setx LYWSD02MMC_MAC "AA:BB:CC:DD:EE:FF"
    echo.
    pause
    exit /b 1
)

python "%~dp0lywsd02mmc_clock.py" --mac "%LYWSD02MMC_MAC%" --console %*
echo.
pause
