#!/usr/bin/python3 -I
"""Root-owned, narrowly scoped NetworkManager helper. Requests arrive via stdin.

Installed as /usr/local/sbin/stem-wifi-helper by the Pi installer. Never import
modules from the user's writable dashboard directory when running as root.
"""
import contextlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import uuid

STATE=Path('/var/lib/stem-wifi')
PROFILES=Path('/etc/NetworkManager/system-connections')
HELPER='/usr/local/sbin/stem-wifi-helper'


def run(args,timeout=15):
    result=subprocess.run(args,capture_output=True,text=True,timeout=timeout,
                          env=dict(os.environ,LC_ALL='C'))
    if result.returncode:
        # Never echo a command/output that might contain credentials.
        raise ValueError('Network operation failed ('+args[0]+', exit '+str(result.returncode)+')')
    return result.stdout.strip()


def split_escaped(line):
    result=[];part='';escape=False
    for char in line:
        if escape:part+=char;escape=False
        elif char=='\\':escape=True
        elif char==':':result.append(part);part=''
        else:part+=char
    result.append(part)
    return result


def interface(value):
    if not isinstance(value,str) or not re.fullmatch(r'[a-zA-Z][a-zA-Z0-9_.-]{0,15}',value):
        raise ValueError('Invalid network interface')
    return value


def validate_request(value):
    ssid=value.get('ssid','');password=value.get('password','');security=value.get('security')
    if not isinstance(ssid,str) or not 1<=len(ssid.encode('utf-8'))<=32 or any(ord(c)<32 for c in ssid):
        raise ValueError('SSID must be 1-32 UTF-8 bytes without control characters')
    if security not in ('wpa-psk','sae'):raise ValueError('Choose WPA2 Personal or WPA3 Personal')
    if not isinstance(password,str) or not all(32<=ord(c)<=126 for c in password):
        raise ValueError('Use the shared Wi-Fi password supplied by school IT')
    if not (8<=len(password)<=63 or (security=='wpa-psk' and re.fullmatch(r'[a-fA-F0-9]{64}',password))):
        raise ValueError('Password must contain 8-63 characters (or a WPA2 64-digit hex key)')
    return dict(ssid=ssid,password=password,security=security,interface=interface(value.get('interface','wlan0')),
                hidden=bool(value.get('hidden',False)))


def key_value(value):
    # GLib keyfile escaping; SSID leading/trailing spaces are significant.
    return ''.join('\\s' if c==' ' else '\\\\' if c=='\\' else c for c in value)


def profile_text(request,ident):
    r=validate_request(request)
    return ('[connection]\nid=STEM school '+ident[:8]+'\nuuid='+ident+'\ntype=wifi\n'
        'interface-name='+r['interface']+'\nautoconnect=false\nautoconnect-priority=100\n\n'
        '[wifi]\nmode=infrastructure\nssid='+key_value(r['ssid'])+'\nhidden='+str(r['hidden']).lower()+'\n\n'
        '[wifi-security]\nkey-mgmt='+r['security']+'\npsk='+key_value(r['password'])+'\n'+
        ('pmf=3\n' if r['security']=='sae' else '')+
        '\n[ipv4]\nmethod=auto\n\n[ipv6]\nmethod=auto\n')


def write_state(value):
    path=STATE/'job.json';tmp=STATE/'job.tmp'
    tmp.write_text(json.dumps(value),encoding='utf-8');os.chmod(tmp,0o600);tmp.replace(path)


def read_state():
    try:return json.loads((STATE/'job.json').read_text(encoding='utf-8'))
    except FileNotFoundError:return {}


def active_uuid(iface):
    value=run(['nmcli','-g','GENERAL.CON-UUID','device','show',iface])
    return value if re.fullmatch(r'[a-fA-F0-9-]{36}',value) else None


