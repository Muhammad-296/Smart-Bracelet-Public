@echo off
setlocal
cd /d "%~dp0firebase"
if "%~1"=="" (
    echo Usage: DEPLOY_WEBSITE.cmd your-firebase-project-id
    exit /b 2
)
if not exist "web\config.json" (
    echo Configure web\config.json using web\config.example.json before deploying.
    exit /b 2
)
where firebase >nul 2>&1
if errorlevel 1 (
    echo Install the Firebase CLI and sign in with firebase login.
    exit /b 1
)
call firebase deploy --only hosting --project "%~1"
exit /b %errorlevel%
