@echo off
setlocal
set "mode=Install"
if /i "%~1"=="--remove" set "mode=Uninstall"
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0Watch-STEMDashboard.ps1" -Mode %mode%
set "result=%errorlevel%"
pause
exit /b %result%
