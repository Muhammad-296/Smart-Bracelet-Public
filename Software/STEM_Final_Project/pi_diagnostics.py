"""Background, read-only Pi diagnostics; missing measurements stay unavailable."""
import shutil
import math
import subprocess
import threading
import time
from pathlib import Path


def collect_diagnostics(storage_path,thermal_path='/sys/class/thermal/thermal_zone0/temp',uptime_path='/proc/uptime'):
    result=dict(collected_epoch=time.time(),cpu_temperature_c=None,boot_uptime_s=None,service_state=None,
                storage_total_bytes=None,storage_free_bytes=None,storage_used_pct=None,errors={})
    for name,path,convert in [('cpu_temperature_c',thermal_path,lambda text:float(text)/1000),
                              ('boot_uptime_s',uptime_path,lambda text:float(text.split()[0]))]:
        try:
            measured=convert(Path(path).read_text().strip())
            if not math.isfinite(measured):raise ValueError('Non-finite measurement')
            result[name]=measured
        except (OSError,ValueError,IndexError) as exc:result['errors'][name]=str(exc)
    try:
        usage=shutil.disk_usage(storage_path)
        result.update(storage_total_bytes=usage.total,storage_free_bytes=usage.free,
                      storage_used_pct=round(100*usage.used/usage.total,1))
    except OSError as exc:result['errors']['storage']=str(exc)
    try:
        query=subprocess.run(['systemctl','is-active','stem-bracelet.service'],capture_output=True,text=True,timeout=1)
        result['service_state']=query.stdout.strip() or 'unknown'
        if query.returncode not in (0,3):result['errors']['service_state']=query.stderr.strip() or 'Service status query failed'
    except (OSError,subprocess.TimeoutExpired) as exc:result['errors']['service_state']=str(exc)
    try:
        route=subprocess.run(['ip','-j','route','show','default'],capture_output=True,text=True,timeout=1)
        import json
        routes=json.loads(route.stdout) if route.returncode==0 else []
        route=min(routes,key=lambda r:r.get('metric',0)) if routes else {}
        result['network_interface']=route.get('dev')
        result['network_transport']='Ethernet' if str(route.get('dev','')).startswith(('eth','en')) else 'Wi-Fi' if str(route.get('dev','')).startswith(('wlan','wl')) else 'unknown'
    except (OSError,ValueError,subprocess.TimeoutExpired):result['network_transport']='unknown'
    return result


class DeviceMonitor:
    def __init__(self,storage_path):
        self.storage_path=storage_path;self.started=time.monotonic()
        self.lock=threading.Lock();self.stopping=threading.Event();self.value={};self.observed=None
        self.thread=threading.Thread(target=self.run,daemon=True);self.thread.start()
    def run(self):
        while not self.stopping.is_set():
            value=collect_diagnostics(self.storage_path)
            with self.lock:self.value=value;self.observed=time.monotonic()
            self.stopping.wait(5)
    def snapshot(self):
        with self.lock:return dict(self.value,service_uptime_s=round(time.monotonic()-self.started,1),
            age_seconds=round(time.monotonic()-self.observed,1) if self.observed is not None else None)
    def close(self):self.stopping.set();self.thread.join(timeout=2)
