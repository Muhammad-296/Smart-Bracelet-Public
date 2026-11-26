"""SmartTrack complete CONCEPT assembly. mm. Requires CadQuery. No hardware certification."""
from pathlib import Path
import cadquery as cq
import json, math
CONFIG=json.loads((Path(__file__).resolve().parent/'dimensions.json').read_text())
L,W,H=CONFIG['length'],CONFIG['width'],CONFIG['height']
LOWER=float(CONFIG['lower_spacer']);UPPER=float(CONFIG['upper_spacer'])
PI_T=PCB_T=float(CONFIG['pcb_thickness_assumed'])
PI_X=CONFIG['pi_mount_x'];MOUNT_Y=CONFIG['board_mount_y']
M3=CONFIG['general_screw_nominal_diameter']
M3_CLEAR=CONFIG['m3_clearance_diameter'];M3_PILOT=CONFIG['m3_tap_pilot_diameter']
M3_HEAD=5.5;M3_COUNTERBORE=6.2
TOP_BOSS=CONFIG['gusset_top_height'];BOTTOM_BOSS=CONFIG['gusset_bottom_height']
ENTRY_D=CONFIG['housing_pilot_entry_diameter'];ENTRY_DEPTH=CONFIG['housing_pilot_entry_depth']
SIDE_DEPTH=CONFIG['side_accent_depth']; SIDE_Z=CONFIG['side_accent_center_z']
LID_DEPTH=CONFIG['lid_accent_depth']; LID_WIDTH=CONFIG['lid_accent_width']
PI_DRILL=CONFIG['pi_hole_diameter'];PI_M2P5_PILOT=2.1
PORT_LIFT=LOWER-10
PI_PORTS=CONFIG['pi_ports']
POWER_X=PI_PORTS[0]['center']; POWER_FACE=PI_PORTS[0]['face']; POWER_BODY_LENGTH=22
FRONT_WINDOW=CONFIG['front_port_window']; RIGHT_WINDOW=CONFIG['right_port_window']
assert CONFIG['upper_pcb_mount_x']==PI_X
PI_BOTTOM=LOWER;PI_TOP=LOWER+PI_T;PCB_BOTTOM=PI_TOP+UPPER;PCB_TOP=PCB_BOTTOM+PCB_T
POWER_Z=PI_TOP+PI_PORTS[0]['plug_levels'][0]
R=10.; PX=L/2-8; PY=W/2-6; TX=L/2-25
TY=W/2+3; SY=W/2+4; FY=-W/2+3.5
STRAP_MID=SY-.1; LUG_AXIS=W/2+5; BAND_SHIFT=LUG_AXIS-40

ROOT=Path(__file__).resolve().parent
for d in ('STEP','REFERENCE_STL','BREP'): (ROOT/d).mkdir(exist_ok=True)
def rr(l,w,r,z,h,x=0,y=0):
 return cq.Workplane('XY',origin=(x,y,z)).rect(l,w).extrude(h).edges('|Z').fillet(r)
def box(l,w,h,x=0,y=0,z=0):
 return cq.Workplane('XY',origin=(x,y,z)).box(l,w,h,centered=(True,True,False))
def cylinder(d,h,x=0,y=0,z=0):
 return cq.Workplane('XY',origin=(x,y,z)).circle(d/2).extrude(h)
parts={};items=[]
def add(name,shape,color=(.08,.15,.24),offset=(0,0,0),rot=None,category='mechanical',note=''):
 assert shape.val().isValid(),name
 assert len(shape.solids().vals())>=1,name
 parts[name]=shape
 items.append(dict(name=name,color=color,offset=offset,rotation=rot,category=category,note=note))
 return shape

housing=rr(L,W,R,0,H).cut(rr(L-5,W-5,R-2.5,-1,H+2))
for x in (-PX,PX):
 for y in (-PY,PY):
  housing=housing.union(cylinder(16,TOP_BOSS,x,y,H-TOP_BOSS).intersect(rr(L,W,R,H-TOP_BOSS,TOP_BOSS))).union(cylinder(16,BOTTOM_BOSS,x,y,0).intersect(rr(L,W,R,0,BOTTOM_BOSS)))
  # Two triangular gussets tie each boss to the adjacent walls, top and bottom.
  sx=1 if x>0 else -1;sy=1 if y>0 else -1
  for z,hh in [(0,BOTTOM_BOSS),(H-TOP_BOSS,TOP_BOSS)]:
   for pts in [[(x,y),(x-sx*8,sy*(W/2-1.5)),(x,sy*(W/2-1.5))],[(x,y),(sx*(L/2-1.5),y-sy*8),(sx*(L/2-1.5),y)]]:
    rib=cq.Workplane('XY',origin=(0,0,z)).polyline(pts).close().extrude(hh)
    rib=rib.intersect(rr(L,W,R,z,hh))
    housing=housing.union(rib)
  # Cut each boss through so the tap can pass and clear chips.
  housing=housing.cut(cylinder(M3_PILOT,TOP_BOSS+2,x,y,H-TOP_BOSS-1))
  housing=housing.cut(cylinder(M3_PILOT,BOTTOM_BOSS+2,x,y,-1))
  # Chamfer the two mating faces, where the lid and base screws enter.
  for z,direction in ((0,1),(H,-1)):
   lead_in=cq.Solid.makeCone(ENTRY_D/2,M3_PILOT/2,ENTRY_DEPTH,
                           cq.Vector(x,y,z),cq.Vector(0,0,direction))
   housing=housing.cut(lead_in)
