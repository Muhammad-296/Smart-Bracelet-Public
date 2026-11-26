import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import time
import unittest

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from autonomous_recorder import Recorder
from website_monitor import Monitor,DEFAULTS,validate
from first_time_training import acceptable,completed,digest

class AutonomousTests(unittest.TestCase):
    def test_presence_uses_both_connections(self):
        with tempfile.TemporaryDirectory() as tmp:
            m=Monitor(tmp,start_thread=False)
            try:
                m.settings=dict(DEFAULTS,wifi_enabled=True,wifi_ssid='School',wifi_loss_hold_s=2,boundary_enabled=True,lat=30,lon=31,radius_m=30)
                p=dict(gps_tone='warning',gps_status='Connected / no fix',motion_status='Connected',optical_status='Unavailable',wifi=dict(known=True,connected=True,ssid='School',age_seconds=1))
                self.assertEqual(m.update(p,0)[2]['presence'],'in_school')
                p['wifi']['connected']=False
                self.assertEqual(m.update(p,1)[2]['presence'],'unknown')
                p['gps_connected']=False
                events,_,status,_=m.update(p,2)
                self.assertFalse(events);self.assertEqual(status['presence'],'student_out')
                self.assertEqual(m.update(p,4)[0][0]['kind'],'website_student_out')
                p.update(gps_connected=True,gps_tone='ok',lat=30,lon=31)
                result=m.update(p,5);self.assertEqual(result[2]['presence'],'unknown');self.assertFalse(any(e['state']=='active' for e in result[0]))
                p.update(lat=30.001);p['wifi'].update(connected=True)
                result=m.update(p,6);self.assertEqual(result[2]['presence'],'in_school');self.assertFalse(result[0])
                p['gps_tone']='warning';p['wifi']['age_seconds']=20
                self.assertEqual(m.update(p,7)[2]['presence'],'unknown')
                # Ethernet and motion cannot independently establish school presence.
                p.pop('wifi');p['device']={'network_transport':'Ethernet'}
                self.assertEqual(m.update(p,8)[2]['presence'],'unknown')
            finally:m.close()
    def test_wifi_validation_and_legacy(self):
        self.assertFalse(validate({k:v for k,v in DEFAULTS.items() if not k.startswith('wifi_')})['wifi_enabled'])
        with self.assertRaises(ValueError):validate(dict(DEFAULTS,wifi_enabled=True,wifi_ssid=''))
        with self.assertRaises(ValueError):validate(dict(DEFAULTS,wifi_ssid='x'*33))
    def test_recording_bounded_unlabelled_and_restarts(self):
        with tempfile.TemporaryDirectory() as tmp:
            r=Recorder(tmp,max_bytes=5000)
            for i in range(20):r.submit(dict(captured_epoch=time.time(),red=i,ir=i+1,accel=[0,0,1],waveform=[[10,20]]))
            r.queue.join();value=r.snapshot();r.close()
            self.assertGreater(value['rows'],0);self.assertLessEqual(value['bytes'],5000)
            db=sqlite3.connect(Path(tmp)/'sensor-dataset.sqlite3')
            self.assertEqual(db.execute('SELECT DISTINCT label_source FROM samples').fetchall(),[('unlabelled',)])
            for col in ('packet_json','motion_json','optical_json','gps_json'):json.loads(db.execute('SELECT '+col+' FROM samples LIMIT 1').fetchone()[0])
            db.close()
            r=Recorder(tmp,max_bytes=5000);r.submit(dict(captured_epoch=time.time(),red=99));r.queue.join();self.assertGreater(r.snapshot()['rows'],0);r.close()
    def test_training_acceptance_and_idempotence(self):
        report=dict(train_subjects=['1','2'],test_subjects=['3'],accuracy=.9,balanced_accuracy=.85,majority_class_baseline=.5)
        self.assertTrue(acceptable(report));self.assertFalse(acceptable(dict(report,test_subjects=['2'])))
        self.assertFalse(acceptable(dict(report,balanced_accuracy=.6)))
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);(p/'activity_public.json').write_text('{}')
            (p/'first_setup_training.json').write_text(json.dumps(dict(version=1,activity_accepted=True,activity_sha256=digest(p/'activity_public.json'))))
            self.assertTrue(completed(p));(p/'activity_public.json').write_text('{"changed":true}');self.assertFalse(completed(p))
    def test_pi_scripts_use_unix_line_endings(self):
        for name in ('install_bracelet_service.sh','pi_wifi_setup.py','sensor_stream.py'):
            self.assertNotIn(b'\r',(ROOT/name).read_bytes(),name+' must use LF line endings for Linux/bash on Pi')
if __name__=='__main__':unittest.main()
