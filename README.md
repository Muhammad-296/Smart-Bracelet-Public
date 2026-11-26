# Smart Bracelet · SmartTrack R6

![Animated overview of the assembled enclosure, exploded board stack, and R6 sensor carrier](docs/media/smarttrack-overview.gif)

SmartTrack is a STEM wearable prototype built around a Raspberry Pi 3B+, a custom KiCad sensor carrier, and a 3D-printed enclosure. It collects motion, optical, and GPS signals, runs activity inference on the Pi, and sends telemetry to a Firebase dashboard over Wi-Fi.

**Project visuals** · [Prototype photo](#physical-prototype) · [Play the overview](docs/media/smarttrack-overview.gif) · [Exterior render](Mechanical/Enclosure_v20_Centered_R6/Exterior_Preview.png) · [Assembly render](Mechanical/Enclosure_v20_Centered_R6/Assembly_Preview.png) · [PCB render](Hardware/SmartTrack_R6/SmartTrack_R6_Board.png)

## Documentation chapters

| Chapter | Guide | Use it to |
| :---: | --- | --- |
| ![01](docs/media/chapters/01.png) | [System overview](#01-system-overview) | Follow the signal path from the sensors to the dashboard. |
| ![02](docs/media/chapters/02.png) | [Electronics and wiring](Hardware/SmartTrack_R6/README.md) | Open KiCad, wire the carrier, and check fabrication files. |
| ![03](docs/media/chapters/03.png) | [Enclosure and assembly](Mechanical/Enclosure_v20_Centered_R6/START_HERE.md) | Inspect the CAD, choose print files, and dry-fit the stack. |
| ![04](docs/media/chapters/04.png) | [Software and dashboard](Software/STEM_Final_Project/README.md) | Set up the Pi service, preview the dashboard, and find model artifacts. |
| ![05](docs/media/chapters/05.png) | [Validation and troubleshooting](docs/validation.md) | Run the software checks and verify the assembled prototype in stages. |

## Physical prototype

<a href="docs/media/smarttrack-prototype.jpeg"><img src="docs/media/smarttrack-prototype.jpeg" width="360" alt="Assembled SmartTrack enclosure and USB cable on a workbench in front of the dashboard on a laptop"></a>

The assembled SmartTrack prototype beside the dashboard on a laptop. Select the photo to open it at full size.

## 01. System overview

```text
 MPU6050 motion ─────── I²C ┐
 MAX30102 optical ───── I²C ├─ R6 carrier ─ Raspberry Pi 3B+
 ATGM336H GPS ──────── UART ┘                     │
                                        systemd sensor service
                                         ├─ local recording
                                         ├─ activity model and alerts
                                         └─ queued uploads over Wi-Fi
                                                    │
                                       Firebase Realtime Database
                                                    │
                                           Browser dashboard
```

| Layer | What it does | Main files |
| --- | --- | --- |
| **R6 carrier** | Connects power, Pi I²C, Pi UART, and three sensor modules. The board measures 85 × 56 mm. | [KiCad project](Hardware/SmartTrack_R6/SmartTrack.kicad_pro) · [BOM](Hardware/SmartTrack_R6/BOM.csv) |
| **v20 enclosure** | Centers the Pi and carrier on a common mounting pattern with access to the Pi ports. | [FreeCAD assembly](Mechanical/Enclosure_v20_Centered_R6/SmartTrack_Complete_Assembly.FCStd) · [Drawings](Mechanical/Enclosure_v20_Centered_R6/Enclosure_v20_Dimensions.pdf) |
| **Pi runtime** | Reads the sensors, maintains a local snapshot, applies model and alert logic, and queues uploads while offline. | [Sensor stream](Software/STEM_Final_Project/sensor_stream.py) · [Service runtime](Software/STEM_Final_Project/bracelet_service.py) |
| **Firebase dashboard** | Shows telemetry freshness, activity, GPS status, Wi-Fi presence, and alert state. | [Dashboard source](Software/STEM_Final_Project/firebase/web/) · [Database rules](Software/STEM_Final_Project/firebase/database.rules.json) |

> [!IMPORTANT]
> SmartTrack is a prototype. Its displayed pulse and SpO₂ values include a randomized, motion-dependent baseline. Connectivity-based presence and GPS status are separate signals. Use the displayed readings and alerts for demonstrations only.

### Choose a starting point

- **Review the design.** Open the [PCB render](Hardware/SmartTrack_R6/SmartTrack_R6_Board.png), [exploded STEP](Mechanical/Enclosure_v20_Centered_R6/SmartTrack_Exploded_Assembly.step), and [technical drawings](Mechanical/Enclosure_v20_Centered_R6/Enclosure_v20_Dimensions.pdf).
- **Build the prototype.** Start with the [carrier wiring](Hardware/SmartTrack_R6/README.md#wiring-from-the-pi), then follow the [print and assembly sequence](Mechanical/Enclosure_v20_Centered_R6/START_HERE.md#print-and-assemble).
- **Try the software.** Run [the local checks](docs/validation.md#run-the-software-checks) or [preview the dashboard](Software/STEM_Final_Project/README.md#preview-the-dashboard) before provisioning a Pi.

### Repository layout

```text
Hardware/SmartTrack_R6/                 KiCad, local libraries, BOM, Gerbers, drills
Mechanical/Enclosure_v20_Centered_R6/   FreeCAD, STEP, STL, drawings, CAD scripts
Software/STEM_Final_Project/            Pi runtime, web app, models, tests
docs/                                   Validation guide and documentation media
```

### Verification and licensing

The repository includes archived KiCad checks, CAD and mesh reports, and software regression tests. See [Chapter 05](docs/validation.md) for the physical fit, sensor, and live upload checks to run on a specific build.

Dataset terms and attribution are recorded alongside the [training artifacts](Software/STEM_Final_Project/public_models/LICENSE_DATASETS.txt). The project source and CAD files have no repository-wide license specified. Keep device credentials, local setup notes, alert configuration, and raw recordings outside Git.

Deployment settings are supplied locally. Start with the [browser configuration template](Software/STEM_Final_Project/firebase/web/config.example.json) and the [Firebase setup guide](Software/STEM_Final_Project/README.md#firebase-configuration).
