"""Firebase Realtime Database REST adapter using scoped Firebase Auth users.

No Admin SDK/service-account key is used on the Pi or staff clients.
"""
import hashlib
import json
import re
import ssl
import time
import urllib.parse
import urllib.request
import urllib.error
from email.utils import parsedate_to_datetime


def validate_firebase(config):
    value=dict(config);url=str(value.get('url','')).rstrip('/');p=urllib.parse.urlsplit(url)
    if (p.scheme!='https' or not p.hostname or not p.hostname.endswith(('.firebaseio.com','.firebasedatabase.app')) or
        p.username or p.password or p.query or p.fragment or p.path not in ('','/') or p.port not in (None,443)):
        raise ValueError('Use the exact HTTPS Firebase Realtime Database URL')
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',str(value.get('device_id',''))):raise ValueError('Invalid device ID')
    if not re.fullmatch(r'[A-Za-z0-9_-]{20,100}',str(value.get('api_key',''))):raise ValueError('Set the Firebase web API key')
    if not isinstance(value.get('refresh_token'),str) or not 20<=len(value['refresh_token'])<=4096:raise ValueError('Import the private Firebase user configuration')
    value.update(provider='firebase',url=url,enabled=bool(value.get('enabled',True)))
    return value


class FirebaseHTTP:
    def __init__(self,config):
        self.config=validate_firebase(config);self.id_token=None;self.expires=0;self.offset=0
        self.last_live_capture=None
        self.uploads=0;self.maintenance_error=None
        self.context=ssl.create_default_context()
    def _http(self,url,data=None,method='GET',form=False):
        payload=(urllib.parse.urlencode(data).encode() if form else json.dumps(data,allow_nan=False,separators=(',',':')).encode()) if data is not None else None
        request=urllib.request.Request(url,data=payload,method=method,headers={'Content-Type':'application/x-www-form-urlencoded' if form else 'application/json'})
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self,*args,**kwargs):return None
        opener=urllib.request.build_opener(NoRedirect,urllib.request.HTTPSHandler(context=self.context))
        try:
            with opener.open(request,timeout=8) as response:
                if response.headers.get('Date'):
                    self.offset=parsedate_to_datetime(response.headers['Date']).timestamp()-time.time()
                raw=response.read(2_000_001)
                if len(raw)>2_000_000:raise ValueError('Firebase response exceeds client limit')
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as exc:
            # Do not expose a URL containing an ID token through exception text.
            raise ValueError('Firebase rejected request (HTTP '+str(exc.code)+')') from None
    def authenticate(self):
        if self.id_token and time.monotonic()<self.expires:return
        result=self._http('https://securetoken.googleapis.com/v1/token?key='+self.config['api_key'],
            dict(grant_type='refresh_token',refresh_token=self.config['refresh_token']),method='POST',form=True)
        if self.config.get('uid') and result['user_id']!=self.config['uid']:raise ValueError('Firebase credential UID mismatch')
        self.id_token=result['id_token'];self.config['refresh_token']=result['refresh_token']
        self.expires=time.monotonic()+max(30,int(result['expires_in'])-120)
    def db(self,path,data=None,method='GET',query=None):
        self.authenticate();params=dict(query or {});params['auth']=self.id_token
        return self._http(self.config['url']+'/'+path+'.json?'+urllib.parse.urlencode(params),data,method)
    def request(self,path,data=None):
        parsed=urllib.parse.urlsplit(path);parts=parsed.path.strip('/').split('/')
        if len(parts)!=4 or parts[:2]!=['v1','devices'] or parts[2]!=self.config['device_id']:raise ValueError('Invalid Firebase adapter route')
        device=parts[2];operation=parts[3];root='devices/'+device
        now=time.time()+self.offset
        if operation=='telemetry' and data is not None:
            update={'last_seen_ms':{'.sv':'timestamp'}};ack=[];latest=None
            for item in data['packets']:
                packet=dict(item['packet']);captured=packet['captured_epoch'];uid=item['upload_id']
                if packet.get('device_id') not in (None,device):raise ValueError('Packet belongs to another bracelet')
                packet['device_id']=device
                key=f'{int(captured*1000):013d}_'+hashlib.sha256(uid.encode()).hexdigest()[:24]
                node=dict(captured_epoch=captured,received_ms={'.sv':'timestamp'},payload_json=json.dumps(packet,allow_nan=False,separators=(',',':')))
                update['packets/'+key]=node;ack.append(uid)
                if ('accel' in packet and abs(now-captured)<5
                        and (self.last_live_capture is None or captured>=self.last_live_capture)
                        and (latest is None or captured>=latest['captured_epoch'])):
                    latest=node
                for event in packet.get('bracelet_alert_events',[])+packet.get('bracelet_active_alerts',[]):
                    value=json.dumps(event,sort_keys=True,allow_nan=False,separators=(',',':'))
                    event_key=f"{int(event.get('updated_epoch',captured)*1000):013d}_"+hashlib.sha256(value.encode()).hexdigest()[:24]
                    update['events/'+event_key]=dict(event_json=value,received_ms={'.sv':'timestamp'})
            if latest is not None:update['latest']=latest
            try:
                self.db(root,update,'PATCH',dict(print='silent'))
            except ValueError as exc:
                if latest is None or str(exc) not in ('Firebase rejected request (HTTP 401)','Firebase rejected request (HTTP 403)'):
                    raise
                stored=self.db(root+'/latest') or {}
                stored_capture=stored.get('captured_epoch')
                if not isinstance(stored_capture,(int,float)) or stored_capture<=latest['captured_epoch']:
                    raise
                # A restarted uploader can have queued samples older than Firebase's latest.
                self.last_live_capture=stored_capture
                del update['latest']
                self.db(root,update,'PATCH',dict(print='silent'))
            if 'latest' in update:self.last_live_capture=latest['captured_epoch']
            self.uploads+=1
            if self.uploads%10==0:
                try:self.cleanup(root);self.maintenance_error=None
                except Exception as exc:self.maintenance_error='Firebase retention maintenance: '+type(exc).__name__
            return dict(acknowledged=ack)
        query=urllib.parse.parse_qs(parsed.query);after=query.get('after',[None])[0]
        if operation in ('stream','events'):
            collection='packets' if operation=='stream' else 'events';limit=10 if operation=='stream' else 100
            params=dict(orderBy=json.dumps('$key'))
            if after not in (None,'0'):
                if not re.fullmatch(r'[0-9]{13}_[a-f0-9]{24}',after):raise ValueError('Invalid Firebase cursor')
                params.update(startAt=json.dumps(after),limitToFirst=limit+1)
            else:params['limitToLast' if operation=='stream' else 'limitToFirst']=limit
            result=self.db(root+'/'+collection,query=params) or {};rows=[]
            now=time.time()+self.offset
            for key,value in sorted(result.items()):
                if after not in (None,'0') and key<=after:continue
                if operation=='stream':
                    captured=value['captured_epoch'];received=value['received_ms']/1000
                    rows.append(dict(id=key,age_seconds=max(now-captured,now-received),clock_skew=captured>now+5,packet=self.packet_identity(json.loads(value['payload_json']))))
                else:rows.append(dict(id=key,event=json.loads(value['event_json'])))
            if operation=='events':return dict(rows=rows)
            seen=self.db(root+'/last_seen_ms') or 0
            return dict(online=now-seen/1000<10,server_epoch=now,rows=rows)
        raise ValueError('Unsupported Firebase operation')

    def packet_identity(self,packet):
        packet=dict(packet)
        if packet.get('device_id') not in (None,self.config['device_id']):raise ValueError('Stored packet belongs to another bracelet')
        packet['device_id']=self.config['device_id'];return packet

    def cleanup(self,root):
        now=(time.time()+self.offset)*1000;update={}
        for name in ('packets','events'):
            rows=self.db(root+'/'+name,query=dict(orderBy=json.dumps('$key'),limitToFirst=25)) or {}
            for key,value in rows.items():
                old=(value['captured_epoch']*1000 < now-6*3600*1000) if name=='packets' else value['received_ms']<now-30*86400*1000
                if old:update[name+'/'+key]=None
        if update:self.db(root,update,'PATCH',dict(print='silent'))


def firebase_sign_in(api_key,email,password,create=False):
    method='signUp' if create else 'signInWithPassword'
    request=urllib.request.Request('https://identitytoolkit.googleapis.com/v1/accounts:'+method+'?key='+api_key,
        data=json.dumps(dict(email=email,password=password,returnSecureToken=True)).encode(),headers={'Content-Type':'application/json'})
    try:
        with urllib.request.urlopen(request,timeout=15) as response:return json.load(response)
    except urllib.error.HTTPError as exc:raise ValueError('Firebase account operation failed (HTTP '+str(exc.code)+'); check provider, existing account and password requirements') from None
