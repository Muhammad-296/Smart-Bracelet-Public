"""Download public archives, train both models, evaluate subject-held-out data.
Usage: python train_public_models.py --data public_data --output public_models
Training requires numpy. Runtime uses only the standard library.
"""
import argparse
import csv
import hashlib
import io
import json
import re
import urllib.request
import zipfile
from pathlib import Path
import numpy as np
from public_model_runtime import ppg_features, PPG_FEATURES
from sensor_ai import MOTION_FEATURES

URLS={
 'dsads.zip':'https://archive.ics.uci.edu/static/public/256/daily+and+sports+activities.zip',
 'butppg.zip':'https://physionet.org/static/published-projects/butppg/brno-university-of-technology-smartphone-ppg-database-2.0.0.zip'}
MAPPING={1:'stationary',2:'stationary',3:'stationary',4:'stationary',7:'stationary',
         5:'walking',6:'walking',9:'walking',10:'walking',11:'walking',12:'running'}


def motion_features(a,g):
    # Dataset 25 Hz -> same 4-second, 50 Hz feature contract as the live GUI.
    t=np.arange(200)/50
    a=np.array([np.interp(t,np.arange(len(a))/25,a[:,j]) for j in range(3)]).T/9.80665
    g=np.array([np.interp(t,np.arange(len(g))/25,g[:,j]) for j in range(3)]).T*180/np.pi
    mag=np.linalg.norm(a,axis=1)
    candidates=[]
    for lag in range(int(50/3.5),min(len(mag)//2,int(50/.6))):
        v=np.corrcoef(mag[:-lag],mag[lag:])[0,1] if np.std(mag[:-lag])>1e-12 and np.std(mag[lag:])>1e-12 else 0
        candidates.append((float(v),50/lag))
    strongest=max(v for v,_ in candidates)
    periodicity,cadence=max((p for p in candidates if p[0]>=strongest-.03),key=lambda p:p[1])
    return [float(mag.mean()),float(mag.std()),float(mag.min()),float(mag.max()),
            float(np.sqrt(np.mean(np.sum(g*g,axis=1)))),
            float(np.sqrt(np.mean(np.sum((np.diff(a,axis=0)*50)**2,axis=1)))),cadence,max(0,periodicity)]


def activity_rows(path):
    cache=path.with_suffix('.features.npz')
    if cache.exists():
        d=np.load(cache);return d['X'],d['y'],d['groups'],d['ids']
    X=[];y=[];groups=[];ids=[]
    with zipfile.ZipFile(path) as z:
        for n in sorted(z.namelist()):
            m=re.fullmatch(r'data/a(\d+)/p(\d+)/s(\d+)\.txt',n)
            if not m:continue
            act,person,segment=map(int,m.groups())
            a=np.loadtxt(z.open(n),delimiter=',')
            for arm,start in [('RA',9),('LA',18)]:
                X.append(motion_features(a[:,start:start+3],a[:,start+3:start+6]))
                y.append(MAPPING.get(act,'other'));groups.append(person);ids.append(n+':'+arm)
            if len(X)%2400==0:print('Motion windows:',len(X),flush=True)
    np.savez_compressed(cache,X=X,y=y,groups=groups,ids=ids)
    return np.array(X),np.array(y),np.array(groups),np.array(ids)


def optical_rows(path):
    cache=path.with_suffix('.features.npz')
    if cache.exists():
        d=np.load(cache);return d['X'],d['y'],d['groups'],d['ids'],d['skipped'].tolist()
    X=[];y=[];groups=[];ids=[];skipped=[]
    with zipfile.ZipFile(path) as z:
        annotation=next(n for n in z.namelist() if n.endswith('/quality-hr-ann.csv'))
        root=annotation.rsplit('/',1)[0]+'/'
        for row in csv.DictReader(io.StringIO(z.read(annotation).decode('utf-8-sig'))):
            ident=row['ID'];base=root+ident+'/'+ident+'_PPG'
            lines=z.read(base+'.hea').decode().splitlines()
            header=lines[0].split();channels=int(header[1]);rate=float(header[2]);samples=int(header[3])
            # Early release records encode 300 samples as 300 channels with one sample.
            # Exclude rather than silently reinterpret malformed WFDB records.
            if channels not in (1,3) or samples!=300 or rate!=30:
                skipped.append(ident);continue
            spec=lines[1].split()
            if spec[1]!='16':raise ValueError('Unexpected WFDB encoding: '+ident)
            scale=re.fullmatch(r'([\d.eE+\-]+)\(([-\d.]+)\)/.*',spec[2])
            if not scale:raise ValueError('Unexpected WFDB gain: '+ident)
            gain,baseline=map(float,scale.groups())
            raw=np.frombuffer(z.read(base+'.dat'),dtype='<i2').reshape(samples,channels)
            # R camera channel, never manufacture a matching IR channel.
            values=(raw[:,0].astype(float)-baseline)/gain
            f=ppg_features(values.tolist(),30)
            X.append([f[k] for k in PPG_FEATURES]);y.append('usable_waveform' if row['Quality']=='1' else 'poor_waveform')
            groups.append(ident[:3]);ids.append(ident)
            if len(X)%500==0:print('PPG recordings:',len(X),flush=True)
    np.savez_compressed(cache,X=X,y=y,groups=groups,ids=ids,skipped=skipped)
    return np.array(X),np.array(y),np.array(groups),np.array(ids),skipped


def build_forest(X,y,classes):
    """Seeded bootstrap forest, randomized feature/threshold CART splits.

    Balanced per-class bootstrap, 60 trees, depth 10, minimum leaf 8.
    NumPy-only implementation avoids native SciPy dependencies on Windows.
    """
    rng=np.random.default_rng(42);encoded=np.array([classes.index(v) for v in y]);trees=[]
    pools=[np.flatnonzero(encoded==i) for i in range(len(classes))]
    count=min(1200,max(len(pool) for pool in pools))
    for number in range(60):
        sampled=np.concatenate([rng.choice(pool,count,replace=True) for pool in pools])
        tree=dict(left=[],right=[],feature=[],threshold=[],value=[])
        def node(indices,depth):
            pos=len(tree['left']);hist=np.bincount(encoded[indices],minlength=len(classes))
            tree['left'].append(-1);tree['right'].append(-1);tree['feature'].append(-1);tree['threshold'].append(0.)
            tree['value'].append((hist/hist.sum()).tolist())
            if depth>=10 or len(indices)<16 or np.count_nonzero(hist)==1:return pos
            best=None;cost=float(len(indices))
            for feature in rng.choice(X.shape[1],max(1,int(np.sqrt(X.shape[1]))),replace=False):
                values=X[indices,feature]
                lo,hi=np.min(values),np.max(values)
                if hi-lo<1e-12:continue
                for threshold in rng.uniform(lo,hi,16):
                    mask=values<=threshold;nl=int(mask.sum());nr=len(mask)-nl
                    if min(nl,nr)<8:continue
                    left=np.bincount(encoded[indices[mask]],minlength=len(classes));right=hist-left
                    score=nl-float(left@left)/nl+nr-float(right@right)/nr
                    if score<cost:cost=score;best=(int(feature),float(threshold),mask)
            if best is None:return pos
            feature,threshold,mask=best
            tree['feature'][pos]=feature;tree['threshold'][pos]=threshold
            tree['left'][pos]=node(indices[mask],depth+1);tree['right'][pos]=node(indices[~mask],depth+1)
            return pos
        node(sampled,0);trees.append(tree)
        if (number+1)%20==0:print('Forest trees:',number+1,flush=True)
    return trees


def fit(task,X,y,groups,ids,features,test_subjects,out):
    mask=np.isin(groups,test_subjects)
    assert not set(groups[~mask]) & set(groups[mask])
    classes=sorted(set(y.tolist()));trees=build_forest(X[~mask],y[~mask],classes)
    payload=dict(format='stem-public-forest-1',task=task,features=features,classes=classes,trees=trees)
    modelpath=out/(task+'_public.json')
    modelpath.write_text(json.dumps(payload,separators=(',',':')),encoding='utf-8')
    from public_model_runtime import PublicForest
    runtime=PublicForest(modelpath)
    pred=np.array([runtime.predict(dict(zip(features,x)))[0] for x in X[mask]])
    truth=y[mask];matrix=np.array([[sum((truth==a)&(pred==b)) for b in classes] for a in classes])
    details={}
    for i,label in enumerate(classes):
        precision=float(matrix[i,i]/max(1,matrix[:,i].sum()));recall=float(matrix[i,i]/max(1,matrix[i,:].sum()))
        details[label]=dict(precision=precision,recall=recall,f1=2*precision*recall/max(1e-12,precision+recall),support=int(matrix[i,:].sum()))
    report=dict(task=task,train_windows=int(sum(~mask)),test_windows=int(sum(mask)),
        train_subjects=[str(v) for v in sorted(set(groups[~mask]))],
        test_subjects=[str(v) for v in sorted(set(groups[mask]))],
        accuracy=float(np.mean(truth==pred)),balanced_accuracy=float(np.mean([v['recall'] for v in details.values()])),
        majority_class_baseline=float(max(sum(truth==label) for label in classes)/len(truth)),
        classification=details,confusion_matrix=matrix.tolist(),classes=classes,
        note='Fixed subject split, no tuning on held-out subjects. Adult public dataset; bracelet/children accuracy unmeasured.')
    payload=dict(format='stem-public-forest-1',task=task,features=features,classes=classes,trees=trees,evaluation=report)
    (out/(task+'_public.json')).write_text(json.dumps(payload,separators=(',',':')),encoding='utf-8')
    (out/(task+'_evaluation.json')).write_text(json.dumps(report,indent=2),encoding='utf-8')
    # Record exact split and source IDs for reproducibility, without personal demographics.
    with (out/(task+'_split.csv')).open('w',newline='',encoding='utf-8') as f:
        w=csv.writer(f);w.writerow(['source_id','subject','label','partition'])
        w.writerows((i,g,label,'test' if test else 'train') for i,g,label,test in zip(ids,groups,y,mask))
    # Scores above are measured through the exact portable inference used by the GUI.
    print(task,json.dumps(report),flush=True)
    return report


def main():
    p=argparse.ArgumentParser();p.add_argument('--data',default='public_data');p.add_argument('--output',default='public_models');a=p.parse_args()
    data=Path(a.data);out=Path(a.output);data.mkdir(parents=True,exist_ok=True);out.mkdir(parents=True,exist_ok=True)
    manifest={'sources':URLS,'seed':42,'numpy_version':np.__version__,
              'algorithm':'60 bootstrap randomized CART trees; depth 10; min leaf 8; 16 random thresholds; sqrt features',
              'activity_mapping':MAPPING,'unlisted_activities':'other','artifacts':{}}
    for name,url in URLS.items():
        path=data/name
        if not path.exists():
            print('Downloading',url,flush=True)
            temporary=path.with_suffix('.download')
            urllib.request.urlretrieve(url,temporary);temporary.replace(path)
        with zipfile.ZipFile(path) as z:
            if z.testzip() is not None:raise ValueError('Corrupt archive '+name)
        manifest['artifacts'][name]={'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'bytes':path.stat().st_size}
    X,y,g,ids=activity_rows(data/'dsads.zip')
    reports=[fit('activity',X,y,g,ids,MOTION_FEATURES,[7,8],out)]
    X,y,g,ids,skipped=optical_rows(data/'butppg.zip')
    reports.append(fit('ppg_quality',X,y,g,ids,PPG_FEATURES,[str(i) for i in range(140,150)],out))
    manifest['ppg_excluded_malformed_headers']=skipped
    manifest['reports']=reports
    (out/'training_manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    print('Both models trained and portable predictions verified. Models remain opt-in.',flush=True)


if __name__=='__main__':main()
