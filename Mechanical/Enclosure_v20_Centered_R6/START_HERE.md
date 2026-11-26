# Chapter 03 · Enclosure and assembly

![](../../docs/media/chapters/03-banner.png)

[Documentation chapters](../../README.md#documentation-chapters) · [← Electronics and wiring](../../Hardware/SmartTrack_R6/README.md) · [Software and dashboard →](../../Software/STEM_Final_Project/README.md)

![Assembled enclosure and exploded view showing the centered Raspberry Pi and R6 carrier](Assembly_Preview.png)

The **140 × 100 × 80 mm** housing holds the Raspberry Pi 3B+ and actual SmartTrack R6 KiCad carrier on the same X=0, Y=0 centerlines. Each board measures 85 × 56 mm. Nominal board-edge clearances to the inner shell are 25 mm left and right and 19.5 mm front and rear.

**On this page** · [Board stack](#board-stack) · [Files](#files) · [Print and assemble](#print-and-assemble) · [Cable access](#cable-access) · [Fit checks](#fit-checks)

## Board stack

Measured from the inside face of the base, the Pi sits at Z=25–26.6 mm and the R6 carrier at Z=51.6–53.2 mm. The boards share a 58 × 49 mm mounting pattern, X=−39/+19 and Y=±24.5 mm. The R6 carrier uses its actual outline, four Ø3.4 mounting holes, and 26 component drills from the KiCad export. The substrate profile is extruded to the nominal 1.6 mm thickness. Connector and module heights in the assembly are envelopes for clearance checking.

| Location | Hardware |
| --- | --- |
| Base to Pi | Four 25 mm lower standoffs, M3 female at the base and M2.5 female at the Pi. Four M3 × 8 low-head base screws. |
| Pi to R6 carrier | Four straight 25 mm upper standoffs, M2.5 male at the Pi and M3 female at the carrier. Install four M3 × 5 carrier screws. |
| Cover and base to housing | Four M3 × 6 cover and four M3 × 8 base screws. |

The R6 assembly omits the MAX30205 electronics. The base still provides the previous sensor recess geometry. Verify physical fit of the populated carrier, standoffs, installed cables, and lid sensors.

## Exterior finish

The cover has four rounded grooves, each 1.8 mm wide and 0.4 mm deep. The long walls have one 92 × 5 mm recessed band per side at Z=51, cut 0.35 mm into the wall. The recesses are part of the print geometry. The preview shows a proposed teal finish against a graphite housing and satin-silver lid.

## Main housing mounting holes

The housing has four through-pilots in the upper R8 bosses and four in the lower R8 bosses. The top bosses are 8 mm deep, and the bottom bosses are 6 mm deep. Each hole starts with a 0.5 mm-deep chamfer, 3.5 mm at the mating surface, and continues as a 2.5 mm through-pilot. After printing, clear support material, verify the pilot diameter and tap from the cover or base mating surface with an M3 x 0.5 tap. The CAD and print files model the pilot and chamfer geometry.

## Files

| Task | Open |
| --- | --- |
| Review the assembly | [FreeCAD](SmartTrack_Complete_Assembly.FCStd) · [Complete STEP](SmartTrack_Complete_Assembly.step) · [Exploded STEP](SmartTrack_Exploded_Assembly.step) |
| Print the supplied geometry | [Single-part STL files](RIGID_PARTS/) · [Plate layouts](PLATE_LAYOUTS/) · [Optional parts](OPTIONAL_PARTS/) |
| Check dimensions and fit | [Four-sheet drawing set](Enclosure_v20_Dimensions.pdf) · [Parts list](PARTS_LIST.md) · [Cable envelopes](CABLE_CLEARANCE/) |
| Review generated checks | [CAD validation](validation.json) · [Mesh validation](MESH_VALIDATION.json) |

For regeneration, run [`build_complete.py`](build_complete.py) with CadQuery, then [`prepare_print.py`](prepare_print.py) for the print meshes. The [render script](render_preview.py) uses Matplotlib. The [PDF drawing script](create_drawings.py) uses ReportLab, svglib, and Pillow. Run [`create_freecad_document.py`](create_freecad_document.py) in a FreeCAD-capable Python environment to import the STEP solids at their named assembly placements.

## Print and assemble

1. Compare the [dimension drawings](Enclosure_v20_Dimensions.pdf) and [parts list](PARTS_LIST.md) with your actual boards, fasteners, plugs, and straps.
2. Slice the [rigid parts](RIGID_PARTS/) in millimeters at 100% scale. The [plate layouts](PLATE_LAYOUTS/) target nominal 220 × 220 mm beds. Review orientation notes in the [mesh report](MESH_VALIDATION.json).
3. Clear supports from cable openings and pilot holes. Verify the pilot diameter before tapping the eight housing bosses as described above.
4. Dry-fit the Pi and R6 carrier onto the lower and upper standoffs. Check fastener seating, board clearance, access to the Pi ports, and cable routing with the cover and base in place.
5. Confirm the chosen build with the [bench checks](../../docs/validation.md#verify-the-running-prototype).

> [!NOTE]
> The standard base leaves the old temperature-sensor window area blank. The optional directory holds alternate cover geometry, a concept window base, a temperature retainer, and a button cap. Check these variants against your physical parts before choosing one.

## Cable access

The front (-Y) window is 65 × 26 mm, centered at X=-10.5, Z=29.5. The right (+X) window is 64 × 34 mm, centered at Y=+0.5, Z=32. Both have R4 corners. The button, LED and vent row moved to +Y. The front serves Micro-USB power, full-size HDMI and 3.5 mm A/V. The right end serves RJ45 Ethernet and four USB-A sockets.

| Port | Socket center along wall | Face from outer wall | Modeled maximum plug width × height |
| --- | --- | --- | --- |
| Micro-USB | X=-31.9 | 21.4 mm | 14 × 10 mm |
| HDMI Type A | X=-10.5 | 20.5 mm | 24 × 14 mm |
| 3.5 mm A/V | X=+11.0 | 19.5 mm | 14 × 14 mm |
| RJ45 Ethernet | Y=-17.75 | 25.5 mm | 19 × 17 mm including boot and latch |
| USB-A | Y=+1, +19 | 25.5 mm | 16 × 7.5 mm per plug for adjacent sockets |

The straight insertion paths include 1 mm of additional margin per cross-section side. The nominal plug bodies were also checked together. The STEP envelopes are in CABLE_CLEARANCE. These envelopes allow for cable overmolds and the RJ45 latch but are not a physical handling test. Check the reach and ease of disconnecting your cables before printing the full housing. Large adapters and right-angle plugs require their own fit check.

Plan positions come from Raspberry Pi's [board drawing](https://pip-assets.raspberrypi.com/categories/532-raspberry-pi-3-model-b/documents/RP-008337-DS-2-raspberry-pi-3-b-plus-mechanical-drawing.pdf) and companion DXF (RP-008336-DS). Socket heights were estimated from the board and [official case drawing](https://pip-assets.raspberrypi.com/categories/532-raspberry-pi-3-model-b/documents/RP-008160-DS-1-raspberry-pi-3-b-plus-case-mechanical-drawing.pdf).

## Fit checks

See the [assembled prototype photo](../../README.md#physical-prototype) for a reference alongside the CAD views above.

Check the actual cables against the listed envelopes and confirm you can release the RJ45 latch. Check the actual sensor heights, cable and retainer fit, strap fit, and fastening before printing the wearable assembly. The watch bands and spring bars are shown as purchased-hardware references.

**Next** · [Set up the Pi service and dashboard →](../../Software/STEM_Final_Project/README.md)
