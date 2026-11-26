"""Bracelet-side experimental alerts; no network services or clinical diagnosis."""
import copy
import json
import math
import time
import uuid
import re
from collections import deque
from statistics import pstdev

DEFAULT_CONFIG=dict(version=1,alias='Bracelet-01',boundary_enabled=True,
    boundary_mode='first_fix_demo',latitude=None,longitude=None,radius_m=30,margin_m=10,
    outside_seconds=5,recovery_seconds=5,health_enabled=False,age=10,pulse_low=60,pulse_high=100,
    oxygen_enabled=False,oxygen_low=95,experimental_oxygen_ack=False,health_seconds=10,
    unavailable_seconds=30,fall_enabled=False,limits_reviewed=False,gps_port='/dev/serial0',gps_baud=9600,
    presence_mode='gps',school_ssid='',school_bssids=[],wifi_interface='wlan0',wifi_disconnect_alerts=False)


def valid_number(value):return isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value)


def validate_config(config):
    value=copy.deepcopy(DEFAULT_CONFIG);value.update(config)
    if value.get('version')!=1:raise ValueError('Unsupported alert config version')
    for key in ('boundary_enabled','health_enabled','oxygen_enabled','experimental_oxygen_ack','limits_reviewed','fall_enabled','wifi_disconnect_alerts'):
        if not isinstance(value[key],bool):raise ValueError(key+' must be true or false')
    if not isinstance(value['alias'],str) or not 1<=len(value['alias'].strip())<=80:raise ValueError('Set a bracelet/student alias')
    if value['boundary_mode'] not in ('first_fix_demo','fixed'):raise ValueError('Invalid boundary mode')
    if value['presence_mode'] not in ('gps','wifi','gps_wifi'):raise ValueError('Invalid presence source')
    if not isinstance(value['school_ssid'],str) or len(value['school_ssid'].encode('utf-8'))>32:raise ValueError('Invalid school Wi-Fi SSID')
    if value['boundary_enabled'] and value['presence_mode']!='gps' and not value['school_ssid']:
        raise ValueError('Set school Wi-Fi SSID or use Learn current Wi-Fi')
    if not isinstance(value['school_bssids'],list) or len(value['school_bssids'])>64:raise ValueError('Invalid AP list')
    if any(not isinstance(mac,str) or not re.fullmatch(r'(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}',mac) for mac in value['school_bssids']):
        raise ValueError('AP addresses must be BSSIDs, e.g. aa:bb:cc:dd:ee:ff')
    value['school_bssids']=[mac.lower() for mac in value['school_bssids']]
    if not isinstance(value['wifi_interface'],str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_.-]{0,31}',value['wifi_interface']):
        raise ValueError('Invalid Wi-Fi interface')
    for key,low,high in [('radius_m',10,50000),('margin_m',0,1000),('outside_seconds',1,120),
                         ('recovery_seconds',1,120),('health_seconds',3,120),('unavailable_seconds',5,600)]:
        if not valid_number(value[key]) or not low<=value[key]<=high:raise ValueError('Invalid '+key)
    if value['margin_m']>=value['radius_m']:raise ValueError('Boundary buffer must be smaller than radius')
    if value['boundary_enabled'] and value['presence_mode']!='wifi' and value['boundary_mode']=='fixed':
        if not valid_number(value['latitude']) or not -90<=value['latitude']<=90:raise ValueError('Enter valid school latitude')
        if not valid_number(value['longitude']) or not -180<=value['longitude']<=180:raise ValueError('Enter valid school longitude')
    if value['health_enabled']:
        if not value.get('limits_reviewed'):raise ValueError('Staff must review the health limits and prototype limitations')
        if not 4<=value['age']<=18:raise ValueError('Enter the actual student age (4–18)')
        if not 20<=value['pulse_low']<value['pulse_high']<=250:raise ValueError('Set staff-approved pulse limits')
    if value['oxygen_enabled']:
        if not value['health_enabled'] or not value['experimental_oxygen_ack']:raise ValueError('Oxygen alarms require health enable and experimental acknowledgement')
        if not 50<=value['oxygen_low']<=100:raise ValueError('Invalid oxygen threshold')
    if not isinstance(value['gps_port'],str) or not value['gps_port'].startswith('/dev/'):raise ValueError('Set the GPS serial device on Pi')
    if not valid_number(value['gps_baud']) or not 1200<=value['gps_baud']<=115200:raise ValueError('Invalid GPS baud')
    return value


def distance_m(lat1,lon1,lat2,lon2):
    a,b=math.radians(lat1),math.radians(lat2)
    dlat=a-b;dlon=math.radians(lon1-lon2)
    h=math.sin(dlat/2)**2+math.cos(a)*math.cos(b)*math.sin(dlon/2)**2
    return 6371000*2*math.asin(min(1,math.sqrt(h)))


