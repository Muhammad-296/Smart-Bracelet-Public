from pathlib import Path
import json
from io import BytesIO
from reportlab.graphics import renderPDF
from svglib.svglib import svg2rlg
import cadquery as cq
from PIL import Image
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A3,landscape
from reportlab.lib.colors import HexColor,Color,white
from reportlab.pdfbase import pdfmetrics
from reportlab.lib.utils import ImageReader
ROOT=Path(__file__).resolve().parent;ASSET=ROOT/'drawing_assets'
PW,PH=landscape(A3);BLUE=HexColor('#24358F');PURPLE=HexColor('#6833B5');GRID=HexColor('#E0E9F9');GRAY=HexColor('#505A75')
c=canvas.Canvas(str(ROOT/'Enclosure_v20_Dimensions.pdf'),pagesize=(PW,PH));c.setTitle('Discovery LAB - SmartTrack v20 centered Pi and KiCad R6 carrier')
def text(x,y,s,size=10,bold=False,color=BLUE):
 c.setFillColor(color);c.setFont('Helvetica-Bold' if bold else 'Helvetica',size);c.drawString(x,y,s)
def center(x,y,s,size=10,bold=False,color=BLUE):
 c.setFillColor(color);c.setFont('Helvetica-Bold' if bold else 'Helvetica',size);c.drawCentredString(x,y,s)
def line(x1,y1,x2,y2,col=BLUE,width=.6):c.setStrokeColor(col);c.setLineWidth(width);c.line(x1,y1,x2,y2)
def gradient(x,y,w,h):
 colors=[(.408,.20,.71),(.141,.208,.561),(.031,.647,.91)]
 for i in range(200):
  t=i/199*2;j=min(int(t),1);u=t-j;c.setFillColor(Color(*[colors[j][k]*(1-u)+colors[j+1][k]*u for k in range(3)]));c.rect(x+i*w/200,y,w/200+.1,h,fill=1,stroke=0)
def header(title,sub):
 c.setFillColor(white);c.rect(0,0,PW,PH,fill=1,stroke=0)
 for x in range(0,int(PW),30):line(x,0,x,PH,GRID,.4)
 for y in range(0,int(PH),30):line(0,y,PW,y,GRID,.4)
 c.setFillColor(white);c.roundRect(30,PH-105,PW-60,90,5,fill=1,stroke=0)
 c.drawImage(str(ASSET/'Discovery_LAB_Logo.png'),36,PH-92,width=190,height=70.1)
 gradient(250,PH-28,74,3);text(250,PH-59,title,23,True);text(250,PH-80,sub,9,color=GRAY)
def footer(page):
 gradient(0,0,PW,74);text(35,49,'DISCOVERY LAB | from VISION to REALITY',9,True,white)
 text(35,31,'CONCEPT DIMENSIONS - actual hardware, fastening and forearm fit require validation.',8,color=white)
 text(PW-370,49,'DL-ST-CUST-005 | REV 20 | 26 NOV 2026',8,True,white)
 text(PW-370,31,f'UNITS: mm | NTS | A3 LANDSCAPE | SHEET {page} OF 4',8,color=white)
def arrow(x,y,dx,dy):
 p=c.beginPath();p.moveTo(x,y);p.lineTo(x+dx*6-dy*2,y+dy*6+dx*2);p.lineTo(x+dx*6+dy*2,y+dy*6-dx*2);p.close();c.setFillColor(BLUE);c.drawPath(p,fill=1,stroke=0)
def dh(x1,x2,y,edge,label):
 line(x1,edge,x1,y-5);line(x2,edge,x2,y-5);line(x1,y,x2,y);arrow(x1,y,1,0);arrow(x2,y,-1,0)
 tw=pdfmetrics.stringWidth(label,'Helvetica',10);c.setFillColor(white);c.rect((x1+x2-tw)/2-4,y-5,tw+8,14,fill=1,stroke=0);center((x1+x2)/2,y-3,label)
def dv(x,y1,y2,edge,label):
 line(edge,y1,x+5,y1);line(edge,y2,x+5,y2);line(x,y1,x,y2);arrow(x,y1,0,1);arrow(x,y2,0,-1)
 c.saveState();c.translate(x-8,(y1+y2)/2);c.rotate(90);tw=pdfmetrics.stringWidth(label,'Helvetica',10);c.setFillColor(white);c.rect(-tw/2-3,-5,tw+6,14,fill=1,stroke=0);center(0,-3,label);c.restoreState()

