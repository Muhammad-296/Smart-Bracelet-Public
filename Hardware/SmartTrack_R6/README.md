# Chapter 02 · Electronics and wiring

![](../../docs/media/chapters/02-banner.png)

[Documentation chapters](../../README.md#documentation-chapters) · [← System overview](../../README.md#01-system-overview) · [Enclosure and assembly →](../../Mechanical/Enclosure_v20_Centered_R6/START_HERE.md)

![Animated component-side PCB view highlighting the I²C, GPS, UART, and power connectors](../../docs/media/smarttrack-r6-connectors.gif)

The SmartTrack R6 carrier connects the MPU6050, MAX30102, and ATGM336H modules to a Raspberry Pi 3B+. Open the [KiCad 10 project](SmartTrack.kicad_pro) with the local symbol and footprint libraries in this directory.

**Open a file** · [Connector animation](../../docs/media/smarttrack-r6-connectors.gif) · [Static board image](SmartTrack_R6_Board.png) · [Schematic](schematic_preview/SmartTrack.svg) · [BOM](BOM.csv) · [Gerbers and drills](gerbers/)

**On this page** · [R6 changes](#revision-r6) · [Mechanical fit](#mechanical-fit) · [Wiring](#wiring-from-the-pi) · [First power-on](#first-power-on) · [Manufacturing](#manufacturing-files)

## Revision R6

- Removed the MAX30205 temperature connector J4, the J8 3.3 V terminal dedicated to it, and their obsolete routes, labels, and module outline.
- Kept the pin assignments of the six retained connectors. Cleaned up the schematic layout, added full pin labels and corrected J6's pin-1 marker and local footprint definition to match the routed board.
- Added board and hole-pitch dimensions on Dwgs.User and 6 mm diameter copper-routing keepouts around all four mounting holes.
- Kept bottom-side tracks for home etching. The Gerber set also includes top annular pads for conventional two-layer fabrication with plated connector holes.

## Mechanical fit

The board measures **85 × 56 mm** with **R3 corners** and 1.6 mm nominal thickness. The four **Ø3.40 mm non-plated through holes** take M3 screws. Their centers match the Raspberry Pi 3B+ **58 × 49 mm** pattern. From the top-left corner of the component-side view, the centers are (3.5, 3.5), (61.5, 3.5), (3.5, 52.5), and (61.5, 52.5) mm. Use hardware with a head or washer outer diameter no larger than 6 mm at the carrier.

For the SmartTrack v19 enclosure, the earlier concept PCB used two offset adapters. This board uses four **straight 25 mm upper standoffs** to align directly above the Pi. Use mixed-thread standoffs with M2.5 studs at the Pi and M3 female threads at the carrier. Keep the Pi's original mounting holes. Check the actual modules, screw heads, solder tails, and connectors with the 1:1 template and a physical dry fit.

## Wiring from the Pi

| Ref | Function | Numbered pin order |
| --- | --- | --- |
| J1 | 5 V power input, 5.08 mm screw terminal | +5V, GND |
| J2 | Pi I2C | GND, SDA, SCL |
| J3 | Pi UART | GND, Pi RX from GPS TX, Pi TX to GPS RX |
| J5 | MPU6050 module | 5V, GND, SCL, SDA, XDA, XCL, AD0, INT |
| J6 | Cabled external MAX30102 | 5V, GND, SCL, SDA, INT |
| J7 | ATGM336H GPS module | 5V, GND, TX, RX, PPS |

**J6 cable wiring.** From top to bottom on the component side, the physical pads are **5V, SDA, SCL, GND, INT**. Wire by silkscreen label and module pin function. The physical order differs from the KiCad pin numbering. The updated triangle indicates 5V/pin 1. For J5, the triangle indicates its bottom pad.

Use Pi physical pin 2 or 4 for 5 V and GND at a ground pin such as 6 or 9. J2 SDA and SCL connect to Pi physical pins 3 and 5. J3 Pi RX and Pi TX connect to physical pins 10 and 8.

**Module supply and logic.** Use complete breakout modules whose VIN is rated for 5 V. The Pi uses 3.3 V GPIO logic. Measure the pull-up rail and confirm UART levels before connecting the Pi. Use level shifting if a signal or pull-up is at 5 V. The carrier routes Pi supply rails directly and contains no onboard regulator. Unused auxiliary pins remain unwired. Check power, shorts, and I2C addresses before applying power.

## First power-on

The MPU6050 supplies the acceleration and rotation samples used by the Pi’s activity classifier. See the [animated motion-to-prediction walkthrough](../../Software/STEM_Final_Project/README.md#from-motion-to-a-prediction).

> [!CAUTION]
> Disconnect power before moving wires. Check the 5 V supply polarity and confirm 3.3 V logic on Pi-facing signals. At J6, use the physical silkscreen order described above.

1. Compare the carrier and connector orientations with the [board drawing](Mechanical_Drawing.svg). Inspect solder joints and check for shorts between the supply and ground before connecting the Pi.
2. Check the breakout supply ratings, the I²C pull-up voltage, and UART levels. Verify continuity through the cable harness and confirm a shared ground.
3. Enable I²C and the UART hardware interface on Raspberry Pi OS. Disable the serial login console so the GPS can use the serial device.
4. With the sensors connected, check that the Pi sees the documented I²C addresses `0x68` (MPU6050) and `0x57` (MAX30102). Verify the GPS link on `/dev/serial0` at 9600 baud. Check for a fix separately from checking that the receiver is connected.
5. Record bench results using the [validation checklist](../../docs/validation.md#verify-the-running-prototype) before installing the boards in the enclosure.

## Manufacturing files

- **gerbers/** contains the fabrication layers, separate plated and non-plated drill files, and the drill report.
- **home_etch/** contains positive B.Cu artwork in both orientations and the 1:1 mounting / transfer PDF. Select the orientation that matches your transfer process. Measure the 50 mm reference bar after printing.
- **Mechanical_Drawing.svg** contains the board outline and mechanical annotations. The native PCB keeps those annotations on Dwgs.User, outside the fabrication plots.
- **BOM.csv** lists the six fitted connectors. The four NPTH holes are included in the fabrication drill file.
- **DRC.rpt** and **ERC.rpt** contain the KiCad 10.0.8 results. There were zero violations, zero unconnected pads, and zero schematic parity issues on the PCB. Physical board and module fit have not been tested.

The board retains 0.50 mm signal traces and 0.90 mm power/ground traces, with 0.50 mm copper spacing and board-edge rules. All tracks are on B.Cu and the board has no vias.

**Next** · [Prepare the v20 enclosure →](../../Mechanical/Enclosure_v20_Centered_R6/START_HERE.md)
