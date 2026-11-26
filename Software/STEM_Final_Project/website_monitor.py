"""Website-configured deterministic alerts and opt-in trained activity on Pi."""
import json
import math
import threading
import time
import uuid
from pathlib import Path

PULSE_MIN_HOLD_S=0    # immediate alarm when pulse > limit (or after configured pulse_hold_s)
PULSE_GAP_GRACE_S=5   # a brief missing estimate (finger still on) keeps, not restarts, the high-pulse timer
DEFAULTS=dict(schema=1,pulse_limit=80,pulse_hold_s=0,boundary_enabled=False,lat=0,lon=0,radius_m=30,boundary_hold_s=0,wifi_enabled=False,wifi_ssid="",wifi_loss_hold_s=8,boundary_shape="square",square_side_m=50,gps_loss_s=45)
def finite(x):return isinstance(x,(float,int)) and not isinstance(x,bool) and math.isfinite(x)
def pulse_hold_seconds(c):
    """Effective pulse hold: saved value, but never shorter than PULSE_MIN_HOLD_S."""
    value=c.get('pulse_hold_s')
    return max(PULSE_MIN_HOLD_S,value if finite(value) else 0)
def validate(value):
    if isinstance(value,dict):value=dict(DEFAULTS,**dict(value,boundary_shape=value.get('boundary_shape','circle')))
    if not isinstance(value,dict) or value.get('schema')!=1 or not isinstance(value.get('boundary_enabled'),bool):raise ValueError('Invalid website settings')
    for k,a,b in [('pulse_limit',30,240),('pulse_hold_s',0,300),('boundary_hold_s',0,300),('lat',-90,90),('lon',-180,180),('radius_m',5,50000),('wifi_loss_hold_s',0,300),('square_side_m',.1,100000),('gps_loss_s',30,60)]:
        if not finite(value.get(k)) or not a<=value[k]<=b:raise ValueError('Invalid '+k)
    if not isinstance(value['wifi_enabled'],bool) or not isinstance(value['wifi_ssid'],str) or len(value['wifi_ssid'].encode('utf-8'))>32 or (value['wifi_enabled'] and not value['wifi_ssid']):raise ValueError('Invalid approved school Wi-Fi')
    if value['boundary_shape'] not in ('circle','square'):raise ValueError('Invalid boundary shape')
    return {k:value[k] for k in DEFAULTS}
def distance(a,b,c,d):
    r=math.pi/180;x=math.sin((c-a)*r/2)**2+math.cos(a*r)*math.cos(c*r)*math.sin((d-b)*r/2)**2
    return 6371000*2*math.asin(math.sqrt(min(1,max(0,x))))

def boundary_metrics(c,lat,lon):
    metres=distance(c['lat'],c['lon'],lat,lon)
    north=(lat-c['lat'])*math.pi/180*6371000
    delta=(lon-c['lon']+180)%360-180
    east=delta*math.pi/180*6371000*math.cos(c['lat']*math.pi/180)
    square=c['boundary_shape']=='square';limit=c['square_side_m']/2 if square else c['radius_m']
    value=max(abs(north),abs(east)) if square else metres
    return dict(distance_m=metres,value=value,limit=limit,outside=value>limit,experimental=square and c['square_side_m']<5)