header('SmartTrack | Centered Pi and R6 carrier','140 x 100 x 80 mm frame | Pi 3B+ and actual KiCad R6 carrier share X=0, Y=0')
im=Image.open(ROOT/'Assembly_Preview.png').convert('RGB');im=im.crop((0,int(im.height*.16),im.width,int(im.height*.91)))
sc=min((PW-80)/im.width,540/im.height);w=im.width*sc;h=im.height*sc;c.drawImage(ImageReader(im),(PW-w)/2,180,w,h)
center(PW*.27,PH-125,'OPEN-BAND ASSEMBLY',11,True,PURPLE);center(PW*.74,PH-125,'CENTERED STACK (EXPLODED)',11,True,PURPLE)
text(40,150,'Main frame 140 x 100 x 80 | Clear internal height 80 | Upper PCB top Z53.2 | Bare-board gap to cover 26.8',11,True)
text(40,128,'Each overall dimension is 30 mm larger than v12, an increase of 15 mm per side. Width across the strap lugs is 118 mm.',9,color=GRAY)
text(40,106,'Front and right openings give straight cable access to the recessed Pi 3B+ sockets. See sheet 4 for limits.',9,color=GRAY)
footer(1);c.showPage()

header('Principal part dimensions','Orthographic CAD views | All values mm | Nominal dimensions | Views not to scale')
c.setFillColor(white);c.roundRect(30,100,PW-60,PH-214,5,fill=1,stroke=0)
parts=[('01_Main_Housing','MAIN HOUSING',140,118,'Body 140 x 100 x 80 | Wall 2.5 | R10 | Clear inside height 80','8x M3 x 0.5 TAP AFTER PRINT | D2.5 THRU | D3.5 entry x 0.5 deep'),
('02_Top_Cover','TOP COVER',140,100,'HR opening 20.35 x 14.37 | Antenna opening 18.85 x 5.80','Thickness 2.5 | 4 M3 clearance holes D3.4 | No sensor mounting holes'),
('06_Curved_Sensor_Base','BASE PLATE | SPARE SENSOR RECESS',140,100,'R140 underside | 3 center before pocket | TEMP pocket 2 deep','TEMP pocket 22.1 x 14.2 | M3 retainer pilots D2.5 | M3 standoff clearance D3.4'),
('10_Power_Bank_Holder','POWER-BANK HOLDER',107,72,'Cavity 102 x 67 | Floor 2.5 | Body 24.5 | With loops 30.5','Assumed bank 100 x 65 x 20 | Rear strap passages 24 x 3.6')]
for i,(name,title,ll,ww,n1,n2) in enumerate(parts):
 x=40+i%2*PW/2;y=430 if i<2 else 105;cw=PW/2-70;text(x,y+285,title,12,True,PURPLE)
 shape=cq.importers.importStep(str(ROOT/'STEP'/(name+'.step'))).val()
 svg=cq.exporters.getSVG(shape,opts={'width':ll*4,'height':ww*4,'projectionDir':(0,0,1),
    'marginLeft':0,'marginTop':0,'showAxes':False,'showHidden':False,'strokeWidth':.3,'strokeColor':(36,53,143)})
 drawing=svg2rlg(BytesIO(svg.encode('utf-8')))
 left,bottom,right,top=drawing.getBounds()
 sc=min((cw-90)/(right-left),180/(top-bottom))
 w,h=(right-left)*sc,(top-bottom)*sc
 ix=x+70+(cw-90-w)/2;iy=y+80+(180-h)/2
 drawing.scale(sc,sc);renderPDF.draw(drawing,c,ix-left*sc,iy-bottom*sc);dh(ix,ix+w,iy-20,iy,f'{ll:g}');dv(ix-23,iy,iy+h,ix,f'{ww:g}');text(x,y+25,n1,8.2);text(x,y+9,n2,8,color=GRAY)
text(40,426,'Housing holes X = +/-62, Y = +/-44. Side bands 92 x 5 x 0.35 deep, centered at Z51.',8,color=GRAY)
text(40+PW/2,426,'Lid accents 1.8 wide x 0.4 deep. Two 98 long and two 52 long.',8,color=GRAY)
line(PW/2,110,PW/2,PH-110,GRID);line(40,420,PW-40,420,GRID);footer(2);c.showPage()

