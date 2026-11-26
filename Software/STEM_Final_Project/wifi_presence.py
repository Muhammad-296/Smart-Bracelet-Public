"""Read Wi-Fi association in a background thread; never scan/change networks."""
import os
import re
import shutil
import subprocess
import threading
import time


def parse_iw_link(text):
    if 'Not connected.' in text:
        return dict(known=True,connected=False,ssid=None,bssid=None,signal_dbm=None)
    match=re.search(r'Connected to ([0-9a-fA-F:]{17})',text)
    ssid=re.search(r'^\s*SSID: (.*)$',text,re.MULTILINE)
    if not match or not ssid:raise ValueError('Unrecognized iw link output')
    signal=re.search(r'signal:\s*(-?\d+(?:\.\d+)?)\s*dBm',text)
    return dict(known=True,connected=True,ssid=ssid.group(1).strip(),bssid=match.group(1).lower(),
                signal_dbm=float(signal.group(1)) if signal else None)


class WiFiMonitor:
    def __init__(self,interface='wlan0'):
        self.interface=interface;self.lock=threading.Lock();self.stopping=threading.Event()
        self.value=dict(known=False,connected=None,error='Waiting for Wi-Fi telemetry');self.observed=None
        self.thread=threading.Thread(target=self.run,daemon=True);self.thread.start()
    def run(self):
        while not self.stopping.is_set():
            interface=self.interface
            try:
                if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_.-]{0,31}',interface):raise ValueError('Invalid Wi-Fi interface')
                executable=shutil.which('iw') or '/usr/sbin/iw'
                result=subprocess.run([executable,'dev',interface,'link'],capture_output=True,text=True,
                    timeout=2,env=dict(os.environ,LC_ALL='C'))
                if result.returncode:raise OSError(result.stderr.strip() or 'iw failed')
                value=parse_iw_link(result.stdout)
            except (OSError,ValueError,subprocess.TimeoutExpired) as exc:
                value=dict(known=False,connected=None,error=str(exc),ssid=None,bssid=None,signal_dbm=None)
            value['interface']=interface
            with self.lock:self.value=value;self.observed=time.monotonic()
            self.stopping.wait(2)
    def snapshot(self):
        with self.lock:
            if self.value.get('interface') not in (None,self.interface):
                return dict(known=False,connected=None,interface=self.interface,age_seconds=None,error='Interface switch pending')
            return dict(self.value,interface=self.interface,
                age_seconds=round(time.monotonic()-self.observed,2) if self.observed is not None else None)
    def close(self):
        self.stopping.set();self.thread.join(timeout=2.5)
