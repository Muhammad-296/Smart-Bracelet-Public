"""Upload an existing private device config over SSH without email setup."""
import argparse
import json
import re
import shlex
import subprocess
import sys
from pathlib import Path
from firebase_client import validate_firebase

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--host', required=True)
    parser.add_argument('--config',default=str(Path(__file__).resolve().parent/'private/firebase.pi.json'))
    args=parser.parse_args()
    host=args.host
    if not re.fullmatch(r'[A-Za-z0-9_-]+@[A-Za-z0-9_.:-]+',host):raise ValueError('Invalid SSH target')
    name=args.config
    config=validate_firebase(json.loads(Path(name).read_text(encoding='utf-8-sig')))
    config['enabled']=True
    code="import json,sys,os,tempfile;from pathlib import Path;from firebase_client import validate_firebase;c=validate_firebase(json.load(sys.stdin));os.umask(0o077);p=Path.home()/'cloud_device.json';f=tempfile.NamedTemporaryFile(mode='w',dir=p.parent,delete=False);json.dump(c,f);f.close();os.replace(f.name,p);print('Private upload configuration installed')"
    result=subprocess.run(['ssh','-T',host,'python3 -c '+shlex.quote(code)],input=json.dumps(config),text=True)
    if result.returncode:raise ValueError('SSH provisioning failed; check Pi address and update installation')
    print('Pi publisher reloads automatically. Open your configured dashboard.')

if __name__=='__main__':
    try:main()
    except (OSError,ValueError) as exc:print('Setup incomplete: '+str(exc));sys.exit(1)