header('Centered Pi and R6 mounting stack','Pi and R6 carrier share a 58 x 49 mounting pattern and the enclosure centerlines')
c.setFillColor(white);c.roundRect(30,100,PW-60,PH-214,5,fill=1,stroke=0)
OX,OY,SX,SZ=330,220,4,5
def slab(x,length,z,height,color):
 c.setFillColor(HexColor(color));c.rect(OX+(x-length/2)*SX,OY+z*SZ,length*SX,height*SZ,fill=1,stroke=0)
for zz in (0,25,26.6,51.6,53.2,80):line(50,OY+zz*SZ,610,OY+zz*SZ,GRID,.5)
slab(0,140,-3,3,'#4F5966');slab(0,140,80,2.5,'#DDE3EB')
for xx in (-39,19):slab(xx,5,0,25,'#C9AD5D')
for xx in (-39,19):slab(xx,5,26.6,25,'#C9AD5D')
slab(0,85,25,1.6,'#16844C');slab(0,85,51.6,1.6,'#25749A')
slab(9.5,3.55,53.2,8.5,'#33454B');slab(30.248,3.55,53.2,8.5,'#33454B')
slab(2.9,15.6,61.7,4.6,'#394EBA');slab(25.523,13.5,61.7,4.6,'#B1B8C7')
c.setDash(5,3);line(OX,OY-22,OX,OY+82.5*SZ,GRAY,.65);c.setDash()
center(OX,OY+84*SZ,'X = 0',8)
dv(640,OY,OY+80*SZ,610,'80 CLEAR')
text(75,OY-53,'Base inner face is Z0. Diagram excludes screw details and does not depict exact connector geometry.',8,color=GRAY)
rows=[('Base inner face','Z 0'),('Lower standoffs','25 mm | M3 base / M2.5 Pi'),('Pi board','Z 25 to 26.6'),('Upper supports','Four straight 25 mm standoffs'),('Upper PCB','Z 51.6 to 53.2'),('Cover underside','Z 80'),('Bare board to cover','26.8 mm')]
text(690,680,'VERTICAL DIMENSIONS',12,True,PURPLE)
for i,(a,b) in enumerate(rows):text(690,652-i*23,a,9);text(930,652-i*23,b,9,True)
text(690,466,'SHARED CENTER IN PLAN VIEW',12,True,PURPLE)
px,py,s=810,390,1.10
c.setStrokeColor(BLUE);c.setFillColor(white)
c.roundRect(px-70*s,py-50*s,140*s,100*s,10*s,stroke=1,fill=1)
c.setFillColor(HexColor('#DDEEF0'));c.setStrokeColor(HexColor('#007C80'))
c.roundRect(px-42.5*s,py-28*s,85*s,56*s,3*s,stroke=1,fill=1)
for xx in (-39,19):
 for yy in (-24.5,24.5):
  c.setStrokeColor(PURPLE);c.circle(px+xx*s,py+yy*s,1.7*s,stroke=1,fill=0)
c.setDash(4,2)
line(px-77*s,py,px+77*s,py,GRAY,.55)
line(px,py-52*s,px,py+52*s,GRAY,.55)
c.setDash()
text(px+78*s,py-3,'+X',8)
text(px+5,py+49*s,'+Y',8)
text(925,421,'Both board outlines 85 x 56',9,True)
text(925,401,'Common X=0, Y=0',9)
text(925,381,'25 mm nominal left/right gap',9)
text(925,361,'19.5 mm nominal front/rear gap',9)
text(925,341,'Gaps from board edges to inner walls',8,color=GRAY)
text(690,310,'BOARD OUTLINES AND MOUNTING HOLES',11,True,PURPLE)
text(690,286,'R6 outline and drills imported from the KiCad mechanical export.',8.5)
text(690,266,'Pi holes 4 x D2.75 +/-0.05 at X = -39,+19; Y = +/-24.5.',8.5)
text(690,246,'R6 holes 4 x D3.4 at the same X and Y axes.',8.5)
text(690,228,'M3 x 5 secures R6 directly to the four upper standoffs.',8.5)
text(690,210,'Upper standoffs have M2.5 studs and M3 top threads.',8.5)
text(690,192,'Connector and module heights are clearance estimates.',8.5)
text(690,171,'Housing: four M3 x 0.5 tapped holes per mating face.',8.5)
text(40,132,'The front window serves Micro-USB power, HDMI and A/V. The right window serves four USB-A ports and Ethernet.',9,True)
text(40,111,'Top openings at HR(-27,-15) and antenna(+27,-15). Exact nominal sizes; alternate cover adds 0.3 mm per side.',9,color=GRAY)
footer(3);c.showPage()

