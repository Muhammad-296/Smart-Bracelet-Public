"""Permanent logical bracelet identity. No hostname/network changes."""
import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path


def validate_device_id(value):
    value=str(value).strip().lower()
    if not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,63}',value):
        raise ValueError('Use a device ID such as bracelet-01, with letters, digits, dash or underscore.')
    return value


def bracelet_name(value):
    value=validate_device_id(value)
    return 'Bracelet-'+value[9:] if value.startswith('bracelet-') else value


def read_identity(directory):
    directory=Path(directory)
    path=directory/'bracelet_identity.json'
    if path.exists():
        raw=json.loads(path.read_text(encoding='utf-8'))
        device=validate_device_id(raw['device_id'])
        return dict(device_id=device,bracelet_name=bracelet_name(device),identity_source='pi_identity')
    cloud=directory/'cloud_device.json'
    if cloud.exists():
        raw=json.loads(cloud.read_text(encoding='utf-8'))
        device=validate_device_id(raw['device_id'])
        return dict(device_id=device,bracelet_name=bracelet_name(device),identity_source='legacy_cloud_config')
    return dict(device_id=None,bracelet_name='Unassigned Pi',identity_source='unassigned')


def assign_identity(directory,value):
    directory=Path(directory);device=validate_device_id(value)
    previous=read_identity(directory)
    if previous['device_id'] not in (None,device):
        raise ValueError('This Pi belongs to '+bracelet_name(previous['device_id'])+'. Use that bracelet profile; do not relabel queued data.')
    identity=dict(device_id=device,bracelet_name=bracelet_name(device))
    directory.mkdir(parents=True,exist_ok=True)
    temporary=None
    try:
        fd,temporary=tempfile.mkstemp(prefix='.identity-',dir=directory)
        with os.fdopen(fd,'w',encoding='utf-8') as stream:json.dump(identity,stream,indent=2)
        os.replace(temporary,directory/'bracelet_identity.json')
    finally:
        if temporary and os.path.exists(temporary):os.unlink(temporary)
    return identity


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--set-stdin',action='store_true');args=parser.parse_args()
    try:
        if args.set_stdin:
            request=json.load(sys.stdin);identity=assign_identity(Path.home(),request['device_id'])
        else:identity=read_identity(Path.home())
        print(json.dumps(identity))
    except (OSError,ValueError,KeyError,TypeError) as error:
        print('Identity setup failed: '+str(error),file=sys.stderr);sys.exit(1)
