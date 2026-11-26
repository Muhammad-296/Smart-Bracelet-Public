import json
import math
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import Mock, patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from website_monitor import Monitor
from bracelet_service import RuntimeSink
from cloud_publisher import CloudPublisher
from firebase_client import FirebaseHTTP

m=Monitor(ROOT,start_thread=False)
assert m.analytics and 'activity' in m.analytics.public_models
assert 'ppg_quality' not in m.analytics.public_models
for n in range(40):
    samples=[dict(t=(n*10+i)/50,a=[0,0,1+.01*math.sin((n*10+i)/10)],g=[0,0,0]) for i in range(10)]
    result=m.update(dict(imu_samples=samples,accel=[0,0,1],gyro=[0,0,0],motion_status='Connected',optical_status='Unavailable',gps_tone='error',waveform=[]),n*.2)[3]
assert 'public pretrain' in result['activity'].lower(),result
m.close()

with tempfile.TemporaryDirectory() as directory,patch('bracelet_service.WiFiMonitor') as wifi,patch('bracelet_service.DeviceMonitor') as device:
    root=Path(directory)
    wifi.return_value.snapshot.return_value={'known':False}
    device.return_value.snapshot.return_value={}
    sink=RuntimeSink(root/'school_alert_config.json',daemon=True,runtime_dir=root/'run',state_dir=root/'bracelet_state')
    try:
        sink.emit(dict(optical_status='Connected',optical_contact=True,heart_rate=85,red=10000,ir=20000,motion_status='Unavailable',gps_tone='error',waveform=[]))
        latest=json.loads((root/'run/latest.json').read_text())
        assert latest['bracelet_active_alerts'][0]['kind']=='website_pulse'
        assert latest['website_status']['settings']['pulse_limit']==80
        events=[json.loads(line) for line in (root/'bracelet_state/alerts.jsonl').read_text().splitlines()]
        assert any(e['kind']=='website_pulse' for e in events)
        sink.emit(dict(optical_status='Connected',optical_contact=True,heart_rate=78,red=10000,ir=20000,motion_status='Unavailable',gps_tone='error',waveform=[]))
        events=[json.loads(line) for line in (root/'bracelet_state/alerts.jsonl').read_text().splitlines()]
        assert any(e['kind']=='website_pulse' and e['state']=='recovered' for e in events)
    finally:sink.close()
config=dict(enabled=True,provider='firebase',url='https://test.firebaseio.com',device_id='bracelet-01',api_key='a'*24,refresh_token='b'*40)
with tempfile.TemporaryDirectory() as directory,patch('cloud_publisher.CloudHTTP') as client,patch('cloud_publisher.threading.Thread.start'):
    root=Path(directory)
    path=root/'test-cloud.json'
    path.write_text(json.dumps(config))
    publisher=CloudPublisher(path,root)
    try:
        now=time.time()
        for i in range(12):
            assert publisher.submit(dict(captured_epoch=now+i-11,accel=None))
        def upload(route,data):
            publisher.stop_event.set()
            packets=data['packets']
            assert [p['packet']['captured_epoch'] for p in packets]==[now]+[now+i-11 for i in range(9)]
            return dict(acknowledged=[p['upload_id'] for p in packets])
        client.return_value.request.side_effect=upload
        publisher.run()
        assert publisher.snapshot()['queued_packets']==2
    finally:
        publisher.thread=None
        publisher.close()

firebase=FirebaseHTTP(config)
route='/v1/devices/bracelet-01/telemetry'
def telemetry(captured):
    return dict(packets=[dict(upload_id=str(captured),packet=dict(captured_epoch=captured,accel=None))])

firebase.db=Mock()
now=time.time()
firebase.request(route,telemetry(now))
assert 'latest' in firebase.db.call_args.args[1]
firebase.request(route,telemetry(now-1))
assert 'latest' not in firebase.db.call_args.args[1]
restarted=FirebaseHTTP(config)
calls=[]
def write_after_restart(path,data=None,method='GET',query=None):
    if method=='GET':
        assert path.endswith('/latest')
        return {'captured_epoch':now}
    calls.append('latest' in data)
    if 'latest' in data:
        raise ValueError('Firebase rejected request (HTTP 401)')
restarted.db=write_after_restart
assert restarted.request(route,telemetry(now-1))['acknowledged']==[str(now-1)]
assert calls==[True,False]

print('PASS: runtime telemetry, durable alerts, live upload priority, and ordered Firebase latest updates')
