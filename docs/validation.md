# Chapter 05 · Validation and troubleshooting

![](media/chapters/05-banner.png)

[Documentation chapters](../README.md#documentation-chapters) · [← Software and dashboard](../Software/STEM_Final_Project/README.md)

Use the supplied design reports and software tests as a starting point. Then check the assembled unit, its sensors, and its Firebase connection on the bench.

**On this page** · [Design checks](#review-the-design-checks) · [Software checks](#run-the-software-checks) · [Bench checklist](#verify-the-running-prototype) · [Troubleshooting](#troubleshoot-by-symptom)

## Review the design checks

| Check | Evidence | Check on your build |
| --- | --- | --- |
| KiCad schematic and PCB | [ERC report](../Hardware/SmartTrack_R6/ERC.rpt) · [DRC report](../Hardware/SmartTrack_R6/DRC.rpt) | Verify soldering, continuity, power polarity, and signal levels. |
| CAD solids and clearances | [CAD report](../Mechanical/Enclosure_v20_Centered_R6/validation.json) · [Dimension drawings](../Mechanical/Enclosure_v20_Centered_R6/Enclosure_v20_Dimensions.pdf) | Dry-fit populated boards, fasteners, and actual plugs. |
| Print meshes | [Mesh report](../Mechanical/Enclosure_v20_Centered_R6/MESH_VALIDATION.json) | Inspect the sliced orientation, mating faces, and final fit. |
| Models | [Evaluation graphs and confusion matrix](../Software/STEM_Final_Project/README.md#how-it-was-evaluated) · [Participant split](../Software/STEM_Final_Project/public_models/activity_split.csv) | Use independently verified labels when evaluating new samples. |

## Run the software checks

Install Python 3 with the `py` launcher and Node.js. In **Windows Command Prompt** at the repository root, run the following commands.

```cmd
cd Software\STEM_Final_Project
py -3 --version
node --version
RUN_PROJECT_TESTS.cmd
```

The [runner](../Software/STEM_Final_Project/RUN_PROJECT_TESTS.cmd) exercises 13 Python and JavaScript check scripts covering sensor logic, Pi integration, GPS, Wi-Fi fallback, training artifacts, and browser behavior. Successful checks verify code and fixtures. Use the checklist below for live sensors and a deployed service.

## Verify the running prototype

| Step | Confirm before continuing |
| --- | --- |
| 1. Dry fit | Both boards seat on the standoffs, the cover clears the modules, plugs are accessible, and wires are free of pinch points. |
| 2. Electrical check | The carrier passes the [first power-on checks](../Hardware/SmartTrack_R6/README.md#first-power-on). The expected I²C devices are visible on the Pi. |
| 3. Service check | `systemctl is-active stem-bracelet.service` reports `active`, and `systemctl is-enabled stem-bracelet.service` reports `enabled`. |
| 4. Sensor check | The motion and optical modules report connected. Test the GPS outdoors and distinguish receiver connection, satellite acquisition, and a valid fix. |
| 5. Dashboard check | Upload age stays low while connected. Compare the timestamp before and after a controlled Wi-Fi reconnect, allowing queued readings to resume. |
| 6. Reboot check | After a controlled reboot, confirm the service starts and the dashboard returns to fresh telemetry. |

> [!TIP]
> For each pass, record the Git commit, CAD revision, Pi OS, sensor modules, and result. Keep recordings, locations, and device credentials out of shared notes.

## Troubleshoot by symptom

| Symptom | Check first |
| --- | --- |
| SSH times out | Confirm the Pi’s current address and check reachability from your computer. |
| A sensor is missing | Check supply, ground, enablement, signal wiring, and expected address or serial port. |
| GPS connects with zero satellites | Inspect the antenna connection and test with a clear view of the sky. |
| Service exits or restarts | On the Pi, run `sudo journalctl -u stem-bracelet.service -n 40 --no-pager` and inspect the first error. |
| Dashboard stays stale | Check the Pi clock, Wi-Fi, service logs, device ID, and authorized writer configuration. |
| An enclosure port is obstructed | Compare the actual connector and latch with the [modeled cable envelopes](../Mechanical/Enclosure_v20_Centered_R6/START_HERE.md#cable-access). |

[Return to the documentation chapters ↑](../README.md#documentation-chapters)
