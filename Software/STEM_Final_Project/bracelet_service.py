"""Autonomous Pi transport: sensors run independently of the laptop SSH session."""
import json
import os
import time
from pathlib import Path
from staff_alerts import BraceletAlerts,DEFAULT_CONFIG
from wifi_presence import WiFiMonitor
from pi_diagnostics import DeviceMonitor


class RuntimeSink:
    def __init__(self,config_path,daemon=False,runtime_dir=None,state_dir=None):
        self.config_path=Path(config_path);self.daemon=daemon
        self.runtime_dir=Path(runtime_dir or '/run/stem-bracelet')
        self.state_dir=Path(state_dir or self.config_path.parent/'bracelet_state')
        from website_monitor import Monitor
        self.website=Monitor(self.config_path.parent,start_thread=daemon)
        from autonomous_recorder import Recorder
        self.recorder=Recorder(self.state_dir) if daemon else None
        self.engine=BraceletAlerts();self.sequence=0;self.last_check=0;self.config_stamp=None;self.config_error=None
        if daemon:
            os.umask(0o077)
            self.runtime_dir.mkdir(parents=True,exist_ok=True,mode=0o700)
            self.state_dir.mkdir(parents=True,exist_ok=True,mode=0o700)
            # A restart cannot prove that a previously active condition ended.
            previous={}
            try:
                for line in (self.state_dir/'alerts.jsonl').read_text(encoding='utf-8').splitlines():
                    try:
                        event=json.loads(line);previous[event['id']]=event
                    except (ValueError,KeyError):continue
                interrupted=[dict(event,state='interrupted',updated_epoch=time.time(),
                    message=event['message']+' [monitor restarted; current condition UNKNOWN]')
                    for event in previous.values() if event.get('state')=='active']
                if interrupted:
                    with (self.state_dir/'alerts.jsonl').open('a',encoding='utf-8') as stream:
                        for event in interrupted:stream.write(json.dumps(event)+'\n')
            except FileNotFoundError:pass
        self.reload_config(force=True)
        self.wifi=WiFiMonitor(self.engine.config['wifi_interface'])
        self.device=DeviceMonitor(self.config_path.parent)
        from cloud_publisher import CloudPublisher
        self.identity_checked=0;self.identity={}
        self.cloud=CloudPublisher(self.config_path.parent/'cloud_device.json',self.state_dir)
        self.cloud_history_replayed=False
        self.cloud_history_generation=None;self.cloud_last_dropped=0

    def reload_config(self,force=False):
        now=time.monotonic()
        if not force and now-self.last_check<1:return
        self.last_check=now
        try:
            stamp=self.config_path.stat().st_mtime_ns
            if stamp==self.config_stamp:return
            config=json.loads(self.config_path.read_text(encoding='utf-8'))
            self.engine.configure(config);self.config_stamp=stamp;self.config_error=None
        except FileNotFoundError:pass  # Explicit demo-circle defaults; health checks disabled.
        except (OSError,ValueError,TypeError,KeyError) as exc:
            self.config_error=str(exc)
            self.engine.configure(dict(DEFAULT_CONFIG,boundary_enabled=False,health_enabled=False,oxygen_enabled=False,fall_enabled=False))

    def emit(self,packet):
        self.reload_config();packet=dict(packet)
        from bracelet_identity import read_identity
        if time.monotonic()-self.identity_checked>2 or not self.identity:
            self.identity_checked=time.monotonic()
            try:self.identity=read_identity(self.config_path.parent)
            except (OSError,ValueError,KeyError,TypeError):self.identity=dict(device_id=None,bracelet_name='Identity unavailable',identity_source='error')
        packet.update(self.identity)
        self.wifi.interface=self.engine.config['wifi_interface']
        packet['wifi']=self.wifi.snapshot()
        packet['device']=self.device.snapshot()
        events,active,status=self.engine.update(packet)
        web_events,web_active,web_status,web_ai=self.website.update(packet)
        events=list(events)+web_events;active=list(active)+web_active
        packet.update(website_status=web_status,website_ai=web_ai)
        if self.config_error:status['configuration_error']=self.config_error
        self.sequence+=1
        packet.update(bracelet_alert_events=events,bracelet_active_alerts=active,
            bracelet_status=status,bracelet_alias=packet.get('bracelet_name') if packet.get('device_id') else self.engine.config['alias'],
            captured_epoch=time.time(),packet_sequence=self.sequence)
        packet['cloud']=self.cloud.snapshot()
        packet['dataset']=self.recorder.snapshot() if self.recorder else dict(enabled=False)
        if self.recorder:self.recorder.submit(packet)
        if self.daemon:self.cloud.submit(packet)
        if not self.daemon:
            print(json.dumps(packet,allow_nan=False),flush=True);return
        if events:
            try:
                with (self.state_dir/'alerts.jsonl').open('a',encoding='utf-8') as stream:
                    for event in events:stream.write(json.dumps(event)+'\n')
            except OSError as exc:packet['bracelet_status']['storage_error']=str(exc)
        cloud_status=self.cloud.snapshot()
        if cloud_status['configuration_generation']!=self.cloud_history_generation or cloud_status['dropped_packets']>self.cloud_last_dropped:
            self.cloud_history_replayed=False;self.cloud_history_generation=cloud_status['configuration_generation']
            self.cloud_last_dropped=cloud_status['dropped_packets']
        if self.cloud.enabled and not self.cloud_history_replayed and cloud_status['queued_bytes']<50*1024*1024:
            try:
                latest={}
                with (self.state_dir/'alerts.jsonl').open(encoding='utf-8') as stream:
                    for line in stream:
                        try:
                            event=json.loads(line);latest[event['id']]=event
                            if len(latest)>1000:latest.pop(next(iter(latest)))
                        except (ValueError,KeyError):continue
                values=list(latest.values());accepted=True
                for i in range(0,len(values),50):
                    accepted=self.cloud.submit(dict(captured_epoch=time.time(),bracelet_alert_events=values[i:i+50])) and accepted
                self.cloud_history_replayed=accepted
            except FileNotFoundError:self.cloud_history_replayed=True
            except OSError:pass
        target=self.runtime_dir/'latest.json';temporary=target.with_suffix('.tmp')
        temporary.write_text(json.dumps(packet,allow_nan=False),encoding='utf-8');temporary.replace(target)

    def close(self):
        if self.recorder:self.recorder.close()
        self.website.close();self.wifi.close();self.device.close();self.cloud.close()