def scan(iface):
    text=run(['nmcli','-t','-e','yes','-f','SSID,BSSID,SIGNAL,SECURITY','device','wifi','list',
              'ifname',iface,'--rescan','yes'],timeout=25)
    networks=[]
    for line in text.splitlines():
        parts=split_escaped(line)
        if len(parts)==4:
            networks.append(dict(ssid=parts[0],bssid=parts[1],signal=parts[2],security=parts[3]))
    return dict(ok=True,networks=networks)


def stage(request):
    if pending_device_action():raise ValueError('A device action is pending; cancel it before changing Wi-Fi')
    r=validate_request(request);previous=read_state()
    if previous.get('phase') in ('scheduled','switching','awaiting_confirmation'):
        raise ValueError('A Wi-Fi change is pending. Confirm it or wait for rollback before retrying.')
    old=active_uuid(r['interface'])
    if not old:raise ValueError('No active connection to restore. Connect the Pi to its hotspot first.')
    ident=str(uuid.uuid4());jobid=uuid.uuid4().hex
    path=PROFILES/('stem-school-'+ident+'.nmconnection')
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'w',encoding='utf-8') as stream:stream.write(profile_text(r,ident))
    loaded=False
    try:
        run(['nmcli','connection','load',str(path)]);loaded=True
        job=dict(id=jobid,uuid=ident,old_uuid=old,interface=r['interface'],ssid=r['ssid'],
            phase='scheduled',created_epoch=time.time(),deadline_epoch=time.time()+180,
            message='Switch scheduled; reconnect and confirm within 180 seconds')
        write_state(job)
        # Independent rollback timer survives the SSH connection and switch process.
        run(['systemd-run','--quiet','--unit=stem-wifi-rollback-'+jobid,'--on-active=180s',HELPER,'rollback',jobid])
        run(['systemd-run','--quiet','--unit=stem-wifi-switch-'+jobid,'--on-active=4s',HELPER,'apply',jobid])
        return dict(ok=True,job=job)
    except Exception:
        if loaded:
            with contextlib.suppress(Exception):run(['nmcli','connection','delete','uuid',ident])
        else:path.unlink(missing_ok=True)
        write_state(dict(id=jobid,phase='failed',message='Wi-Fi setup could not be scheduled'))
        raise


def apply(job):
    job.update(phase='switching',message='Joining school Wi-Fi');write_state(job)
    try:
        run(['nmcli','--wait','40','connection','up','uuid',job['uuid'],'ifname',job['interface']],timeout=45)
        job.update(phase='awaiting_confirmation',message='Connected locally; GUI must confirm through the school network')
        write_state(job)
    except Exception:
        rollback(job)


def rollback(job):
    if job.get('phase')=='confirmed':return
    with contextlib.suppress(Exception):run(['nmcli','connection','modify','uuid',job['uuid'],'connection.autoconnect','no'])
    try:
        run(['nmcli','--wait','40','connection','up','uuid',job['old_uuid'],'ifname',job['interface']],timeout=45)
        job.update(phase='rolled_back',message='Previous network restored; school switch was not confirmed')
    except Exception:job.update(phase='rollback_failed',message='Could not restore previous network; check hotspot or use Pi console/Ethernet')
    write_state(job)


def confirm(request):
    job=read_state()
    if request.get('id')!=job.get('id') or job.get('phase') not in ('awaiting_confirmation','confirmed'):
        raise ValueError('This Pi has no matching Wi-Fi change awaiting confirmation')
    if time.time()>job['deadline_epoch'] and job['phase']!='confirmed':raise ValueError('Confirmation expired; rollback is due')
    if active_uuid(job['interface'])!=job['uuid']:raise ValueError('School profile is not active on this Pi')
    run(['nmcli','connection','modify','uuid',job['uuid'],'connection.autoconnect','yes'])
    job.update(phase='confirmed',message='School Wi-Fi confirmed; automatic connection enabled');write_state(job)
    with contextlib.suppress(Exception):run(['systemctl','stop','stem-wifi-rollback-'+job['id']+'.timer'])
    return dict(ok=True,job=job)