# Keep lower Pi spacer bodies clear of enlarged corner bosses.
for mx in PI_X:
 for my in MOUNT_Y:housing=housing.cut(cylinder(6.6,6.2,mx,my,-.1))
# 22 mm watch-strap lugs, two bands, spring bar axes along X.
for x in (-TX,TX):
 for sy in (-1,1):
  for dx in (-13,13):housing=housing.union(rr(3.6,11,1,0,7,x+dx,sy*(LUG_AXIS-1.5)))
  bore=cq.Workplane('YZ',origin=(x-12.8,sy*LUG_AXIS,3.5)).circle(.6).extrude(25.6)
  housing=housing.cut(bore)
# Pass the molded cable bodies through the wall to the recessed connectors.
for plane,window,normal in (('XZ',FRONT_WINDOW,'Y'),('YZ',RIGHT_WINDOW,'X')):
 origin=(window['center'],-W/2+4,window['z']) if plane=='XZ' else (L/2-4,window['center'],window['z'])
 cutter=cq.Workplane(plane,origin=origin).rect(window['width'],window['height']).extrude(6)
 housing=housing.cut(cutter.edges('|'+normal).fillet(window['radius']))
# The front access window occupies the old control positions.
for x,d in ((-7,8),(5,3.2)):
 housing=housing.cut(cq.Workplane('XZ',origin=(x,-FY,10+PORT_LIFT)).circle(d/2).extrude(-6))
for x in (17,22,27,32,37):
 housing=housing.cut(cq.Workplane('XZ',origin=(x,-FY,13+PORT_LIFT)).slot2D(9,2,angle=90).extrude(-6))
# Millimeter-scale recesses leave the mounting faces and wall openings clear.
plain_housing=housing
for side in (-1,1):
 band=cq.Workplane('XZ',origin=(0,side*(W/2-SIDE_DEPTH),SIDE_Z))
 band=band.rect(CONFIG['side_accent_length'],CONFIG['side_accent_height']).extrude(-side).edges('|Y').fillet(2)
 housing=housing.cut(band)
removed_housing=plain_housing.cut(housing)
assert abs(removed_housing.val().BoundingBox().zmin-(SIDE_Z-CONFIG['side_accent_height']/2))<1e-5
assert abs(removed_housing.val().BoundingBox().zmax-(SIDE_Z+CONFIG['side_accent_height']/2))<1e-5
assert W/2-SIDE_DEPTH>(W-5)/2
# Upper PCB uses the Pi mounting spacers.
add('01_Main_Housing',housing,(.105,.16,.21),note=f'{L}x{W}x{H}; 22mmwatchlugs;gap22.4;ears3.6;springbartipbore1.2;axisY{LUG_AXIS}Z3.5; Pi front and right cable access windows;cornerbossD16R8clippedtooutline;16triangulargussets8mmreach;8 M3 x 0.5 tap locations; D2.5 through-pilots; D3.5 x 0.5 entry chamfers; 0.35 mm recessed side bands')

lid=rr(L,W,R,H,2.5).edges('>Z').fillet(.8)
for x in (-PX,PX):
 for y in (-PY,PY):lid=lid.cut(cylinder(M3_CLEAR,4,x,y,H-.5))
# Top openings: exact requested nominal plan dimensions. Additional print-clearance cover exported separately.
HRX,HRY=-27.,-15.;ANTX,ANTY=27.,-15.
lid=lid.cut(box(20.35,14.37,4,HRX,HRY,H-.5)).cut(box(18.85,5.8,4,ANTX,ANTY,H-.5))
HR_MOUNTS=[]
ANT_MOUNTS=[]
for x,y in HR_MOUNTS+ANT_MOUNTS:lid=lid.cut(cylinder(M3_CLEAR,4,x,y,H-.5))
plain_lid=lid
for length,x,y,angle in CONFIG['lid_accents']:
 groove=cq.Workplane('XY',origin=(x,y,H+2.5-LID_DEPTH)).slot2D(length,LID_WIDTH,angle).extrude(1)
 lid=lid.cut(groove)
