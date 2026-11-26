# Chapter 04 · Software and dashboard

![](../../docs/media/chapters/04-banner.png)

[Documentation chapters](../../README.md#documentation-chapters) · [← Enclosure and assembly](../../Mechanical/Enclosure_v20_Centered_R6/START_HERE.md) · [Validation and troubleshooting →](../../docs/validation.md)

This chapter covers the Windows preview, Raspberry Pi service, Firebase configuration, and model files. Run the `.cmd` launchers in **Windows Command Prompt**. Run the `systemctl` commands on the **Raspberry Pi**.

**On this page** · [Preview](#preview-the-dashboard) · [Prepare the Pi](#prepare-the-pi) · [Install or update](#install-or-update-the-pi-service) · [Firebase](#firebase-configuration) · [Runtime](#service-and-data-flow) · [Models](#models-and-recordings)

## Preview the dashboard

Install Python 3 with the Windows `py` launcher. From the repository root in Command Prompt, run the commands below.

```cmd
cd Software\STEM_Final_Project
py -3 --version
START_FIREBASE_WEB.cmd
```

Open [the local preview](http://127.0.0.1:8766/) and keep the command window open. Press `Ctrl+C` to stop the preview.

> [!NOTE]
> The preview serves the dashboard and bundled model report from your computer. To enable live telemetry, create a local browser config as described below. Run [the software tests](../../docs/validation.md#run-the-software-checks) for an offline logic check.

## Prepare the Pi

| Requirement | Check |
| --- | --- |
| Raspberry Pi 3B+ with Raspberry Pi OS | Complete the [carrier bring-up checks](../../Hardware/SmartTrack_R6/README.md#first-power-on) before connecting the populated stack. |
| SSH access | Enable SSH on the Pi. Run `hostname -I` on the Pi to find its address, then try `ssh piuser@raspberrypi.local` from Windows. Replace the example with your actual username and hostname or IP. |
| I²C | Enable the bus. Expected addresses for the documented wiring are `0x68` for the MPU6050 and `0x57` for the MAX30102. |
| Serial hardware | Enable UART, disable the serial login console, and check the GPS connection. The documented default is `/dev/serial0` at 9600 baud. |
| Internet and clock | The Pi needs internet access for dependencies and Firebase, and an accurate system clock for freshness checks. |

## Install or update the Pi service

Run the appropriate command from `Software\STEM_Final_Project`. Replace the example SSH target with your own.

| Situation | Windows command | What it does |
| --- | --- | --- |
| First setup with an authorized Firebase writer | `START_ALL.cmd piuser@raspberrypi.local` | Checks or trains model artifacts, installs the service, provisions the writer configuration, and checks for fresh telemetry. Put the private config in place first. |
| Update an already provisioned Pi | `UPDATE_PI.cmd piuser@raspberrypi.local` | Copies the Pi runtime and model files, installs dependencies, and enables the service. |

For a new Pi, place the authorized device configuration at `private\firebase.pi.json` before running `START_ALL.cmd`. Pass your actual SSH target explicitly. First setup can download the training datasets and retrain models before the Pi installation proceeds.

After setup, log in to the Pi with SSH and check the service.

```bash
systemctl is-active stem-bracelet.service
systemctl is-enabled stem-bracelet.service
sudo journalctl -u stem-bracelet.service -n 40 --no-pager
```

Expect `active` and `enabled`. In the dashboard, check that the device is connected and the upload age stays low. A connected GPS receiver can still report zero satellites or no position fix. See [Chapter 05](../../docs/validation.md#verify-the-running-prototype) for a bench test sequence.

## Firebase configuration

| File or setting | Purpose |
| --- | --- |
| [`firebase/web/config.example.json`](firebase/web/config.example.json) | Copy the template to the ignored file `firebase/web/config.json`. Set `databaseURL` to the HTTPS regional Firebase Realtime Database URL, `apiKey` to the browser API key, and leave `deviceId` at `bracelet-01` for the supplied dashboard and demo rules. |
| `private/firebase.pi.json` | Private writer settings `url`, `api_key`, `device_id`, and `refresh_token`. The provisioning script installs this configuration in the Pi user’s home directory as `cloud_device.json`. |
| [`firebase/database.rules.json`](firebase/database.rules.json) | Database permissions and validation. Writes require the authenticated UID configured as the device writer under `access/<device>/writer`. |
| [`firebase/firebase.json`](firebase/firebase.json) | Hosting directory, response headers, and database rules file reference. |

Use your own Firebase project, align the Pi and browser device IDs, and assign the approved writer UID. After configuring and signing in to the Firebase CLI, `DEPLOY_WEBSITE.cmd your-firebase-project-id` deploys the website only. Review the database rules separately before deploying them.

`OPEN_WEBSITE.cmd` opens the URL in the local `STEM_DASHBOARD_URL` environment variable. For the optional Windows startup watcher, create `%LOCALAPPDATA%\STEMDashboard\deployment.local.json` with the HTTPS `dashboardUrl` and `telemetryUrl` values before running `Install STEM Dashboard.cmd`. Use the configured demo database’s `latest.json` URL for the watcher.

> [!WARNING]
> Use synthetic telemetry in an isolated Firebase project for public demos. Keep refresh tokens, exported settings credentials, real recordings, and location data outside Git and the dashboard’s public web directory.

## Service and data flow

| Stage | Where to look |
| --- | --- |
| Sensors and snapshot | [`sensor_stream.py`](sensor_stream.py) reads I²C and UART. [`bracelet_service.py`](bracelet_service.py) writes the current snapshot to `/run/stem-bracelet/latest.json`. |
| Alerts and model runtime | [`staff_alerts.py`](staff_alerts.py) applies alert logic. [`public_model_runtime.py`](public_model_runtime.py) loads the trained artifacts. |
| Local recording | [`autonomous_recorder.py`](autonomous_recorder.py) writes unlabelled samples to `bracelet_state/sensor-dataset.sqlite3`. |
| Firebase delivery | [`cloud_publisher.py`](cloud_publisher.py) manages uploads. [`firebase_client.py`](firebase_client.py) authenticates and maps packets into the database. |
| Browser | [`firebase/web/app.js`](firebase/web/app.js) updates the dashboard. [`firebase/web/core.mjs`](firebase/web/core.mjs) implements shared display and status logic. |

The dashboard derives its presence display from the reported Wi-Fi and GPS receiver connection states. Both connected gives **In school**, both explicitly disconnected gives **Student out**, and mixed or stale states give **Unknown**. GPS location requires a position fix.

## Models and recordings

- [Portable models and evaluation results](public_models/) include an activity classifier and a PPG signal-quality model. The [training manifest](public_models/training_manifest.json) records source archives, algorithm, seed, and outputs.
- [Boot and training notes](BOOT_AND_TRAIN_GUIDE.txt) describe dataset provenance, training behavior, and pulse display logic. `TRAIN_ONCE.cmd` checks existing artifacts and trains when needed. `TRAIN_ONCE.cmd --force` requests retraining.
- [`export_recordings.py`](export_recordings.py) reads the local SQLite file and writes JSON Lines. Use `--sensor all`, `motion`, `optical`, or `gps` and give `--out` a path outside Git. For supervised training, collect independently verified labels for those samples.

**Next** · [Run the validation checklist →](../../docs/validation.md)
