import sys,unittest,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from website_monitor import Monitor,DEFAULTS,validate,distance,PULSE_MIN_HOLD_S,pulse_hold_seconds
class Checks(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.m=Monitor(self.tmp.name,start_thread=False)
  self.p=dict(optical_status='Connected',optical_contact=True,heart_rate=80,gps_tone='ok',gps_status='Connected',lat=30,lon=31,motion_status='Connected')
 def tearDown(self):self.m.close();self.tmp.cleanup()
 def test_default_is_80_bpm_immediate_alarm(self):
  self.assertEqual(DEFAULTS['pulse_limit'],80);self.assertEqual(DEFAULTS['pulse_hold_s'],0);self.assertEqual(PULSE_MIN_HOLD_S,0)
 def test_threshold(self):
  self.assertFalse(self.m.update(self.p,0)[0]);self.p['heart_rate']=81
  e,a,s,_=self.m.update(self.p,1);self.assertEqual(e[0]['kind'],'website_pulse');self.assertEqual(len(a),1);self.assertEqual(s['pulse']['state'],'alarm')
  self.assertFalse(self.m.update(self.p,2)[0]);self.p['optical_contact']=False
  self.assertEqual(self.m.update(self.p,3)[0][0]['state'],'unknown')
 def test_provisional(self):
  self.p.update(heart_rate=120,pulse_provisional=True)
  self.assertFalse(self.m.update(self.p,0)[0])
 def test_boundary(self):
  self.m.settings=dict(DEFAULTS,boundary_enabled=True,lat=30,lon=31,radius_m=30)
  self.assertEqual(self.m.update(self.p,0)[2]['distance_m'],0);self.p['lat']=30.001
  events,_,status,_=self.m.update(self.p,1);self.assertFalse(events);self.assertGreater(status['distance_m'],30);self.p['gps_tone']='warning'
  self.assertEqual(self.m.update(self.p,2)[2]['presence'],'unknown')
 def test_hold(self):
  self.m.settings=dict(DEFAULTS,pulse_hold_s=3);self.p['heart_rate']=90
  self.assertFalse(self.m.update(self.p,0)[0]);self.assertFalse(self.m.update(self.p,2)[0]);self.assertTrue(self.m.update(self.p,3)[0]);self.p['heart_rate']=79
  self.assertEqual(self.m.update(self.p,4)[0][0]['state'],'recovered')
 def test_validate(self):
  self.assertAlmostEqual(distance(30,31,30,31),0)
  for key,value in [('lat',91),('radius_m',0),('pulse_limit',float('nan'))]:
   with self.assertRaises(ValueError):validate(dict(DEFAULTS,**{key:value}))
 def test_gap(self):
  self.m.settings=dict(DEFAULTS,pulse_hold_s=3);self.p['heart_rate']=90
  self.m.update(self.p,0);self.assertFalse(self.m.update(self.p,10)[0])
unittest.main()
