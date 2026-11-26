"""Run with FreeCAD's Python environment. Imports solid parts into an assembly document."""
import sys,json
from pathlib import Path
sys.path.append('/usr/lib/freecad/lib')
import FreeCAD as App
import Part
root=Path(__file__).resolve().parent
doc=App.newDocument('SmartTrack_Complete_Assembly')
top=doc.addObject('App::Part','SmartTrack');top.Label='SmartTrack Complete Concept Assembly'
groups={}
for item in json.loads((root/'parts_manifest.json').read_text()):
 category=item['category']
 if category not in groups:
  groups[category]=doc.addObject('App::Part','Group_'+category);groups[category].Label=category.replace('_',' ').title();top.addObject(groups[category])
 obj=doc.addObject('Part::Feature','Part_'+item['name']);obj.Label=item['name'].replace('_',' ')
 obj.Shape=Part.read(str(root/'STEP'/(item['name']+'.step')))
 rot=App.Rotation() if not item['rotation'] else App.Rotation(App.Vector(*item['rotation'][0]),item['rotation'][1])
 obj.Placement=App.Placement(App.Vector(*item['offset']),rot)
 obj.addProperty('App::PropertyString','DesignNote').DesignNote=item['note']
 obj.addProperty('App::PropertyString','CADStatus').CADStatus='Concept; imported solid, no parametric feature history'
 obj.addProperty('App::PropertyColor','IntendedColor').IntendedColor=tuple(float(v) for v in item['color'])
 groups[category].addObject(obj)
doc.recompute()
assert all(o.Shape.isValid() for o in doc.Objects if hasattr(o,'Shape'))
doc.saveAs(str(root/'SmartTrack_Complete_Assembly.FCStd'))
print('Saved native FreeCAD assembly document, with embedded geometry and named components.')