removed_lid=plain_lid.cut(lid)
assert len(removed_lid.solids().vals())==4
assert abs(removed_lid.val().BoundingBox().zmin-(H+2.5-LID_DEPTH))<1e-5
add('02_Top_Cover',lid,(.80,.86,.89),note='Four recessed lid accents, 1.8 wide x 0.4 deep; nominal HR 20.35 x 14.37; antenna 18.85 x 5.80')
lid_clearance=lid.cut(box(20.95,14.97,4,HRX,HRY,H-.5)).cut(box(19.45,6.4,4,ANTX,ANTY,H-.5))
cq.exporters.export(lid_clearance,str(ROOT/'STEP'/'02B_Top_Cover_Print_Clearance.step'))


base=rr(L,W,R,-7,7).cut(cq.Workplane('YZ',origin=(0,0,-143)).circle(140).extrude(L/2+5,both=True))
for x in (-PX,PX):
 for y in (-PY,PY):base=base.cut(cylinder(M3_CLEAR,12,x,y,-9)).cut(cylinder(6.2,5,x,y,-9))
# Exact user-supplied module plan sizes; total heights and active windows remain assumptions.
window_fills=[]
SENSORS=[('TEMP',18,21.5,13.6,6)]
for label,x,ll,ww,window in SENSORS:
 base=base.cut(rr(ll+.6,ww+.6,1,-2,2.2,x,0))
 window_fills.append(base.intersect(rr(window,window,.7,-9,10,x,0)))
 base=base.cut(rr(window,window,.7,-9,10,x,0))
 for yy in (-5.5,5.5):
  for xx in (x-14,x+14):base=base.cut(cylinder(M3_PILOT,2.1,xx,yy,-2))
# M3 clearance holes and underside head recesses for the lower Pi standoffs.
for x in PI_X:
 for y in MOUNT_Y:
  base=base.cut(cylinder(M3_CLEAR,12,x,y,-9)).cut(cylinder(M3_COUNTERBORE,5.5,x,y,-9))
add('06_Curved_Sensor_Base',base,(.18,.21,.25),note='R140;center3;TEMPpocket22.1x14.2x2;HRmovedtotop;TEMPwindow6x6UNVERIFIED')
blankbase=base
for fill in window_fills:blankbase=blankbase.union(fill)
assert blankbase.val().isValid()
cq.exporters.export(blankbase,str(ROOT/'STEP'/'06B_Base_Blank_Active_Windows.step'))
# Two removable 1.2 mm retaining strips with M3 clearance and matching base pilots.
for label,x,ll,ww,window in SENSORS:
 for yy in (-5.5,5.5):
  retainer=rr(34,6,1,0,1.2,x,yy)
  for xx in (x-14,x+14):retainer=retainer.cut(cylinder(M3_CLEAR,3,xx,yy,-1))
  add(f'35_Sensor_Retainer_{label}_{yy}',retainer,(.18,.21,.25),note='Printable retainer;allow0.2mmfoam/fit adjustment;prototype')
  for xx in (x-14,x+14):
   screw=cylinder(M3,3,xx,yy,-1.8).union(cylinder(M3_HEAD,1.2,xx,yy,1.2))
   add(f'36_Retainer_Screw_{label}_{xx}_{yy}',screw,(.5,.52,.54),category='fastener',note='M3 x 3 low-head screw concept; D2.5 pilot; verify holding strength in printed base')

# Four separate soft pads away from sensor windows and screws.
for x in (-(L/2-24),L/2-24):
 for y in (-15,15):
  pad=rr(23,8,3,-8,8,x,y).intersect(cq.Workplane('YZ',origin=(0,0,-143)).circle(140).extrude(L/2+5,both=True)).cut(cq.Workplane('YZ',origin=(0,0,-144)).circle(140).extrude(L/2+5,both=True))
  add(f'07_Pad_{x}_{y}',pad,(.3,.3,.31),category='soft',note='1mm conformal padding concept')

