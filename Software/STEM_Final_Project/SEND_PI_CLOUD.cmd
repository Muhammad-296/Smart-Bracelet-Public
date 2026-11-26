@echo off
setlocal
cd /d "%~dp0"
if "%~1"=="" (
    echo Usage: SEND_PI_CLOUD.cmd piuser@raspberrypi.local
    exit /b 2
)
py -3 send_pi_cloud.py --host "%~1"
set "result=%errorlevel%"
pause
exit /b %result%