class BraceletAlerts:
    def __init__(self,config=None):
        self.config=validate_config(config or {})
        self.boot_id=uuid.uuid4().hex[:12];self.sequence=0
        self.pending={};self.recovering={};self.active={};self.changed=[]
        self.demo_center=None;self.gps_key=None;self.last_gps_change=None
        self.outside_fixes=0
        self.motion=deque();self.last_packet=None;self.unusable_since=None
        self.status={}
        self.fall=None
        self.last_known_location=None

    def trigger_summary(self,key,details,hold,elapsed):
        details=details or {};config=self.config
        value,limit,unit,comparator='unavailable','available','state','requires'
        if key=='outside_boundary':value,limit,unit,comparator=details.get('distance_m'),config['radius_m']+config['margin_m'],'m','>'
        elif key in ('pulse_low','pulse_high'):
            value,limit,unit,comparator=details.get('pulse_bpm'),config[key],'BPM','<' if key=='pulse_low' else '>'
        elif key=='oxygen_low':value,limit,unit,comparator=details.get('spo2_estimate'),config['oxygen_low'],'%','<'
        elif key=='school_wifi_lost':
            value=(details.get('ssid') or 'disconnected')+' | AP '+str(details.get('bssid') or 'none')
            limit=config['school_ssid']+' | APs '+(', '.join(config['school_bssids']) if config['school_bssids'] else 'any')
            unit,comparator='association','must match'
        elif key=='possible_fall':value,limit,unit,comparator='rule matched','impact + orientation + stillness','rule','matches'
        elif key=='health_unavailable':limit='usable resting optical signal'
        elif key=='gps_unavailable':limit='fresh valid GPS fix'
        elif key=='wifi_unavailable':limit='fresh association telemetry'
        return dict(value=value,limit=limit,unit=unit,comparator=comparator,
                    configured_s=hold,observed_s=round(elapsed,1))

    def configure(self,config):
        self.config=validate_config(config);self.pending.clear();self.recovering.clear()
        self.demo_center=None;self.outside_fixes=0

    def condition(self,key,state,message,now,hold,details=None,allow_trigger=True):
        if state is None:
            self.pending.pop(key,None);self.recovering.pop(key,None)
            return
        if state:
            self.recovering.pop(key,None)
            since=self.pending.setdefault(key,now)
            if key not in self.active and now-since>=hold and allow_trigger:
                self.sequence+=1
                event=dict(id=f'{self.boot_id}-{self.sequence}',kind=key,state='active',
                    alias=self.config['alias'],message=message,created_epoch=time.time(),updated_epoch=time.time(),
                    source='bracelet',details=details or {})
                event['trigger']=self.trigger_summary(key,details,hold,now-since)
                event['last_known_location']=copy.deepcopy(self.last_known_location)
                self.active[key]=event;self.changed.append(copy.deepcopy(event))
        else:
            self.pending.pop(key,None)
            if key in self.active:
                since=self.recovering.setdefault(key,now)
                if now-since>=self.config['recovery_seconds']:
                    event=self.active.pop(key);event.update(state='resolved',updated_epoch=time.time(),resolved_epoch=time.time())
                    self.changed.append(copy.deepcopy(event));self.recovering.pop(key,None)

    def wifi_presence(self,packet,now,monitor):
        wifi=packet.get('wifi',{})
        if not self.config['school_ssid']:
            self.status['wifi']='School Wi-Fi not configured'
            self.condition('school_wifi_lost',False,'',now,0);self.condition('wifi_unavailable',False,'',now,0)
            return self.status['wifi']
        fresh=wifi.get('known') is True and valid_number(wifi.get('age_seconds')) and wifi['age_seconds']<=5
        approved=(fresh and wifi.get('connected') is True and wifi.get('ssid')==self.config['school_ssid'] and
            (not self.config['school_bssids'] or str(wifi.get('bssid','')).lower() in self.config['school_bssids']))
        if not fresh:
            text='Wi-Fi state UNKNOWN — missing/stale association telemetry'
            if monitor:
                self.condition('school_wifi_lost',None,'',now,0)
                self.condition('wifi_unavailable',True,'Wi-Fi presence unavailable — location UNKNOWN',now,self.config['unavailable_seconds'])
        elif approved:
            text='Approved school Wi-Fi CONNECTED — network presence only, not physical-location proof'
            if monitor:
                self.condition('school_wifi_lost',False,'',now,0);self.condition('wifi_unavailable',False,'',now,0)
        else:
            text='NOT connected to approved school Wi-Fi — physical location UNKNOWN'
            if monitor:
                self.condition('wifi_unavailable',False,'',now,0)
                self.condition('school_wifi_lost',True,'School Wi-Fi lost/changed — possible out of range; check student; physical location UNKNOWN',
                    now,self.config['outside_seconds'],dict(ssid=wifi.get('ssid'),bssid=wifi.get('bssid'),
                    connected=wifi.get('connected'),network_presence_only=True))
        if not monitor:
            self.condition('school_wifi_lost',False,'',now,0);self.condition('wifi_unavailable',False,'',now,0)
        self.status['wifi']=text
        return text

    def update(self,packet,now=None):
        now=time.monotonic() if now is None else now
        self.changed=[];config=self.config
        if packet.get('demo'):
            return [],[],dict(boundary='DEMO sensor data: live boundary alarms suppressed',health='DEMO sensor data')
        if self.last_packet is not None and now-self.last_packet>2:
            self.pending.clear();self.recovering.clear();self.motion.clear()
        self.last_packet=now
        lat,lon=packet.get('lat'),packet.get('lon')
        gps_valid=valid_number(lat) and valid_number(lon) and -90<=lat<=90 and -180<=lon<=180 and packet.get('gps_tone')=='ok'
        key=(packet.get('utc'),lat,lon)
        new_fix=gps_valid and key!=self.gps_key
        if new_fix:self.gps_key=key;self.last_gps_change=now
        if new_fix:self.last_known_location=dict(latitude=lat,longitude=lon,observed_epoch=time.time(),gps_utc=packet.get('utc'))
        gps_valid=gps_valid and self.last_gps_change is not None and now-self.last_gps_change<=3
        use_wifi=config['boundary_enabled'] and (config['presence_mode']=='wifi' or
            (config['presence_mode']=='gps_wifi' and not gps_valid))
        wifi_status=self.wifi_presence(packet,now,use_wifi or (config['boundary_enabled'] and config['wifi_disconnect_alerts']))
        self.status['wifi_monitoring_enabled']=bool(use_wifi or (config['boundary_enabled'] and config['wifi_disconnect_alerts']))
        presence_code='unknown';presence_source='none';presence_demo=False
        if not config['boundary_enabled']:
            presence_code='disabled'
            self.outside_fixes=0
            self.status['boundary']='Disabled';self.condition('outside_boundary',False,'',now,0)
            self.condition('gps_unavailable',False,'',now,0)
        elif use_wifi:
            presence_source='wifi'
            presence_code=('wifi_connected' if wifi_status.startswith('Approved school Wi-Fi CONNECTED') else
                           'wifi_not_connected' if wifi_status.startswith('NOT connected') else 'unknown')
            self.outside_fixes=0;self.status['distance_m']=None
            self.status['boundary']=('GPS unavailable; Wi-Fi fallback: ' if config['presence_mode']=='gps_wifi' else 'Wi-Fi-only mode: ')+wifi_status
            self.condition('outside_boundary',None,'',now,0)
            self.condition('gps_unavailable',False,'',now,0)
        elif not gps_valid:
            self.outside_fixes=0;self.status['distance_m']=None
            self.status['boundary']='UNKNOWN — no fresh GPS fix; student location not established'
            self.condition('outside_boundary',None,'',now,0)
            self.condition('gps_unavailable',True,'GPS unavailable — school-boundary status UNKNOWN',now,config['unavailable_seconds'])
        else:
            presence_source='gps';presence_demo=config['boundary_mode']=='first_fix_demo'
            self.condition('gps_unavailable',False,'',now,0)
            if config['boundary_mode']=='first_fix_demo':
                if self.demo_center is None:self.demo_center=(lat,lon)
                center=self.demo_center;prefix='DEMO boundary'
            else:center=(config['latitude'],config['longitude']);prefix='School boundary'
            distance=distance_m(lat,lon,*center)
            outside=distance>config['radius_m']+config['margin_m']
            inside=distance<config['radius_m']-config['margin_m']
            presence_code='gps_outside' if outside else 'gps_inside' if inside else 'gps_margin'
            if outside and new_fix:self.outside_fixes+=1
            elif not outside:self.outside_fixes=0
            self.status['boundary']=f'{prefix}: {distance:.1f} m from centre · radius {config["radius_m"]} m'
            self.status['center']=list(center);self.status['distance_m']=round(distance,1)
            self.condition('outside_boundary',True if outside else False if inside else None,
                f'{prefix} exit — {distance:.0f} m from centre; check student location',now,config['outside_seconds'],
                dict(latitude=lat,longitude=lon,distance_m=round(distance,1),radius_m=config['radius_m'],demo=config['boundary_mode']=='first_fix_demo'),
                allow_trigger=self.outside_fixes>=3)
        self.status['presence']=dict(code=presence_code,source=presence_source,demo=presence_demo,
            reason=self.status['boundary'],last_known_location=copy.deepcopy(self.last_known_location))
        for sample in packet.get('imu_samples',[]):
            if len(sample.get('a',[]))==3 and len(sample.get('g',[]))==3:
                self.motion.append((now,math.sqrt(sum(v*v for v in sample['a'])),math.sqrt(sum(v*v for v in sample['g']))))
        while self.motion and now-self.motion[0][0]>2:self.motion.popleft()
        stationary=len(self.motion)>=20 and pstdev(v[1] for v in self.motion)<0.05 and max(v[2] for v in self.motion)<5
        quality=(packet.get('optical_contact') is True and stationary and valid_number(packet.get('heart_rate')) and
            (not config['oxygen_enabled'] or valid_number(packet.get('spo2'))) and
            valid_number(packet.get('pulse_correlation')) and packet['pulse_correlation']>=0.8 and
            valid_number(packet.get('pulse_signal_coherence')) and packet['pulse_signal_coherence']>=0.8 and
            valid_number(packet.get('pulse_amplitude')) and 0.05<=packet['pulse_amplitude']<=5 and
            all(valid_number(packet.get(k)) and 0<packet[k]<0.98*0x3FFFF for k in ('red','ir')))
        if not config['health_enabled']:
            self.status['health']='Disabled — select actual age and staff-approved limits'
            self.unusable_since=None
            for name in ('pulse_low','pulse_high','oxygen_low','health_unavailable'):self.condition(name,False,'',now,0)
        elif not quality:
            self.status['health']='UNKNOWN — no reliable resting optical reading; health not established'
            for name in ('pulse_low','pulse_high','oxygen_low'):self.condition(name,None,'',now,0)
            self.condition('health_unavailable',True,'Health monitoring unavailable — check contact/movement',now,config['unavailable_seconds'])
        else:
            self.status['health']='Experimental resting-reading checks active — verify any alarm independently'
            self.condition('health_unavailable',False,'',now,0)
            hr=packet.get('heart_rate');oxygen=packet.get('spo2')
            hr_text=f'{hr:.1f}' if valid_number(hr) else 'unavailable'
            oxygen_text=f'{oxygen:.1f}' if valid_number(oxygen) else 'unavailable'
            details=dict(pulse_bpm=hr,spo2_estimate=oxygen,experimental=True,age=config['age'],
                pulse_limits=[config['pulse_low'],config['pulse_high']],oxygen_limit=config['oxygen_low'],
                latitude=lat if gps_valid else None,longitude=lon if gps_valid else None)
            for name,condition,message in (
                ('pulse_low',hr<config['pulse_low'] if valid_number(hr) else None,f'Resting pulse estimate {hr_text} BPM below {config["pulse_low"]:g} — verify reading'),
                ('pulse_high',hr>config['pulse_high'] if valid_number(hr) else None,f'Resting pulse estimate {hr_text} BPM above {config["pulse_high"]:g} — verify reading'),
                ('oxygen_low',oxygen<config['oxygen_low'] if config['oxygen_enabled'] and valid_number(oxygen) else False if not config['oxygen_enabled'] else None,
                 f'Experimental SpO2 {oxygen_text}% below {config["oxygen_low"]:g}% — verify with validated device')):
                self.condition(name,condition,message,now,config['health_seconds'],details)
        if config['fall_enabled']:
            if self.fall is None:
                from sensor_ai import FallDetector
                self.fall=FallDetector()
            detected=False
            for sample in packet.get('imu_samples',[]):
                event=self.fall.update(sample)
                if event:
                    detected=True;self.condition('possible_fall',True,'Possible fall — check wearer/device',now,0,event)
            if not detected:self.condition('possible_fall',False,'',now,0)
        return copy.deepcopy(self.changed),copy.deepcopy(list(self.active.values())),copy.deepcopy(self.status)


class StaffInbox:
    def __init__(self):self.items={}
    def ingest(self,events):
        new=[]
        for event in events:
            if not isinstance(event,dict) or not event.get('id'):continue
            old=self.items.get(event['id'])
            if old and event.get('updated_epoch',0)<old.get('updated_epoch',0):continue
            value=dict(event,acknowledged=old.get('acknowledged',False) if old else False)
            if old:
                for key in ('acknowledged_by','acknowledged_epoch'):
                    if key in old:value[key]=old[key]
            self.items[event['id']]=value
            # Offline events still need review even if they recovered before replay.
            if old is None:new.append(value)
        return new
    def acknowledge_all(self,reviewer='Staff station'):
        for value in self.items.values():
            if not value.get('acknowledged'):
                value.update(acknowledged=True,acknowledged_by=reviewer,acknowledged_epoch=time.time())
    def unacknowledged(self):
        return [value for value in self.items.values() if not value.get('acknowledged')]
