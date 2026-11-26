"""Download verified labelled public datasets; train once, evaluate, retain models."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

SOURCES={
 'dsads.zip':('https://archive.ics.uci.edu/static/public/256/daily+and+sports+activities.zip','f42ad7744ecf14151c9fa3a86dfb5b24de9d7cb7ffe956ef5de242983459c77e',170800010),
 'butppg.zip':('https://physionet.org/static/published-projects/butppg/brno-university-of-technology-smartphone-ppg-database-2.0.0.zip','9b910fc884f63eca1c5d3a00c5710f838e0053dce94f8a02196bd0adc2ffa33c',90951417)}

def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()

def acceptable(report):
    train=set(report.get('train_subjects',[]));test=set(report.get('test_subjects',[]))
    return bool(train and test and not train&test and report.get('balanced_accuracy',0)>=.8 and report.get('accuracy',0)>report.get('majority_class_baseline',1))

def completed(out):
    try:
        state=json.loads((out/'first_setup_training.json').read_text(encoding='utf-8'))
        return state['version']==1 and state['activity_accepted'] and state['activity_sha256']==digest(out/'activity_public.json')
    except (OSError,ValueError,KeyError):return False

def main():
    p=argparse.ArgumentParser();p.add_argument('--data',default='public_data');p.add_argument('--output',default='public_models');p.add_argument('--force',action='store_true');p.add_argument('--check-only',action='store_true');args=p.parse_args()
    root=Path(__file__).resolve().parent;data=Path(args.data).resolve();out=Path(args.output).resolve()
    if args.check_only:raise SystemExit(0 if completed(out) else 2)
    if not args.force and completed(out):
        print('Verified first-time training already completed. Reusing saved model; no retraining.',flush=True);return
    data.mkdir(parents=True,exist_ok=True);out.mkdir(parents=True,exist_ok=True)
    for name,(url,expected,size) in SOURCES.items():
        path=data/name
        if not path.exists() or digest(path)!=expected:
            print('Downloading official dataset:',url,flush=True)
            tmp=data/(name+'.download')
            try:
                with urllib.request.urlopen(url,timeout=40) as response,tmp.open('wb') as f:
                    received=0;last=0
                    while True:
                        block=response.read(1024*1024)
                        if not block:break
                        received+=len(block)
                        if received>size+1024:raise ValueError('Dataset exceeds expected size')
                        f.write(block)
                        if received-last>=20*1024*1024:print(name,round(received/size*100),'%',flush=True);last=received
                if tmp.stat().st_size!=size or digest(tmp)!=expected:raise ValueError('Dataset checksum mismatch; active model preserved')
                tmp.replace(path)
            finally:
                if tmp.exists():tmp.unlink()
        print('Dataset checksum verified:',name,flush=True)
    with tempfile.TemporaryDirectory(prefix='candidate_',dir=out) as directory:
        candidate=Path(directory)
        subprocess.run([sys.executable,str(root/'train_public_models.py'),'--data',str(data),'--output',str(candidate)],check=True)
        report=json.loads((candidate/'activity_evaluation.json').read_text(encoding='utf-8'))
        if not acceptable(report):raise ValueError('Activity candidate failed acceptance; existing active model preserved')
        # Inference blocks the PPG candidate if it does not meet its own gate.
        ppg=json.loads((candidate/'ppg_quality_evaluation.json').read_text(encoding='utf-8'))
        for source in candidate.iterdir():
            if source.is_file():
                tmp=out/(source.name+'.new');shutil.copy2(source,tmp);tmp.replace(out/source.name)
    state=dict(version=1,completed_epoch=time.time(),activity_accepted=True,activity_sha256=digest(out/'activity_public.json'),
               activity_accuracy=report['accuracy'],activity_balanced_accuracy=report['balanced_accuracy'],
               ppg_accepted=ppg['balanced_accuracy']>=.75,source_hashes={k:v[1] for k,v in SOURCES.items()})
    (out/'ENABLED').write_text('Evaluated public activity model enabled; runtime applies PPG acceptance gate.\n',encoding='utf-8')
    (out/'first_setup_training.json').write_text(json.dumps(state,indent=2),encoding='utf-8')
    print('First-time training saved. Activity accepted; PPG '+('accepted' if state['ppg_accepted'] else 'rejected and disabled')+'. Pi boots reuse these files.',flush=True)

if __name__=='__main__':main()