# Open-flat two-piece smartwatch strap references. Buy compatible flexible straps.
for x in (-TX,TX):
 for sy,ll,cy in [(1,112,98),(-1,78,-81)]:
  band=rr(21.8,ll,4.5,2.1,2.8,x,cy+sy*BAND_SHIFT)
  eye=cq.Workplane('YZ',origin=(x-10.9,sy*LUG_AXIS,3.5)).circle(2.5).extrude(21.8)
  band=band.union(eye).cut(cq.Workplane('YZ',origin=(x-11.5,sy*LUG_AXIS,3.5)).circle(1).extrude(23))
  if sy==1:
   for yy in range(80,144,7):band=band.cut(cylinder(3,5,x,yy+BAND_SHIFT,1))
  add(f'08_Watch_Strap_{"Long" if sy==1 else "Short"}_{x}',band,(.04,.10,.18),category='soft',note='22mmnominalstrap;openflatfitreference;purchaseflexibleband;lengthnotcustomfitted')
  barrel=cq.Workplane('YZ',origin=(x-11,sy*LUG_AXIS,3.5)).circle(.9).extrude(22)
  tips=cq.Workplane('YZ',origin=(x-12.5,sy*LUG_AXIS,3.5)).circle(.5).extrude(25)
  add(f'46_Spring_Bar_{x}_{sy}',barrel.union(tips),(.65,.68,.70),category='fastener',note='22mmnominalspringbar;barrelD1.8;tipsD1.0;extended25assumed;buyandmeasure')
 buckle=rr(27,15,2,2.1,3,x,-125-BAND_SHIFT).cut(rr(22,10,1,1,6,x,-125-BAND_SHIFT))
 add(f'09_Watch_Buckle_{x}',buckle,(.4,.43,.47),category='hardware_placeholder',note='Purchasedbuckleframevisual;closuremechanismnotfullymodeled')
 keeper=box(25,5,6,x,-108-BAND_SHIFT,.5).cut(box(22.4,7,3.4,x,-108-BAND_SHIFT,1.8))
 add(f'47_Watch_Keeper_{x}',keeper,(.04,.10,.18),category='soft',note='Flexiblekeeperreference;purchasewithstrap')

# Holder opens outward, mounted on negativeY side of left strap.
holder=rr(107,72,5,0,24.5).cut(rr(102,67,2.5,2.5,25))
# Slots/loops on back capture20mmwebbing with2.4mm gap.
for yy in (-20,20):
 clip=box(28,5,7.6,0,yy,-6).cut(box(24,7,3.6,0,yy,-4.2))
 holder=holder.union(clip)
holder=holder.cut(box(10,16,20,51,0,8))
HOLDER_POS=(-TX,-STRAP_MID-3,-45);HOLDER_ROT=((1,0,0),90)
add('10_Power_Bank_Holder',holder,offset=HOLDER_POS,rot=HOLDER_ROT,note='Assumes100x65x20bank;cavity102x67;rearloops24mmclearwidthfor22mmband;bankassumed;holderseparateaccessoryinopenassembly' )
bank=rr(100,65,4,2.5,20)
add('11_Power_Bank_ASSUMED',bank,(.10,.11,.13),offset=HOLDER_POS,rot=HOLDER_ROT,category='hardware_placeholder',note='100x65x20 assumed bank,not a product model')
# Wide retaining elastic over open face and around holder.
ret=cq.Workplane('YZ',origin=(0,0,12)).rect(74,28).extrude(8,both=True).cut(cq.Workplane('YZ',origin=(0,0,12)).rect(72,26).extrude(9,both=True))
add('12_Power_Bank_Retaining_Band',ret,(.02,.07,.12),offset=HOLDER_POS,rot=HOLDER_ROT,category='soft',note='Elastic band;intentional contact with holder')

# User-defined mounting stack, allZ referenced from base flat interiorZ=0.
pi=rr(85,56,CONFIG['pi_corner_radius'],PI_BOTTOM,PI_T)
# Use the routed KiCad board's true outline and every drill. Re-extrude
# the exported substrate profile to the design's nominal stackup thickness.
source_pcb=cq.importers.importStep(str(ROOT/'board_assets'/'SmartTrack_R6_Centered.step'))
profile=source_pcb.faces('<Z').val()
r6_solid=cq.Solid.extrudeLinear(profile.outerWire(),profile.innerWires(),cq.Vector(0,0,PCB_T))
pcb=cq.Workplane('XY',origin=(0,0,PCB_BOTTOM)).newObject([r6_solid.translate((0,0,PCB_BOTTOM))])
r6_circles=[e for e in pcb.faces('>Z').wires().edges().vals() if e.geomType()=='CIRCLE' and abs(e.radius()-M3_CLEAR/2)<1e-7]
r6_holes=sorted((round(e.arcCenter().x,6),round(e.arcCenter().y,6)) for e in r6_circles)
assert r6_holes==sorted((x,y) for x in PI_X for y in MOUNT_Y)
assert len(profile.innerWires())==30
for x in PI_X:
 for y in MOUNT_Y:
  pi=pi.cut(cylinder(PI_DRILL,3,x,y,PI_BOTTOM-.5))
  # Metal spacer geometry is unthreaded representation, not a printable fastener.
  lower=cq.Workplane('XY',origin=(x,y,0)).polygon(6,5.7735).extrude(LOWER)
  lower=lower.cut(cylinder(M3_PILOT,9,x,y,-1)).cut(cylinder(PI_M2P5_PILOT,6.1,x,y,LOWER-6))
  spacer_height=UPPER
  spacer_top=PI_TOP+spacer_height
  upper=cq.Workplane('XY',origin=(x,y,PI_TOP)).polygon(6,5.7735).extrude(spacer_height)
  upper=upper.union(cylinder(2.4,3.5,x,y,PI_TOP-3.5)).cut(cylinder(M3_PILOT,6.1,x,y,spacer_top-6))
  add(f'37_Pi_Lower_Standoff_{x}_{y}',lower,(.64,.56,.32),category='fastener',note='25 mm mixed-thread standoff, M3 female at base and M2.5 female at Pi; threads represented by pilots')
  add(f'38_Pi_Upper_Standoff_{x}_{y}',upper,(.64,.56,.32),category='fastener',note=f'{spacer_height:g} mm mixed-thread standoff, M2.5 male at Pi and M3 female at top; stud 3.5 mm')
  lower_screw=cylinder(M3,8,x,y,-3.5).union(cylinder(M3_HEAD,1.2,x,y,-4.7))

  upper_screw=cylinder(M3,5,x,y,PCB_TOP-5).union(cylinder(M3_HEAD,1.7,x,y,PCB_TOP))
  add(f'39_Base_Stack_Screw_{x}_{y}',lower_screw,(.5,.52,.54),category='fastener',note='M3 x 8 into lower standoff; low head D5.5 x 1.2; check seating')
  add(f'40_Upper_PCB_Screw_{x}_{y}',upper_screw,(.5,.52,.54),category='fastener',note='M3 x 5 into straight upper standoff; check head and thread depth')
