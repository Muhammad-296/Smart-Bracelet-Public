@echo off
setlocal
cd /d "%~dp0"
echo Copying the sensor reader to your Raspberry Pi...
set "STEM_PI_HOST=%~1"
if not defined STEM_PI_HOST (
    echo Usage: UPDATE_PI.cmd piuser@raspberrypi.local
    exit /b 2
)
scp "sensor_stream.py" "staff_alerts.py" "bracelet_service.py" "wifi_presence.py" "pi_diagnostics.py" "sensor_ai.py" "pi_wifi_setup.py" "cloud_client.py" "cloud_publisher.py" "firebase_client.py" "bracelet_identity.py" "website_monitor.py" "autonomous_recorder.py" "export_recordings.py" "bootstrap_wifi.py" "public_model_runtime.py" "install_bracelet_service.sh" "%STEM_PI_HOST%:~/"
if errorlevel 1 goto failed
ssh "%STEM_PI_HOST%" "mkdir -p ~/public_models"
if errorlevel 1 goto failed
scp "public_models\activity_public.json" "public_models\ppg_quality_public.json" "public_models\ENABLED" "public_models\first_setup_training.json" "%STEM_PI_HOST%:~/public_models/"
if errorlevel 1 goto failed

echo Installing Pi dependencies and autonomous bracelet service. Enter your Pi password when prompted.
ssh -t "%STEM_PI_HOST%" "sed -i 's/\r$//' ~/install_bracelet_service.sh ~/pi_wifi_setup.py ~/sensor_stream.py && bash ~/install_bracelet_service.sh"
if errorlevel 1 goto failed
echo.
echo Pi update complete. Do not run a second direct sensor reader alongside the service.
echo Service installed. The one-time launcher will configure and verify uploads next.
if not defined STEM_SETUP_NO_PAUSE pause
exit /b 0
:failed
echo Update failed. Read the error above, then retry.
if not defined STEM_SETUP_NO_PAUSE pause
exit /b 1
