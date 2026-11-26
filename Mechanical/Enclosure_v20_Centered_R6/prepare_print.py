"""Prepare v2 rigid parts as mm STL files on Z=0; validate exported triangle meshes."""
from pathlib import Path
import struct,json,collections,math
import cadquery as cq
ROOT=Path(__file__).resolve().parent
SRC=ROOT/'STEP'
for folder in ('RIGID_PARTS','OPTIONAL_PARTS','PLATE_LAYOUTS'): (ROOT/folder).mkdir(exist_ok=True)
manifest=[];objects={}
def inspect(path,normalize=False):
 raw=path.read_bytes();n=struct.unpack_from('<I',raw,80)[0]
 assert len(raw)==84+n*50
 tris=[list(struct.unpack_from('<12fH',raw,84+50*i)[3:12]) for i in range(n)]
 points=[tuple(t[j:j+3]) for t in tris for j in (0,3,6)]
 lo=[min(v[a] for v in points) for a in range(3)];hi=[max(v[a] for v in points) for a in range(3)]
 if normalize:
  offset=[(lo[0]+hi[0])/2,(lo[1]+hi[1])/2,lo[2]]
  tris=[[t[j]-offset[j%3] for j in range(9)] for t in tris]
  write_mesh(path,tris)
  return inspect(path)
 edges=collections.Counter();volume=0.;degenerate=0
 for t in tris:
  v=[tuple(t[j:j+3]) for j in (0,3,6)]
  a,b,c=v;u=[b[i]-a[i] for i in range(3)];w=[c[i]-a[i] for i in range(3)]
  cross=[u[1]*w[2]-u[2]*w[1],u[2]*w[0]-u[0]*w[2],u[0]*w[1]-u[1]*w[0]]
  if sum(x*x for x in cross)<1e-16:degenerate+=1
  volume+=(a[0]*(b[1]*c[2]-b[2]*c[1])+a[1]*(b[2]*c[0]-b[0]*c[2])+a[2]*(b[0]*c[1]-b[1]*c[0]))/6
  for j in range(3):edges[tuple(sorted((v[j],v[(j+1)%3])))]+=1
 bad=sum(count!=2 for count in edges.values())
 assert bad==0,(path.name,'nonmanifold/boundary edges',bad)
 assert degenerate==0,(path.name,'degenerate triangles',degenerate)
 assert volume>0,(path.name,'nonpositive oriented volume',volume)
 assert abs(lo[2])<1e-4,(path.name,'not on bed',lo[2])
 return {'file':str(path.relative_to(ROOT)),'triangles':n,'watertight_edges':True,'nonmanifold_edges':bad,'degenerate_triangles':degenerate,'positive_volume_mm3':volume,'dimensions_mm':[round(hi[i]-lo[i],3) for i in range(3)],'lowest_z_mm':lo[2]}
def write_mesh(path,tris):
 with path.open('wb') as f:
  f.write(b'SmartTrack prototype print mesh; units mm'.ljust(80,b' '));f.write(struct.pack('<I',len(tris)))
  for t in tris:
   a,b,c=[t[j:j+3] for j in (0,3,6)];u=[b[i]-a[i] for i in range(3)];v=[c[i]-a[i] for i in range(3)]
   normal=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]];norm=math.sqrt(sum(x*x for x in normal));normal=[x/norm for x in normal] if norm else [0,0,0]
   f.write(struct.pack('<12fH',*normal,*t,0))
spec=[('01_Main_Housing','01_Housing_PRINT_1','RIGID_PARTS',1,'Bottom rim and tabs toward bed. Clear support from the two cable-window roofs and upper bosses and finish eight D2.5 through-pilots with an M3 x 0.5 tap.'),
('02_Top_Cover','02_Top_Cover_PRINT_1','RIGID_PARTS',1,'Flat underside down; recessed outer face up; normally no supports.'),
('06B_Base_Blank_Active_Windows','03_Sensor_Base_PRINT_1','RIGID_PARTS',1,'Curved skin side down;supports required;BLANKactivewindow areas;measure andfinish windows before sensor use.'),
('10_Power_Bank_Holder','04_Power_Bank_Holder_PRINT_1','RIGID_PARTS',1,'Rear loops toward bed and cavity open upward; supports under elevated floor/loops.'),
('06_Curved_Sensor_Base','03B_Base_Concept_Windows_UNVERIFIED','OPTIONAL_PARTS',1,'Alternative ONLY;6x6temperaturewindow are unverified guesses.'),
('35_Sensor_Retainer_TEMP_-5.5','07_Temperature_Retainer_PRINT_2','OPTIONAL_PARTS',2,'Flat underside down; M3 x 3 prototype fixings.'),
('02B_Top_Cover_Print_Clearance','02B_Top_Cover_Clearance_Alternative','OPTIONAL_PARTS',1,'Alternative only;HR20.95x14.97 andantenna19.45x6.40.'),
('27_Button_Cap','06_Button_Cap_PROTOTYPE_PRINT_1','OPTIONAL_PARTS',1,'Flat circular end down. Cap only; actual switch not supplied.')]
for source,name,folder,qty,note in spec:
 part=cq.importers.importStep(str(SRC/(source+'.step')))
 if source=='27_Button_Cap':part=part.rotate((0,0,0),(1,0,0),90)
 assert part.val().isValid() and len(part.solids().vals())==1,source
 bb=part.val().BoundingBox();part=part.translate((-(bb.xmin+bb.xmax)/2,-(bb.ymin+bb.ymax)/2,-bb.zmin))
 path=ROOT/folder/(name+'.stl');cq.exporters.export(part,str(path),tolerance=.04,angularTolerance=.08)
 report=inspect(path,normalize=True);report.update(quantity=qty,orientation_note=note);manifest.append(report);objects[name]=path
# Three nominal 220 x 220 layouts; individual objects retain common Z=0.
layouts=[('Plate_A_Housing',[('01_Housing_PRINT_1',110,110)]),
('Plate_B_Cover',[('02_Top_Cover_PRINT_1',110,110)]),
('Plate_C_Base_and_Holder',[('03_Sensor_Base_PRINT_1',110,60),('04_Power_Bank_Holder_PRINT_1',110,156)])]
for name,entries in layouts:
 tris=[]
 for key,x,y in entries:
  raw=objects[key].read_bytes();count=struct.unpack_from('<I',raw,80)[0]
  for i in range(count):
   t=list(struct.unpack_from('<12fH',raw,84+50*i)[3:12])
   for j in (0,3,6):t[j]+=x;t[j+1]+=y
   tris.append(t)
 xs=[t[j] for t in tris for j in (0,3,6)]
 ys=[t[j] for t in tris for j in (1,4,7)]
 assert min(xs)>=0 and max(xs)<=220 and min(ys)>=0 and max(ys)<=220, name
 path=ROOT/'PLATE_LAYOUTS'/(name+'.stl');write_mesh(path,tris);r=inspect(path);r.update(quantity=1,note=f'{len(entries)} printable part(s). Nominal 220 x 220 mm bed; check brim and keep-out zones.');manifest.append(r)
(ROOT/'MESH_VALIDATION.json').write_text(json.dumps(manifest,indent=2))
print(json.dumps(manifest,indent=2))