add('13_Pi3B_Plus_PCB_NOMINAL',pi,(.05,.43,.22),category='hardware_placeholder',note='85 x 56, R3 board corners; 4 x D2.75 holes, 58 x 49 pitch; 1.6 thickness assumed')
for port in PI_PORTS:
 xmin,xmax,ymin,ymax=port['body']
 connector=box(xmax-xmin,ymax-ymin,port['height'],(xmin+xmax)/2,(ymin+ymax)/2,PI_TOP)
 if port['name']=='AV':
  nose=cq.Workplane('XZ',origin=(port['center'],-28,PI_TOP+3)).circle(3).extrude(2.5)
  connector=connector.union(nose)
 add('14_Pi_Port_'+port['name'],connector,(.65,.67,.69),category='hardware_placeholder',
     note='Socket envelope from Raspberry Pi board outline and case drawings')
add('15_GPIO_Envelope',box(51,5,8.5,-12,24,PI_TOP),(.10,.10,.10),category='hardware_placeholder')
add('16_Pi_CPU_Envelope',box(14,14,2,-8,-2,PI_TOP),(.22,.23,.24),category='hardware_placeholder')
add('18_SmartTrack_R6_Carrier',pcb,(.07,.32,.46),category='hardware_placeholder',note='R6 routed KiCad board; 85 x 56 x 1.6; centered X/Y; four D3.4 holes on the Pi axes')
r6_connectors=[]
for socket in CONFIG['upper_pcb_connectors']:
 name='19_R6_Connector_'+socket['ref']
 sx,sy=socket['size']; px,py=socket['center_xy']
 add(name,box(sx,sy,socket['height'],px,py,PCB_TOP),(.12,.16,.18),
     category='hardware_placeholder',note='KiCad courtyard; connector height estimated')
 r6_connectors.append(name)
modules=[
 ('20_R6_MPU6050_Envelope',15.6,20,2.9,6.89),
 ('21_R6_GPS_Envelope',13.5,15.73,25.523,11.71),
]
for name,sx,sy,px,py in modules:
 add(name,box(sx,sy,4.6,px,py,PCB_TOP+8.5),(.08,.30,.40),
     category='hardware_placeholder',note='R6 drawing footprint; socket and module heights estimated')
# Heart-rate board now retained below the top opening, rather than in the bottom base.
add('23_MAX30102_User_Footprint',box(20.35,14.37,1.6,HRX,HRY,H-2.2),(.05,.26,.55),category='hardware_placeholder',note='Topmounted;1.6boardand3.0activecomponentheightassumed;actualoffsetunknown')
add('24_Optical_Sensor_Envelope',rr(7,7,.7,H-.6,3.0,HRX,HRY),(.04,.04,.05),category='hardware_placeholder',note='Assumedcentered7x7activearea;topabout0.1belowcoverface')
# Removable underside trays, leaving0.2mm gap to cover underside.
antenna=box(18.85,5.8,3,ANTX,ANTY,H-.5)
add('42_GPS_Antenna_User_Footprint',antenna,(.12,.13,.15),category='hardware_placeholder',note='User18.85x5.80plan;3.0heightASSUMED;placementconnectionnotverified')
for kind,mounts,earbottom,length in [('HR',HR_MOUNTS,H-3.8,8),('ANT',ANT_MOUNTS,H-2.1,6)]:
 for x,y in mounts:
  screw=cylinder(M3,length,x,y,H+2.5-length).union(cylinder(M3_HEAD,1.7,x,y,H+2.5))
  nut=cq.Workplane('XY',origin=(x,y,earbottom-1.8)).polygon(6,6.3509).extrude(1.8).cut(cylinder(M3_PILOT,3,x,y,earbottom-2.3))
  add(f'44_Top_Tray_Screw_{kind}_{x}_{y}',screw,(.5,.52,.54),category='fastener',note=f'M3 x {length} nominal;checkhead/threadengagement')
  add(f'45_Top_Tray_Nut_{kind}_{x}_{y}',nut,(.5,.52,.54),category='fastener',note='M3 nut, unthreaded representation')