class Monitor:
    def __init__(self,root,start_thread=True):
        self.root=Path(root);self.settings=dict(DEFAULTS);self.error=None;self.lock=threading.Lock();self.stop=threading.Event()
        self.starts={};self.active={};self.last=None;self.gps_zero_since=None;self.pulse_gap_since=None;self.thread=None;self.analytics=None;self.ai_error=None
        try:
            from sensor_ai import SensorAnalytics
            self.analytics=SensorAnalytics(self.root/'models')
        except Exception as exc:self.ai_error=type(exc).__name__
        try:self.settings=validate(json.loads((self.root/'bracelet_state/website-settings.json').read_text()))
        except (OSError,ValueError,TypeError):pass
        if start_thread:
            self.thread=threading.Thread(target=self.sync,daemon=True);self.thread.start()
    def sync(self):
        while not self.stop.is_set():
            try:
                from firebase_client import FirebaseHTTP
                c=json.loads((self.root/'cloud_device.json').read_text())
                if c.get('provider')=='firebase' and c.get('enabled'):
                    value=FirebaseHTTP(c).db('devices/'+c['device_id']+'/settings')
                    if value:
                        settings=validate(value)
                        path=self.root/'bracelet_state/website-settings.json';path.parent.mkdir(exist_ok=True)
                        tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(settings));tmp.replace(path)
                        with self.lock:self.settings=settings;self.error=None
            except FileNotFoundError:pass
            except Exception as exc:
                with self.lock:self.error='Website settings sync: '+type(exc).__name__
            self.stop.wait(15)
    def update(self,packet,now=None):
        t=time.monotonic() if now is None else now
        with self.lock:c=dict(self.settings);error=self.error
        if self.last is not None and t-self.last>5:self.starts={};self.gps_zero_since=None;self.pulse_gap_since=None
        self.last=t
        events=[];motion=str(packet.get('motion_status',''));optical=str(packet.get('optical_status',''))
        gps_connected=packet.get('gps_connected')
        if not isinstance(gps_connected,bool):
            gps_connected=False if packet.get('gps_tone')=='error' else True if packet.get('gps_status') else None
        satellites=packet.get('satellites')
        satellite_count_known=gps_connected is True and finite(satellites)
        zero_sat=satellite_count_known and satellites==0
        if zero_sat:
            if self.gps_zero_since is None:self.gps_zero_since=t
        else:self.gps_zero_since=None
        zero_elapsed=t-self.gps_zero_since if self.gps_zero_since is not None else 0
        gps_ok=gps_connected is True and not zero_sat and packet.get('gps_tone')=='ok' and finite(packet.get('lat')) and finite(packet.get('lon')) and abs(packet['lat'])<=90 and abs(packet['lon'])<=180
        if gps_ok:gps_state='position_fix'
        elif gps_connected is False:gps_state='disconnected'
        elif gps_connected is None:gps_state='unknown'
        elif zero_sat and zero_elapsed>=c['gps_loss_s']:gps_state='signal_lost'
        elif zero_sat or not satellite_count_known:gps_state='searching'
        else:gps_state='no_fix'
        geometry=boundary_metrics(c,packet['lat'],packet['lon']) if gps_ok and c['boundary_enabled'] else None
        metres=geometry['distance_m'] if geometry else None
        wifi=packet.get('wifi') or {}
        wifi_known=wifi.get('known') is True and isinstance(wifi.get('connected'),bool) and finite(wifi.get('age_seconds')) and 0<=wifi['age_seconds']<=6
        presence_known=not packet.get('demo') and wifi_known and gps_connected is not None
        presence='unknown'
        if presence_known and wifi['connected'] is gps_connected:
            presence='in_school' if gps_connected else 'student_out'
        contact=optical.startswith('Connected') and packet.get('optical_contact') is True
        hr=packet.get('heart_rate')
        pulse_ok=packet.get('pulse_provisional') is not True and contact and finite(hr)
        pulse_hold=pulse_hold_seconds(c);pulse_grace=False
        if pulse_ok:self.pulse_gap_since=None
        elif contact and 'website_pulse' in self.starts:
            if self.pulse_gap_since is None:self.pulse_gap_since=t
            pulse_grace=t-self.pulse_gap_since<=PULSE_GAP_GRACE_S
        else:self.pulse_gap_since=None
        # <= limit: never a pulse alarm. > limit: alarm only after staying high for pulse_hold seconds.
        cases=[
            ('website_pulse',pulse_ok or pulse_grace,hr>c['pulse_limit'] if pulse_ok else pulse_grace,pulse_hold,hr,c['pulse_limit'],f"Pulse stayed above custom limit for {pulse_hold:g}s"),
            ('website_student_out',presence_known,presence=='student_out',c['wifi_loss_hold_s'],None,None,'Student out · both Wi-Fi and GPS are disconnected'),
            ('website_gps_loss',satellite_count_known,zero_sat,c['gps_loss_s'],zero_elapsed,c['gps_loss_s'],f"GPS signal lost · zero satellites for {c['gps_loss_s']:g} seconds"),
        ]
        for kind,known,trigger,hold,value,limit,message in cases:
            if not known or not trigger:
                self.starts.pop(kind,None)
                if kind in self.active:
                    e=self.active.pop(kind);e=dict(e,state='recovered' if known else 'unknown',updated_epoch=time.time(),message=e['message']+(' [condition ended]' if known else ' [current evidence unavailable]'));events.append(e)
                continue
            self.starts.setdefault(kind,t)
            if t-self.starts[kind]>=hold and kind not in self.active and (kind!='website_pulse' or pulse_ok):
                duration=t-self.starts[kind]
                if kind=='website_pulse':message+=f': {value:.1f} BPM > {limit:g} BPM · {duration:.1f}s'
                e=dict(id=uuid.uuid4().hex,kind=kind,state='active',updated_epoch=time.time(),value=value,limit=limit,duration_s=duration,message=message,source='pi_website_rules',location={'lat':packet.get('lat'),'lon':packet.get('lon')} if gps_ok else None)
                self.active[kind]=e;events.append(e)
        pulse_elapsed=t-self.starts['website_pulse'] if 'website_pulse' in self.starts else 0
        pulse_state=('alarm' if 'website_pulse' in self.active else 'paused' if pulse_grace else 'counting' if 'website_pulse' in self.starts
                     else 'normal' if pulse_ok else 'acquiring' if contact else 'no_reading')
        pulse_status=dict(state=pulse_state,elapsed_s=round(pulse_elapsed,1),hold_s=pulse_hold,limit=c['pulse_limit'],bpm=hr if pulse_ok else None)
        school_label={'in_school':'In school','student_out':'Student out'}.get(presence,'Unknown')
        status=dict(settings=c,settings_error=error,pulse=pulse_status,pulse_high_elapsed_s=round(pulse_elapsed,1),school_label=school_label,gps_state=gps_state,gps_zero_elapsed_s=zero_elapsed,presence=presence,evidence='wifi_and_gps' if presence!='unknown' else 'none',distance_m=metres,experimental=bool(geometry and geometry['experimental']),boundary_shape=c['boundary_shape'],motion_connected=motion.startswith('Connected'),optical_connected=optical.startswith('Connected'),gps_connected=gps_connected)
        ai=dict(activity='Unavailable',mode='Activity inference unavailable',errors=[self.ai_error] if self.ai_error else [])
        if self.analytics:
            try:
                ai,_,motion_events=self.analytics.update(packet,now=t);ai=dict(ai,errors=self.analytics.model_errors)
                for candidate in motion_events:
                    if candidate.get('kind')=='possible_fall':events.append(dict(candidate,id=uuid.uuid4().hex,state='review_required',updated_epoch=time.time(),source='imu_rule',message='Possible fall from IMU pattern; unverified, review required. MPU does not determine geographical presence.'))
            except Exception as exc:ai['errors']=[type(exc).__name__]
        return events,list(self.active.values()),status,ai
    def close(self):self.stop.set()

