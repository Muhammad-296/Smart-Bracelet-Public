import math
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from website_monitor import DEFAULTS,boundary_metrics,Monitor,validate
from sensor_ai import SensorAnalytics

class Model:
    def __init__(self,vote):self.vote=vote
    def predict(self,features):return 'walking',self.vote

class Tests(unittest.TestCase):
    def test_confidence_gate(self):
        a=SensorAnalytics();a.public_models={'activity':Model(.79)}
        with patch('sensor_ai.public_motion_features',return_value={}):
            result,_,_=a.update({},now=0)
            self.assertFalse(result['activity_accepted']);self.assertEqual(result['activity_confidence'],.79);self.assertIn('Uncertain',result['activity'])
            a.public_models['activity'].vote=.81
            result,_,_=a.update({},now=2)
            self.assertTrue(result['activity_accepted']);self.assertEqual(result['activity_confidence'],.81)
    def test_half_metre_square_math_not_receiver_accuracy(self):
        c=dict(DEFAULTS,boundary_enabled=True,boundary_shape='square',square_side_m=.5,lat=30,lon=31)
        degree=6371000*math.pi/180
        inside=boundary_metrics(c,30+.2/degree,31+.2/(degree*math.cos(math.pi/6)))
        self.assertFalse(inside['outside']);self.assertTrue(inside['experimental'])
        self.assertTrue(boundary_metrics(c,30+.26/degree,31)['outside'])
        with tempfile.TemporaryDirectory() as tmp:
            m=Monitor(tmp,start_thread=False);m.settings=c
            try:
                p=dict(gps_tone='ok',gps_status='Connected',lat=30+.26/degree,lon=31,satellites=8)
                events,_,status,_=m.update(p,0)
                self.assertTrue(status['gps_connected']);self.assertEqual(p['satellites'],8)
                self.assertEqual(status['presence'],'unknown');self.assertTrue(status['experimental']);self.assertFalse(events)
            finally:m.close()
    def test_legacy_circle_defaults(self):
        c={k:v for k,v in DEFAULTS.items() if k not in ('boundary_shape','square_side_m')}
        self.assertEqual(validate(c)['boundary_shape'],'circle')
        with self.assertRaises(ValueError):validate(dict(DEFAULTS,square_side_m=0))
if __name__=='__main__':unittest.main()