# Button and LED caps in the side openings, separate parts.
button=cq.Workplane('XZ',origin=(-7,W/2-2.5,10+PORT_LIFT)).circle(3.8).extrude(-3)
add('27_Button_Cap',button,(.05,.05,.06),note='Cap only,not the electrical switch')
led=cq.Workplane('XZ',origin=(5,W/2-2.5,10+PORT_LIFT)).circle(1.5).extrude(-3)
add('28_LED_Lens',led,(.05,.9,.15),note='Lens only')
# Simplified screws do not include threads. M3 shank inside D2.5 pilots is intentional tapping engagement.
for x in (-PX,PX):
 for y in (-PY,PY):
  screw=cylinder(M3,6,x,y,H-3.5).union(cylinder(5.5,1.7,x,y,H+2.5)).cut(box(3.8,.8,.9,x,y,H+3.4))
  add(f'29_Lid_Screw_{x}_{y}',screw,(.5,.52,.54),category='fastener',note='M3 nominal,6mmunderhead,unthreaded representation')
  # Bottom face follows curved base; estimate local surfacez for screwhead seating.
  zz=-4.0
  screw=cylinder(M3,8,x,y,zz).union(cylinder(5.5,1.7,x,y,zz-1.7)).cut(box(3.8,.8,.9,x,y,zz-1.8))
  add(f'30_Base_Screw_{x}_{y}',screw,(.5,.52,.54),category='fastener',note='M3x8visual;headseatZ-4,counterbore6.2;verifyactualhardware')

# Routed external power cable, approximate routing and plug envelopes.
plug_tail=POWER_FACE-POWER_BODY_LENGTH
points=[cq.Vector(POWER_X,plug_tail,POWER_Z),cq.Vector(POWER_X,plug_tail-14,POWER_Z),
        cq.Vector(POWER_X,-W/2-27,10),cq.Vector(-12,-W/2-32,-22),
        cq.Vector(HOLDER_POS[0]+53,HOLDER_POS[1]-12,-45)]
path=cq.Workplane().newObject([cq.Wire.assembleEdges([cq.Edge.makeSpline(points)])])
cable=cq.Workplane(cq.Plane(origin=points[0],normal=(points[1]-points[0]).normalized())).circle(1.4).sweep(path,isFrenet=True)
add('31_Power_Cable_CONCEPT',cable,(.025,.025,.03),category='soft',note='2.8mm diameter;route and bend radius illustrative')
add('32_Enclosure_Power_Plug',box(12,POWER_BODY_LENGTH,8,POWER_X,(POWER_FACE+plug_tail)/2,POWER_Z-4),(.04,.04,.05),category='hardware_placeholder',note='Example straight Micro-USB plug body routed directly to the Pi')
add('33_Bank_Power_Plug',box(7,9,6,HOLDER_POS[0]+52,HOLDER_POS[1]-12,-48),(.04,.04,.05),category='hardware_placeholder')
# Verify the planar footprint against the supplied drawing.
outline=pi.faces('>Z').wires().edges().vals()
arcs=[edge for edge in outline if edge.geomType()=='CIRCLE']
corners=[edge for edge in arcs if abs(edge.radius()-CONFIG['pi_corner_radius'])<1e-7]
holes=[edge for edge in arcs if abs(edge.radius()-PI_DRILL/2)<1e-7]
assert len(corners)==len(holes)==4
hole_centers=sorted((round(e.arcCenter().x,5),round(e.arcCenter().y,5)) for e in holes)
assert hole_centers==sorted((x,y) for x in PI_X for y in MOUNT_Y)
assert sorted(PI_X)==[-39,19] and sorted(MOUNT_Y)==[-24.5,24.5]
assert PI_DRILL==2.75 and CONFIG['pi_corner_radius']==3
# Export parts locally in their own modeled coordinates. Placement applied only in assembly.
report={};assembly=cq.Assembly(name='SmartTrack_Complete_Concept')
for item in items:
 name=item['name'];shape=parts[name]
 assert shape.val().isValid()
 cq.exporters.export(shape,str(ROOT/'STEP'/f'{name}.step'))
 cq.exporters.export(shape,str(ROOT/'REFERENCE_STL'/f'{name}.stl'),tolerance=.1,angularTolerance=.15)
 cq.exporters.export(shape,str(ROOT/'BREP'/f'{name}.brep'))
 loc=cq.Location(cq.Vector(*item['offset']))
 if item['rotation']:loc=cq.Location(cq.Vector(*item['offset']),cq.Vector(*item['rotation'][0]),item['rotation'][1])
 assembly.add(shape,name=name,loc=loc,color=cq.Color(*item['color']))
 imported=cq.importers.importStep(str(ROOT/'STEP'/f'{name}.step'))
 assert imported.val().isValid(),name
 report[name]={'valid':True,'solids':len(shape.solids().vals()),'volume_mm3':sum(s.Volume() for s in shape.solids().vals())}
