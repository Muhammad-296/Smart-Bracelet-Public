"""One-time Pi device identity and current-Wi-Fi approval; never switches networks."""
import json
from pathlib import Path
import subprocess
from firebase_client import FirebaseHTTP
from website_monitor import DEFAULTS,validate
from wifi_presence import parse_iw_link
from bracelet_identity import assign_identity

def main():
    root=Path(__file__).resolve().parent
    config=json.loads((root/'cloud_device.json').read_text(encoding='utf-8'))
    assign_identity(root,config['device_id'])
    client=FirebaseHTTP(config);path='devices/'+config['device_id']+'/settings'
    settings=validate(client.db(path) or DEFAULTS)
    learned=False
    if not settings['wifi_ssid']:
        try:
            r=subprocess.run(['/usr/sbin/iw','dev','wlan0','link'],capture_output=True,text=True,timeout=3)
            wifi=parse_iw_link(r.stdout) if r.returncode==0 else {}
            if wifi.get('connected') and wifi.get('ssid'):
                settings=validate(dict(settings,wifi_enabled=True,wifi_ssid=wifi['ssid']));learned=True
        except (OSError,ValueError,subprocess.TimeoutExpired):pass
    client.db(path,settings,'PUT')
    state=root/'bracelet_state';state.mkdir(exist_ok=True)
    tmp=state/'website-settings.tmp';tmp.write_text(json.dumps(settings),encoding='utf-8');tmp.replace(state/'website-settings.json')
    print('Device identity and cloud settings verified. '+('Current Wi-Fi approved for fallback; edit it on the website if needed.' if learned else 'Existing approved Wi-Fi preserved.' if settings['wifi_ssid'] else 'No Wi-Fi association found; approve the school SSID on the website when available.'))

if __name__=='__main__':main()