def follow(runtime_dir='/run/stem-bracelet',state_dir=None):
    runtime_dir=Path(runtime_dir);state_dir=Path(state_dir or Path.home()/'bracelet_state')
    latest={}
    try:
        with (state_dir/'alerts.jsonl').open(encoding='utf-8') as stream:
            for line in stream:
                try:
                    value=json.loads(line);latest[value['id']]=value
                    if len(latest)>1000:latest.pop(next(iter(latest)))
                except (ValueError,KeyError):continue
    except FileNotFoundError:pass
    if latest:print(json.dumps(dict(bracelet_alert_history=list(latest.values()))),flush=True)
    last=None;started=time.monotonic()
    try:
        while True:
            try:
                packet=json.loads((runtime_dir/'latest.json').read_text(encoding='utf-8'))
                if time.time()-packet.get('captured_epoch',0)>3:
                    raise FileNotFoundError('No fresh service snapshot')
                key=(packet.get('packet_sequence'),packet.get('captured_epoch'))
                if key!=last:print(json.dumps(packet),flush=True);last=key
            except (FileNotFoundError,ValueError):
                if time.monotonic()-started>5:
                    print(json.dumps(dict(fatal='Bracelet service is unavailable. Run UPDATE_PI.cmd, then check sudo systemctl status stem-bracelet.')),flush=True)
                    return
            time.sleep(0.04)
    except (BrokenPipeError,KeyboardInterrupt):return
