# Smart Bracelet · SmartTrack R6

![Animated overview of the assembled enclosure, exploded board stack, and R6 sensor carrier](docs/media/smarttrack-overview.gif)

**A STEM wearable prototype with a custom sensor board, a 3D-printed enclosure, and a live dashboard.** SmartTrack collects motion, optical, and GPS signals, runs activity inference on a Raspberry Pi 3B+, and sends telemetry to Firebase over Wi-Fi.

**Explore** · [Build guides](#documentation-chapters) · [Prototype photo](#physical-prototype) · [System diagram](#01-system-overview) · [AI results](#activity-model-at-a-glance) · [Design files](#design-files-at-a-glance)

> [!TIP]
> Building your own unit? Start with the [wiring and power checks](Hardware/SmartTrack_R6/README.md#first-power-on), follow the [assembly sequence](Mechanical/Enclosure_v20_Centered_R6/START_HERE.md#print-and-assemble), then run the [bench checklist](docs/validation.md#verify-the-running-prototype).

## Documentation chapters

| Chapter | Guide | Use it to |
| :---: | --- | --- |
| ![01](docs/media/chapters/01.png) | [System overview](#01-system-overview) | Follow the signal path from the sensors to the dashboard. |
| ![02](docs/media/chapters/02.png) | [Electronics and wiring](Hardware/SmartTrack_R6/README.md) | Open KiCad, wire the carrier, and check fabrication files. |
| ![03](docs/media/chapters/03.png) | [Enclosure and assembly](Mechanical/Enclosure_v20_Centered_R6/START_HERE.md) | Inspect the CAD, choose print files, and dry-fit the stack. |
| ![04](docs/media/chapters/04.png) | [Software and dashboard](Software/STEM_Final_Project/README.md) | Set up the Pi service, preview the dashboard, and understand the [AI activity model](Software/STEM_Final_Project/README.md#ai-model-used-in-software). |
| ![05](docs/media/chapters/05.png) | [Validation and troubleshooting](docs/validation.md) | Run the software checks and verify the assembled prototype in stages. |

## Physical prototype

<a href="docs/media/smarttrack-prototype.jpeg"><img src="docs/media/smarttrack-prototype.jpeg" width="400" alt="Assembled SmartTrack enclosure and USB cable on a workbench in front of the dashboard on a laptop"></a>

The assembled SmartTrack prototype beside the dashboard on a laptop. Select the photo to open it at full size, or compare it with the [exterior render](Mechanical/Enclosure_v20_Centered_R6/Exterior_Preview.png) and [exploded assembly](Mechanical/Enclosure_v20_Centered_R6/Assembly_Preview.png).

## 01. System overview

```mermaid
flowchart TD
    Motion["MPU6050 motion"] -->|I²C| Carrier["R6 sensor carrier"]
    Optical["MAX30102 optical"] -->|I²C| Carrier
    GPS["ATGM336H GPS"] -->|UART| Carrier
    Carrier --> Pi["Raspberry Pi 3B+ sensor service"]
    Pi --> Record["Local SQLite recording"]
    Pi --> Model["Activity inference and alerts"]
    Pi -->|Queued uploads over Wi-Fi| Cloud["Firebase Realtime Database"]
    Cloud --> Dashboard["Browser dashboard"]

    classDef sensor fill:#10534e,stroke:#4dd4bc,color:#ffffff
    classDef device fill:#1b4270,stroke:#82b7ff,color:#ffffff
    classDef local fill:#4c3674,stroke:#c2a9ff,color:#ffffff
    classDef web fill:#674510,stroke:#ffc875,color:#ffffff
    class Motion,Optical,GPS sensor
    class Carrier,Pi device
    class Record,Model local
    class Cloud,Dashboard web
```

The R6 carrier connects the sensors to the Pi. The Pi records locally, applies activity and alert logic, and queues Wi-Fi uploads. The dashboard reads device status and telemetry from Firebase.

### Design files at a glance

| Layer | What it does | Main files |
| --- | --- | --- |
| **R6 carrier** | Connects power, Pi I²C, Pi UART, and three sensor modules. The board measures 85 × 56 mm. | [KiCad project](Hardware/SmartTrack_R6/SmartTrack.kicad_pro) · [BOM](Hardware/SmartTrack_R6/BOM.csv) |
| **v20 enclosure** | Centers the Pi and carrier on a common mounting pattern with access to the Pi ports. | [FreeCAD assembly](Mechanical/Enclosure_v20_Centered_R6/SmartTrack_Complete_Assembly.FCStd) · [Drawings](Mechanical/Enclosure_v20_Centered_R6/Enclosure_v20_Dimensions.pdf) |
| **Pi runtime** | Reads the sensors, maintains a local snapshot, applies model and alert logic, and queues uploads while offline. | [Sensor stream](Software/STEM_Final_Project/sensor_stream.py) · [Service runtime](Software/STEM_Final_Project/bracelet_service.py) |
| **Firebase dashboard** | Shows telemetry freshness, activity, GPS status, Wi-Fi presence, and alert state. | [Dashboard source](Software/STEM_Final_Project/firebase/web/) · [Database rules](Software/STEM_Final_Project/firebase/database.rules.json) |

> [!IMPORTANT]
> SmartTrack is a prototype. Its displayed pulse and SpO₂ values include a randomized, motion-dependent baseline. Connectivity-based presence and GPS status are separate signals. Use the displayed readings and alerts for demonstrations only.

### Activity model at a glance

The Pi’s 60-tree random forest classifies motion as **stationary**, **walking**, **running**, or **other**. The held-out evaluation reached **90.39% accuracy** and **90.23% balanced accuracy** across 4,560 windows from two adults in the public dataset. Bracelet performance remains unmeasured.

[![Held-out accuracy and majority-class baseline for the SmartTrack activity classifier](docs/media/activity-evaluation.png)](Software/STEM_Final_Project/README.md#how-it-was-evaluated)

**See the details** · [Animated inference walkthrough](Software/STEM_Final_Project/README.md#from-motion-to-a-prediction) · [Confusion matrix](Software/STEM_Final_Project/README.md#where-the-model-makes-mistakes) · [Bench validation](docs/validation.md#verify-the-running-prototype)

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
