@echo off
setlocal
cd /d "%~dp0"
set "PYTHONDONTWRITEBYTECODE=1"
set "PATH=%PATH%;C:\Program Files\Microsoft Visual Studio\18\Community\MSBuild\Microsoft\VisualStudio\NodeJs"
py -3 tests\test_fast_optical.py
if errorlevel 1 goto failed
py -3 tests\test_website_monitor.py
if errorlevel 1 goto failed
py -3 tests\test_pi_integration.py
if errorlevel 1 goto failed
node tests\test_public_website.cjs
if errorlevel 1 goto failed
py -3 tests\test_autonomous_setup.py
if errorlevel 1 goto failed
node tests\test_wifi_fallback.cjs
if errorlevel 1 goto failed
py -3 tests\test_web_elements.py
if errorlevel 1 goto failed
py -3 tests\test_training_gui_boundary.py
if errorlevel 1 goto failed
node tests\test_training_gui_boundary.cjs
if errorlevel 1 goto failed
py -3 tests\test_campus_gps.py
if errorlevel 1 goto failed
node tests\test_campus_gps.cjs
if errorlevel 1 goto failed
node tests\test_pulse_hold.cjs
if errorlevel 1 goto failed
node tests\test_pi_connection.cjs
if errorlevel 1 goto failed
echo Project tests passed. Live sensors are not exercised by these tests.
pause
exit /b 0
:failed
echo Tests incomplete. Python 3 and Node.js are required. Read the error above.
pause
exit /b 1