assembly.export(str(ROOT/'SmartTrack_Complete_Assembly.step'))
# Exploded version moves removable layers for inspection, webbing/holder retained in location.
exploded=cq.Assembly(name='SmartTrack_Exploded')
for item in items:
 off=list(item['offset']);n=item['name']
 if n.startswith(('02_','03_','04_','05_','29_','23_','24_','41_','42_','43_','44_','45_')):off[2]+=125
 if n.startswith(('18_','19_','20_','21_','22_','40_','48_','49_')):off[2]+=115
 if n.startswith(('13_','14_','15_','16_','17_','38_')):off[2]+=94
 if n.startswith(('06_','07_','25_','26_','30_','35_','36_','37_','39_')):off[2]-=35
 loc=cq.Location(cq.Vector(*off)) if not item['rotation'] else cq.Location(cq.Vector(*off),cq.Vector(*item['rotation'][0]),item['rotation'][1])
 exploded.add(parts[n],name=n,loc=loc,color=cq.Color(*item['color']))
exploded.export(str(ROOT/'SmartTrack_Exploded_Assembly.step'))
# Rigid envelope checks only; contacts/fastener engagement are intentional.
checks=[]
for a,b in [('01_Main_Housing','02_Top_Cover'),('01_Main_Housing','06_Curved_Sensor_Base'),('01_Main_Housing','13_Pi3B_Plus_PCB_NOMINAL'),('18_SmartTrack_R6_Carrier','15_GPIO_Envelope'),('01_Main_Housing','18_SmartTrack_R6_Carrier'),('02_Top_Cover','23_MAX30102_User_Footprint'),('02_Top_Cover','42_GPS_Antenna_User_Footprint'),*[('18_SmartTrack_R6_Carrier','14_Pi_Port_'+port['name']) for port in PI_PORTS]]:
 v=sum(s.Volume() for s in parts[a].intersect(parts[b]).solids().vals());checks.append({'a':a,'b':b,'overlap_mm3':v,'pass':v<1e-5})
clearance_pairs=[
 (name,other)
 for name in (r6_connectors+[module[0] for module in modules])
 for other in ('01_Main_Housing','02_Top_Cover','23_MAX30102_User_Footprint','42_GPS_Antenna_User_Footprint')
]
for x in PI_X:
 for y in MOUNT_Y:
  clearance_pairs.extend([
   ('06_Curved_Sensor_Base',f'39_Base_Stack_Screw_{x}_{y}'),
   ('18_SmartTrack_R6_Carrier',f'40_Upper_PCB_Screw_{x}_{y}'),
   ('13_Pi3B_Plus_PCB_NOMINAL',f'38_Pi_Upper_Standoff_{x}_{y}'),
  ])
for label,x,ll,ww,window in SENSORS:
 for yy in (-5.5,5.5):
  for xx in (x-14,x+14):
   clearance_pairs.append((f'35_Sensor_Retainer_{label}_{yy}',f'36_Retainer_Screw_{label}_{xx}_{yy}'))
for a,b in clearance_pairs:
 overlap=sum(s.Volume() for s in parts[a].intersect(parts[b]).solids().vals())
 checks.append({'a':a,'b':b,'overlap_mm3':overlap,'pass':overlap<1e-5})
for name,shape in parts.items():
 if '_Screw_' in name:
  assert any(edge.geomType()=='CIRCLE' and abs(edge.radius()-M3/2)<1e-7
             for edge in shape.edges().vals()), (name,'missing nominal M3 shank')
# Check the straight approach to each socket, including 1 mm of margin
# on each side of the nominal plug cross section.
path_reports=[]; seated=[]
keepouts=ROOT/'CABLE_CLEARANCE'; keepouts.mkdir(exist_ok=True)
fixed=[n for n in parts if n.startswith(('01_','02_','06_','13_','14_','15_','18_','27_','28_','37_','38_','48_'))]
for port in PI_PORTS:
 front=port['side']=='front'
 outer=-W/2 if front else L/2
 face=port['face']; outside=outer+(-12 if front else 12)
 w,h=port['plug_width'],port['plug_height']
 c=port['center']
 for level,z in enumerate(port['plug_levels'],1):
  name=f"{port['name']}_{level}"
  center_z=PI_TOP+z
  travel=abs(outside-face); mid=(outside+face)/2
  if front:
   sweep=box(w+2,travel,h+2,c,mid,center_z-h/2-1)
   nominal=box(w,travel,h,c,mid,center_z-h/2)
  else:
   sweep=box(travel,w+2,h+2,mid,c,center_z-h/2-1)
   nominal=box(travel,w,h,mid,c,center_z-h/2)
  blockers=[n for n in fixed if n!='14_Pi_Port_'+port['name'] and parts[n].intersect(sweep).val().Volume()>1e-6]
  assert not blockers,(name,blockers)
  assert all(nominal.intersect(other).val().Volume()<1e-6 for other in seated),name
  seated.append(nominal)
  cq.exporters.export(sweep,str(keepouts/f'{name}_insertion.step'))
  path_reports.append(dict(port=name,side=port['side'],socket_center_z_mm=round(center_z,2),
                           socket_recess_mm=round(abs(outer-face),2),
                           plug_body_limit_mm=[w,h],extra_clearance_each_side_mm=1,blocked_by=blockers))
