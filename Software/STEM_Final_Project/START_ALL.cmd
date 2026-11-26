@echo off
setlocal
cd /d "%~dp0"
set "STEM_PI_HOST=%~1"
if not defined STEM_PI_HOST (
    echo Usage: START_ALL.cmd piuser@raspberrypi.local
    exit /b 2
)
set "STEM_SETUP_NO_PAUSE=1"
echo STEP 1 OF 4: Verify or automatically train the saved public-data models.
if exist ".first_install_training_done" goto trained
call TRAIN_ONCE.cmd --force
if errorlevel 1 goto failed
echo First-install training completed>".first_install_training_done"
goto trainchecked
:trained
call TRAIN_ONCE.cmd
:trainchecked
if errorlevel 1 goto failed
echo STEP 2 OF 4: Install boot service, inference, recording and sensors.
call UPDATE_PI.cmd "%STEM_PI_HOST%"
if errorlevel 1 goto failed
echo STEP 3 OF 4: Provision cloud and approve current Wi-Fi if not already set.
py -3 send_pi_cloud.py --host "%STEM_PI_HOST%" --config "%~dp0private\firebase.pi.json"
if errorlevel 1 goto failed
ssh -T "%STEM_PI_HOST%" "python3 ~/bootstrap_wifi.py"
if errorlevel 1 goto failed
echo STEP 4 OF 4: Verify boot readiness and fresh real cloud readings.
py -3 verify_boot_setup.py --host "%STEM_PI_HOST%"
if errorlevel 1 goto failed
echo Setup passed. Next time: power the Pi, wait for boot, and open your configured dashboard.
pause
exit /b 0
:failed
echo Setup NOT complete. Read the error above; a missing sensor/upload is not success.
pause
exit /b 1