def dispatch(request):
    action=request.get('action')
    if action=='scan':return scan(interface(request.get('interface','wlan0')))
    if action=='stage':return stage(request)
    if action=='confirm':return confirm(request)
    if action=='status':return dict(ok=True,job=read_state())
    if action=='inspect':
        import socket
        iface=interface(request.get('interface','wlan0'))
        return dict(ok=True,device_status=dict(hostname=socket.gethostname(),
            addresses=run(['nmcli','-g','IP4.ADDRESS','device','show',iface]).splitlines(),
            interface=iface,profile_uuid=active_uuid(iface),
            service=run(['systemctl','show','stem-bracelet.service','--property=ActiveState','--value'])))
    if action=='device':return device_action(request)
    if action=='cancel_device':
        value=pending_device_action()
        if not value or time.time()>=value['execute_epoch']:raise ValueError('No device action remains safely cancellable')
        run(['systemctl','stop',value['unit']+'.timer'])
        (STATE/'device-action.json').unlink(missing_ok=True)
        return dict(ok=True,device_cancelled=True,message='Scheduled device timer cancelled; check live heartbeat')
    raise ValueError('Unsupported Wi-Fi action')


def device_action(request):
    command=request.get('command')
    if command not in ('shutdown','reboot','restart_service') or request.get('confirmed') is not True:
        raise ValueError('Choose and confirm a supported device action')
    job=read_state()
    if job.get('phase') in ('scheduled','switching','awaiting_confirmation'):
        raise ValueError('Finish or roll back the pending Wi-Fi handover before a device action')
    if pending_device_action():raise ValueError('A device action is already pending')
    target={'shutdown':['poweroff'],'reboot':['reboot'],'restart_service':['restart','stem-bracelet.service']}[command]
    # Separate transient unit survives SSH disconnection and returns an ACK first.
    unit='stem-device-'+uuid.uuid4().hex
    run(['systemd-run','--quiet','--unit='+unit,'--on-active=8s',
         '--timer-property=AccuracySec=1s','/usr/bin/systemctl']+target)
    (STATE/'device-action.json').write_text(json.dumps(dict(unit=unit,command=command,execute_epoch=time.time()+8,
        expires_epoch=time.time()+120,boot_id=boot_id())),encoding='utf-8')
    return dict(ok=True,device_action=command,execute_epoch=time.time()+8,
                message='Device action scheduled; loss of contact does not prove completion')


def boot_id():
    try:return Path('/proc/sys/kernel/random/boot_id').read_text().strip()
    except OSError:return 'unknown'


def pending_device_action():
    try:
        value=json.loads((STATE/'device-action.json').read_text(encoding='utf-8'))
        return value if value['expires_epoch']>time.time() and value['boot_id']==boot_id() else None
    except FileNotFoundError:return None


def main():
    if os.geteuid()!=0:raise ValueError('Run UPDATE_PI.cmd to install the restricted Wi-Fi helper')
    os.umask(0o077);STATE.mkdir(mode=0o700,exist_ok=True)
    import fcntl
    with (STATE/'lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if len(sys.argv)>1:
            if len(sys.argv)!=3 or sys.argv[1] not in ('apply','rollback') or not re.fullmatch(r'[0-9a-f]{32}',sys.argv[2]):
                raise ValueError('Invalid internal operation')
            job=read_state()
            if job.get('id')!=sys.argv[2]:return
            if sys.argv[1]=='apply' and job.get('phase')=='scheduled':apply(job)
            elif sys.argv[1]=='rollback':rollback(job)
        else:
            data=sys.stdin.buffer.read(8193)
            if len(data)>8192:raise ValueError('Request too large')
            print(json.dumps(dispatch(json.loads(data))),flush=True)


if __name__=='__main__':
    try:main()
    except Exception as exc:
        print(json.dumps(dict(ok=False,error=str(exc) if isinstance(exc,ValueError) else 'Wi-Fi operation failed; check Pi service')),flush=True)
        sys.exit(1)
