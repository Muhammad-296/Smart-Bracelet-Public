"""HTTPS cloud transport shared by Pi and Windows; standard library only."""
import json
import re
import ssl
import urllib.parse
import urllib.request


def validate_cloud(config):
    if config.get('provider')=='firebase':
        from firebase_client import validate_firebase
        return validate_firebase(config)
    value=dict(config)
    url=str(value.get('url','')).rstrip('/');parts=urllib.parse.urlsplit(url)
    if any(ord(c)<=32 for c in url):raise ValueError('Cloud URL must not contain whitespace or control characters')
    try:port=parts.port
    except ValueError:raise ValueError('Invalid cloud port')
    if port is not None and not 1<=port<=65535:raise ValueError('Invalid cloud port')
    if parts.username or parts.password or parts.query or parts.fragment or parts.path not in ('','/'):
        raise ValueError('Enter an HTTPS server origin without credentials, path or query')
    if not parts.hostname or parts.scheme not in ('https','http'):
        raise ValueError('Set the HTTPS cloud URL')
    if parts.scheme!='https' and parts.hostname not in ('127.0.0.1','localhost','::1'):
        raise ValueError('HTTPS is required except for loopback-only local demonstrations')
    if not re.fullmatch(r'[a-zA-Z0-9_-]{1,64}',str(value.get('device_id',''))):raise ValueError('Invalid device ID')
    if not isinstance(value.get('token'),str) or not 32<=len(value['token'])<=256 or any(ord(c)<33 for c in value['token']):
        raise ValueError('Load the private provisioned token; do not use a Wi-Fi password')
    value.update(url=url,enabled=bool(value.get('enabled',True)))
    return value


class CloudHTTP:
    def __new__(cls,config):
        if cls is CloudHTTP and config.get('provider')=='firebase':
            from firebase_client import FirebaseHTTP
            return FirebaseHTTP(config)
        return super().__new__(cls)
    def __init__(self,config):
        self.config=validate_cloud(config)
        self.context=ssl.create_default_context(cafile=self.config.get('ca_file') or None)
    def request(self,path,data=None):
        payload=json.dumps(data,allow_nan=False,separators=(',',':')).encode('utf-8') if data is not None else None
        request=urllib.request.Request(self.config['url']+path,data=payload,
            headers={'Authorization':'Bearer '+self.config['token'],'Content-Type':'application/json'},method='POST' if data is not None else 'GET')
        # Never follow redirects with a device or staff credential.
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self,*args,**kwargs):return None
        opener=urllib.request.build_opener(NoRedirect,urllib.request.HTTPSHandler(context=self.context))
        with opener.open(request,timeout=5) as response:
            raw=response.read(2_000_001)
            if len(raw)>2_000_000:raise ValueError('Cloud response too large')
            return json.loads(raw)