# Sample each bore, its entry chamfer, and the retained boss material.
housing_holes=[]
for x in (-PX,PX):
 for y in (-PY,PY):
  for side,face_z,depth,direction in (('bottom',0,BOTTOM_BOSS,1),('top',H,TOP_BOSS,-1)):
   def probe(diameter,first,last):
    z=min(face_z+direction*first,face_z+direction*last)
    return housing.intersect(cylinder(diameter,last-first,x,y,z)).val().Volume()
   bore_open=probe(M3_PILOT-.02,-.05,depth+.4)<1e-7
   chamfer_open=probe(ENTRY_D-.2,.01,.04)<1e-7
   rim_present=probe(M3_PILOT+.2,depth/2,depth/2+.1)>1e-4
   result={'side':side,'center_xy_mm':[x,y],'boss_depth_mm':depth,
           'through_pilot_open':bore_open,'entry_chamfer_open':chamfer_open,
           'pilot_wall_present':rim_present}
   housing_holes.append(result)
   assert bore_open and chamfer_open and rim_present,result
assert len(housing_holes)==CONFIG['housing_through_pilots']
for name,expected,bottom in [
 ('01_Main_Housing',(L,CONFIG['lug_overall_width_y'],H),0),
 ('02_Top_Cover',(L,W,2.5),H),
 ('06_Curved_Sensor_Base',(L,W,7),-7),
 ('13_Pi3B_Plus_PCB_NOMINAL',(85,56,PI_T),CONFIG['pi_bottom']),
 ('18_SmartTrack_R6_Carrier',(CONFIG['upper_pcb_length'],CONFIG['upper_pcb_width'],PCB_T),CONFIG['upper_pcb_bottom']),
]:
 bounds=cq.importers.importStep(str(ROOT/'STEP'/f'{name}.step')).val().BoundingBox()
 assert all(abs(actual-size)<1e-5 for actual,size in zip((bounds.xlen,bounds.ylen,bounds.zlen),expected)), (name,bounds,expected)
 assert max(abs(bounds.center.x),abs(bounds.center.y))<1e-5,(name,bounds.center)
 assert abs(bounds.zmin-bottom)<1e-5,(name,bounds.zmin,bottom)
assert all(q['pass'] for q in checks), [q for q in checks if not q['pass']]
for n in parts:
 if n.startswith('37_Pi_Lower_Standoff'):
  overlap=parts['01_Main_Housing'].intersect(parts[n]).val().Volume()
  checks.append({'a':'01_Main_Housing','b':n,'overlap_mm3':overlap,'pass':overlap<.001})
  assert overlap<.001,(n,overlap)
if L>100: assert next(q['pass'] for q in checks if q['b']=='13_Pi3B_Plus_PCB_NOMINAL')
(ROOT/'parts_manifest.json').write_text(json.dumps(items,indent=2))
(ROOT/'validation.json').write_text(json.dumps({'parts':report,'selected_checks':checks,'housing_hole_checks':housing_holes,'lid_accent_count':len(removed_lid.solids().vals()),'side_accent_count':len(removed_housing.solids().vals()),'pi_footprint':{'corner_arcs':len(corners),'hole_centers_xy':hole_centers},'r6_footprint':{'hole_centers_xy':r6_holes,'holes_total':len(profile.innerWires()),'center_xy':[0,0]},'cable_insertion_paths':path_reports,'full_fit_verified':False,'configuration':CONFIG,'nominal_pi_board_clear':all(c['pass'] for c in checks if c['b']=='13_Pi3B_Plus_PCB_NOMINAL')},indent=2))
cq.exporters.exportDXF(lid.faces('<Z').wires(),str(ROOT/'Top_Cover_Nominal_Cutouts.dxf'))
cq.exporters.exportDXF(pcb.faces('<Z').wires(),str(ROOT/'Upper_PCB_Mechanical_Outline.dxf'))
print(CONFIG['name'],':',len(items),'components; checks:',[(c['b'],round(c['overlap_mm3'],3)) for c in checks])
