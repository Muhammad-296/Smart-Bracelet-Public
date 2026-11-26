"""Read-only first-setup checks: service, cached sensor status, model and cloud."""
import argparse
import json
from pathlib import Path
import re
import shlex
import subprocess
import time
import urllib.request

def main():
    p=argparse.ArgumentParser();p.add_argument('--host', required=True);args=p.parse_args()
    if not re.fullmatch(r'[A-Za-z0-9_-]+@[A-Za-z0-9_.:-]+',args.host):raise ValueError('Invalid SSH host')
    code="import json,subprocess,time;from pathlib import Path;p=json.loads(Path('/run/stem-bracelet/latest.json').read_text());c=json.loads((Path.home()/'cloud_device.json').read_text());print(json.dumps(dict(service=subprocess.getoutput('systemctl is-active stem-bracelet.service'),boot_enabled=subprocess.getoutput('systemctl is-enabled stem-bracelet.service'),motion=p.get('motion_status'),optical=p.get('optical_status'),gps=p.get('gps_status'),gps_tone=p.get('gps_tone'),model=p.get('website_ai',{}).get('mode'),cloud=p.get('cloud'),recording=p.get('dataset'),device_id=c['device_id'],url=c['url'],clock=time.time())))"
    r=subprocess.run(['ssh','-T',args.host,'python3 -c '+shlex.quote(code)],stdout=subprocess.PIPE,text=True)
    if r.returncode:raise RuntimeError('Pi inspection failed. Check service logs and SSH target; setup not complete.')
    state=json.loads(r.stdout)
    for key in ('service','boot_enabled','motion','optical','gps','model','recording'):print(key+': '+str(state.get(key)),flush=True)
    if state['service']!='active' or state['boot_enabled']!='enabled':raise RuntimeError('Pi service must be active and enabled at boot')
    if 'Public pretrain enabled' not in str(state.get('model')):raise RuntimeError('Trained activity model is not enabled; re-run the update after training verification')
    if not state.get('recording',{}).get('enabled'):raise RuntimeError('Automatic recording is not enabled')
    if abs(state['clock']-time.time())>10:raise RuntimeError('Pi clock differs from laptop. Check NTP/time before cloud uploads.')
    print('Checking for a fresh Firebase upload (up to 60 seconds)...',flush=True)
    deadline=time.monotonic()+60;last='No sample';cloud_ready=False
    while time.monotonic()<deadline:
        try:
            url=state['url']+'/devices/'+state['device_id']+'/latest.json'
            with urllib.request.urlopen(url,timeout=5) as response:
                node=json.load(response)
            if node:
                packet=json.loads(node['payload_json']);age=time.time()-node['captured_epoch'];received_age=time.time()-node['received_ms']/1000
                if -5<=age<=5 and -5<=received_age<=5 and packet.get('device_id')==state['device_id']:
                    cloud_ready=True;print('PASS: fresh Pi data verified in Firebase. Future boots need only Pi power + Internet.',flush=True);break
                last='Cloud sample is stale or has a different identity'
        except Exception as exc:last='Cloud check: '+type(exc).__name__
        time.sleep(2)
    if not cloud_ready:raise RuntimeError(last+'. Check journalctl -u stem-bracelet.service -n 40 --no-pager on Pi. Publisher status: '+str(state.get('cloud')))
    if not str(state.get('motion')).startswith('Connected') or not str(state.get('optical')).startswith('Connected'):raise RuntimeError('Cloud is working, but an I2C sensor is not connected. Check wiring and i2cdetect before calling setup complete.')
    print('GPS may show NO FIX indoors; configure a real boundary from a valid fix. No readings were fabricated.')

if __name__=='__main__':
    try:main()
    except Exception as exc:print('SETUP NOT COMPLETE: '+str(exc),flush=True);raise SystemExit(1)