header('Pi 3B+ cable openings','Dimensions in mm | X and Y from the board midpoint | Z from the inside base')
cfg=json.loads((ROOT/'dimensions.json').read_text())
ports=cfg['pi_ports']
teal=HexColor('#05878D')
frost=HexColor('#DBF1F3')
def window_diagram(x0,y0,side,width,window,selected):
 scale=3.2
 centerline=x0+width*scale/2
 c.setFillColor(white);c.setStrokeColor(BLUE);c.setLineWidth(.8)
 c.roundRect(x0,y0,width*scale,80*scale,8,stroke=1,fill=1)
 x=centerline+(window['center']-window['width']/2)*scale
 y=y0+(window['z']-window['height']/2)*scale
 c.setFillColor(frost);c.setStrokeColor(teal)
 c.roundRect(x,y,window['width']*scale,window['height']*scale,window['radius']*scale,fill=1,stroke=1)
 for port in selected:
  for level in port['plug_levels']:
   xx=centerline+port['center']*scale
   yy=y0+(26.6+level)*scale
   w=port['plug_width']*scale;h=port['plug_height']*scale
   c.setStrokeColor(PURPLE);c.setLineWidth(.6)
   c.rect(xx-w/2,yy-h/2,w,h,stroke=1,fill=0)
   line(xx-2,yy,xx+2,yy,PURPLE);line(xx,yy-2,xx,yy+2,PURPLE)
 dh(x,x+window['width']*scale,y-19,y,f"{window['width']:g}")
 dv(x-19,y,y+window['height']*scale,x,f"{window['height']:g}")
 c.setFillColor(BLUE)
 text(x0,y0+279,side,12,True,PURPLE)

window_diagram(61,395,'FRONT (-Y)  |  POWER, HDMI AND A/V',140,cfg['front_port_window'],ports[:3])
window_diagram(687,395,'RIGHT END (+X)  |  ETHERNET AND USB-A',100,cfg['right_port_window'],ports[3:])
text(61,376,'65 x 26, R4 | Center X=-10.5, Z=29.5',10,True)
text(687,376,'64 x 34, R4 | Center Y=+0.5, Z=32',10,True)
text(61,355,'Purple rectangles show the assumed plug bodies at each socket.',9,color=GRAY)
text(687,355,'Button, LED and vent row are on the opposite (+Y) wall.',9,color=GRAY)
headings=('Socket','Along wall','Socket Z','Face recess','Plug body limit')
columns=(61,312,478,635,788)
for x,label in zip(columns,headings):text(x,324,label,10,True,PURPLE)
rows=[
 ('Micro-USB power','X -31.9','28.3','21.4','14 x 10'),
 ('HDMI Type A','X -10.5','29.85','20.5','24 x 14'),
 ('3.5 mm A/V','X +11.0','29.6','19.5','14 x 14'),
 ('RJ45 Ethernet','Y -17.75','33.1','25.5','19 x 17 incl. boot/latch'),
 ('USB-A (four sockets)','Y +1 and +19','31.6 and 39.6','25.5','16 x 7.5 per plug'),
]
for i,row in enumerate(rows):
 y=300-24*i
 line(61,y-7,1115,y-7,GRID,.6)
 for x,value in zip(columns,row):text(x,y,value,9)
text(61,166,'Straight plug paths were checked in CAD with 1 mm extra clearance per cross-section side.',9,True)
text(61,145,'Socket heights are estimated. Check actual overmolds, insertion reach and RJ45 latch access before the full print.',9,color=GRAY)
text(61,122,'References: Raspberry Pi 3B+ board PDF/DXF (RP-008337-DS / RP-008336-DS) and case drawing (RP-008160-DS).',8.5,color=GRAY)
footer(4);c.save();print('Created four v20 drawing sheets')

