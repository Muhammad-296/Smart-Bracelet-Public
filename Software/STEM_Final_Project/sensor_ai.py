"""Local sensor analytics and trainable k-nearest-neighbor classifiers.

Rules are explicitly labelled until a user-trained model is loaded. Neither
the rules nor trained models are clinically validated or an emergency service.
"""
import json
import math
import random
import time
from collections import Counter, deque
from pathlib import Path
from statistics import mean, pstdev

MOTION_FEATURES = ['acc_mean','acc_std','acc_min','acc_max','gyro_rms','jerk_rms','cadence','motion_periodicity']
QUALITY_FEATURES = ['red_mean','ir_mean','red_cv','ir_cv','red_ir_corr','pulse_periodicity']
LABELS = {'activity': ['stationary','walking','running','other'],
          'signal': ['no_contact','motion_noise','usable_pulse']}


def finite(value):
    return isinstance(value,(int,float)) and math.isfinite(value)


def norm(values):
    return math.sqrt(sum(v*v for v in values))


def corr(a,b):
    if len(a)<3 or len(a)!=len(b): return 0.0
    am,bm=mean(a),mean(b)
    a=[v-am for v in a];b=[v-bm for v in b]
    denominator=norm(a)*norm(b)
    return sum(x*y for x,y in zip(a,b))/denominator if denominator else 0.0


def extract_motion_features(samples):
    if len(samples)<50:return {}
    samples=list(samples)
    magnitudes=[norm(s['a']) for s in samples];gyros=[norm(s['g']) for s in samples]
    jerks=[norm([b-a for a,b in zip(x['a'],y['a'])])/max(y['t']-x['t'],0.005)
           for x,y in zip(samples,samples[1:])]
    result=dict(acc_mean=mean(magnitudes),acc_std=pstdev(magnitudes),acc_min=min(magnitudes),acc_max=max(magnitudes),
                gyro_rms=math.sqrt(mean(g*g for g in gyros)),jerk_rms=math.sqrt(mean(j*j for j in jerks)) if jerks else 0)
    elapsed=samples[-1]['t']-samples[0]['t'];fs=(len(samples)-1)/elapsed if elapsed>0 else 0
    candidates=[]
    if 30<=fs<=70 and len(magnitudes)>100:
        for lag in range(max(2,int(fs/3.5)),min(len(magnitudes)//2,int(fs/0.6))):
            candidates.append((corr(magnitudes[:-lag],magnitudes[lag:]),fs/lag))
    strongest=max((value for value,_ in candidates),default=0)
    strong=[item for item in candidates if item[0]>=strongest-0.03]
    periodicity,cadence=max(strong,key=lambda item:item[1],default=(0,0))
    result.update(cadence=cadence,motion_periodicity=max(0,periodicity))
    return result


def public_motion_features(samples):
    """Match the trained 200-point/50 Hz contract using live timestamps.

    Permit at most 50 ms of edge padding, never bridge a sampling gap >120 ms.
    A sample-count threshold incorrectly blocked inference on slower real Pis.
    """
    samples=list(samples)
    if len(samples)<80:return None
    end=samples[-1]['t'];start=end-199/50
    gaps=[b['t']-a['t'] for a,b in zip(samples,samples[1:])]
    elapsed=end-samples[0]['t']
    if elapsed<3.93 or not gaps or min(gaps)<=0 or max(gaps)>.12:return None
    if not 20<=(len(samples)-1)/elapsed<=100:return None
    resampled=[];i=0
    for n in range(200):
        t=start+n/50
        while i+1<len(samples) and samples[i+1]['t']<t:i+=1
        x=samples[i];y=samples[min(i+1,len(samples)-1)]
        f=max(0,min(1,(t-x['t'])/(y['t']-x['t']))) if y['t']>x['t'] else 0
        resampled.append(dict(t=t,a=[a+(b-a)*f for a,b in zip(x['a'],y['a'])],
                              g=[a+(b-a)*f for a,b in zip(x['g'],y['g'])]))
    return extract_motion_features(resampled)


class KNNModel:
    def __init__(self, payload):
        if payload.get('version')!=1 or payload.get('task') not in LABELS:
            raise ValueError('Unsupported model format')
        self.payload=payload
        self.task=payload['task']
        self.features=MOTION_FEATURES if self.task=='activity' else QUALITY_FEATURES
        if payload['features']!=self.features: raise ValueError('Model feature version mismatch')
        size=len(self.features)
        if len(payload['means'])!=size or len(payload['scales'])!=size:
            raise ValueError('Invalid model scales')
        if not all(finite(x) for x in payload['means']+payload['scales']) or min(payload['scales'])<=0:
            raise ValueError('Invalid model values')
        if not payload['points'] or len(payload['points'])>2000: raise ValueError('Invalid model size')
        for point in payload['points']:
            if point['label'] not in LABELS[self.task] or len(point['x'])!=size or not all(finite(v) for v in point['x']):
                raise ValueError('Invalid model training point')

    @classmethod
    def load(cls,path):
        return cls(json.loads(Path(path).read_text(encoding='utf-8')))

    def predict(self, features):
        if not all(finite(features.get(k)) for k in self.features): return None,0.0
        x=[(features[k]-m)/s for k,m,s in zip(self.features,self.payload['means'],self.payload['scales'])]
        distances=sorted((sum((a-b)**2 for a,b in zip(x,p['x'])),p['label']) for p in self.payload['points'])
        if math.sqrt(distances[0][0]/len(x))>3: return None,0.0
        votes=Counter(label for _,label in distances[:7])
        label,count=votes.most_common(1)[0]
        confidence=count/min(7,len(distances))
        return (label if confidence>=0.7 else None),confidence


def train_task(records, task):
    """Hold out whole recording sessions, never adjacent rows at random."""
    features=MOTION_FEATURES if task=='activity' else QUALITY_FEATURES
    rows=[r for r in records if r.get('label_source')!='heuristic_weak'
          and r.get(task+'_label') in LABELS[task]
          and all(finite(r.get('features',{}).get(k)) for k in features)
          and r.get('session')]
    classes=sorted({r[task+'_label'] for r in rows})
    if len(classes)<2: raise ValueError(f'{task}: record at least two different labels')
    for label in classes:
        group=[r for r in rows if r[task+'_label']==label]
        if len(group)<20 or len({r['session'] for r in group})<2:
            raise ValueError(f'{task}/{label}: need 20 windows across at least two recording sessions')
    sessions=sorted({r['session'] for r in rows})
    rng=random.Random(42)
    holdout=None
    for _ in range(300):
        candidate=set(rng.sample(sessions,min(len(sessions)-1,max(len(classes),math.ceil(len(sessions)*0.25)))))
        train=[r for r in rows if r['session'] not in candidate]
        test=[r for r in rows if r['session'] in candidate]
        if {r[task+'_label'] for r in train}==set(classes)=={r[task+'_label'] for r in test}:
            holdout=candidate;break
    if holdout is None:
        raise ValueError(f'{task}: need more independent sessions covering every label for held-out evaluation')
    train=[r for r in rows if r['session'] not in holdout]
    test=[r for r in rows if r['session'] in holdout]

    def fit(dataset):
        balanced=[]
        for label in classes:
            subset=[r for r in dataset if r[task+'_label']==label]
            balanced.extend(rng.sample(subset,min(200,len(subset))))
        columns=[[r['features'][key] for r in balanced] for key in features]
        means=[mean(col) for col in columns];scales=[max(pstdev(col),1e-6) for col in columns]
        payload=dict(version=1,task=task,features=features,means=means,scales=scales,
            points=[dict(x=[(r['features'][key]-m)/s for key,m,s in zip(features,means,scales)],
                         label=r[task+'_label']) for r in balanced],classes=classes)
        return KNNModel(payload)
    validation=fit(train)
    sampled_test=rng.sample(test,min(300,len(test)))
    predictions=[validation.predict(r['features'])[0] for r in sampled_test]
    correct=sum(pred==r[task+'_label'] for pred,r in zip(predictions,sampled_test))
    report=dict(held_out_accuracy=correct/len(sampled_test),test_windows=len(sampled_test),
                train_sessions=sorted({r['session'] for r in train}),test_sessions=sorted(holdout),
                classes=classes,abstentions=sum(p is None for p in predictions),
                label_sources=sorted({r.get('label_source') or 'manual' for r in rows}))
    # Save the evaluated model trained on train sessions only: held-out score applies to this model.
    validation.payload['evaluation']=report
    return validation.payload,report


class FallDetector:
    def __init__(self):
        self.history=deque()
        self.low_at=None
        self.candidate=None
        self.cooldown=-100
        self.status='Monitoring · experimental rules'
        self.last_t=None

    def update(self, sample):
        t=sample['t'];a=sample['a'];g=sample['g']
        if self.last_t is not None and (t-self.last_t>0.25 or t<self.last_t):
            self.history.clear();self.low_at=None;self.candidate=None
        self.last_t=t
        prior=[s for s in self.history if t-s['t']<1]
        magnitude=norm(a)
        if magnitude<0.5: self.low_at=t
        if self.candidate is None and magnitude>2.5 and t-self.cooldown>30:
            freefall=self.low_at is not None and 0<t-self.low_at<1.2
            if prior and (freefall or magnitude>3.2):
                before=[mean(s['a'][i] for s in prior) for i in range(3)]
                self.candidate=dict(t=t,before=before,freefall=freefall,peak=magnitude)
                self.status='Impact candidate · checking orientation and stillness'
        self.history.append(sample)
        while self.history and t-self.history[0]['t']>4:self.history.popleft()
        if self.candidate:
            elapsed=t-self.candidate['t']
            if elapsed>4:
                self.candidate=None;self.status='Monitoring · impact did not meet fall-rule checks'
            elif elapsed>=2.5:
                after=[s for s in self.history if t-s['t']<1.5]
                if len(after)>=50:
                    direction=[mean(s['a'][i] for s in after) for i in range(3)]
                    before=self.candidate['before'];denom=norm(before)*norm(direction)
                    angle=math.degrees(math.acos(max(-1,min(1,sum(x*y for x,y in zip(before,direction))/denom)))) if denom else 0
                    still=pstdev(norm(s['a']) for s in after)<0.07 and math.sqrt(mean(norm(s['g'])**2 for s in after))<10
                    if still and angle>=35:
                        event=dict(kind='possible_fall',tilt_degrees=round(angle,1),
                                   peak_g=round(self.candidate['peak'],2),freefall_seen=self.candidate['freefall'])
                        self.candidate=None;self.cooldown=t;self.status='POSSIBLE FALL · acknowledge locally'
                        return event
        return None


class SensorAnalytics:
    def __init__(self, model_dir=None):
        self.motion=deque();self.optical=deque(maxlen=400)
        self.public_optical=deque(maxlen=1000);self.public_models={}
        self.fall=FallDetector();self.models={};self.model_errors=[]
        self.last_window=-100;self.latest_features={};self.last_t=None
        self.latest=dict(signal='Collecting',activity='Collecting',personal='Baseline learning disabled',
                         fall=self.fall.status,mode='Rules · no trained models loaded')
        self.baselines={};self.pattern_streak={};self.learn=False
        if model_dir:self.load_models(model_dir)

    def load_models(self,directory):
        self.models={};self.model_errors=[]
        self.public_models={}
        for task in LABELS:
            path=Path(directory)/(task+'_model.json')
            if path.exists():
                try:self.models[task]=KNNModel.load(path)
                except (ValueError,KeyError,TypeError,OSError) as exc:self.model_errors.append(str(exc))
        public=Path(directory).parent/'public_models'
        if not public.exists():public=Path(__file__).resolve().parent/'public_models'
        if (public/'ENABLED').exists():
            try:
                from public_model_runtime import PublicForest
                for task in ('activity','ppg_quality'):
                    model=PublicForest(public/(task+'_public.json'))
                    if task=='ppg_quality' and model.data.get('evaluation',{}).get('balanced_accuracy',0)<0.75:
                        self.model_errors.append('Public PPG quality model failed evaluation; existing signal checks retained')
                        continue
                    self.public_models[task]=model
            except (ValueError,KeyError,TypeError,OSError,ImportError) as exc:
                self.public_models={};self.model_errors.append('Public pretrain: '+str(exc))

    def features(self,packet):
        result=extract_motion_features(self.motion)
        if len(self.optical)>=100:
            red,ir=zip(*self.optical);rm,im=mean(red),mean(ir)
            result.update(red_mean=rm,ir_mean=im,red_cv=pstdev(red)/max(rm,1),
                ir_cv=pstdev(ir)/max(im,1),red_ir_corr=corr(red,ir),
                pulse_periodicity=packet.get('pulse_correlation') or 0)
        return result

    def update(self,packet, now=None):
        now=time.monotonic() if now is None else now
        events=[]
        samples=packet.get('imu_samples',[])
        if samples:
            newest=samples[-1]['t']
            if self.last_t is not None and (newest<self.last_t or newest-self.last_t>1.25):
                self.motion.clear();self.optical.clear();self.public_optical.clear();self.fall=FallDetector()
            self.last_t=newest
            for sample in samples:
                if len(sample.get('a',[]))!=3 or len(sample.get('g',[]))!=3:continue
                if not all(finite(v) for v in sample['a']+sample['g']+[sample.get('t')]):continue
                self.motion.append(sample)
                event=self.fall.update(sample)
                if event:
                    event.update(time=time.strftime('%Y-%m-%d %H:%M:%S'),
                        latitude=packet.get('lat'),longitude=packet.get('lon'))
                    events.append(event)
            while self.motion and newest-self.motion[0]['t']>4:self.motion.popleft()
        else:
            # Missing motion clears activity immediately, never report a stale class.
            self.motion.clear();self.fall=FallDetector()
            self.latest.update(activity='Motion unavailable',activity_label=None,activity_confidence=None,activity_accepted=False)
        for pair in packet.get('waveform',[]):
            if len(pair)==2 and all(finite(v) for v in pair):self.optical.append(pair)
        if not packet.get('waveform'):self.optical.clear()
        if packet.get('optical_contact') is True and packet.get('waveform'):
            self.public_optical.extend(pair[1] for pair in packet['waveform']
                if len(pair)==2 and all(finite(v) for v in pair))
        else:self.public_optical.clear()
        self.latest['fall']=self.fall.status if samples else 'Unavailable · update Pi reader / check MPU'
        if now-self.last_window<1:return dict(self.latest),None,events
        self.last_window=now
        features=self.features(packet);self.latest_features=features
        contact=packet.get('optical_contact')
        if contact is False or packet.get('red') is None:
            quality='No contact / unavailable'
        elif 'ir_cv' not in features:
            quality='Collecting optical window'
        elif features.get('gyro_rms',0)>15 or features.get('acc_std',0)>0.12:
            quality='Movement / noise'
        elif (features['red_ir_corr']>=0.65 and features['pulse_periodicity']>=0.65
              and 0.0005<=features['ir_cv']<=0.08):
            quality='Usable pulse candidate'
        else:quality='Poor / unconfirmed pulse'
        activity_label=None;activity_confidence=None
        activity='Collecting motion window'
        if 'acc_std' in features:
            if features['acc_std']<0.04 and features['gyro_rms']<5:activity='Stationary'
            elif features['motion_periodicity']>0.45 and features['acc_std']>0.45 and features['cadence']>1.5:activity='Running-like'
            elif features['motion_periodicity']>0.45 and features['acc_std']>0.07:activity='Walking-like'
            else:activity='Moving / uncertain'
        mode=[]
        for task in ('signal','activity'):
            if task in self.models:
                label,vote=self.models[task].predict(features)
                if label is not None and (task!='signal' or contact is not False):
                    text=label.replace('_',' ').title()+f' · model vote {vote:.0%}'
                    if task=='signal':quality=text
                    else:
                        activity_label=label;activity_confidence=vote
                        activity=text if vote>=.8 else f'Uncertain · model vote {vote:.0%}'
                mode.append(task+': trained kNN' + ('' if label else ' (abstaining)'))
            else:mode.append(task+': rules')
        if self.public_models:
            # Existing personal models take priority. Public predictions are visibly
            # experimental and never replace pulse/SpO2 values or alarm safeguards.
            if 'activity' not in self.models:
                public_features=public_motion_features(self.motion)
                label,score=self.public_models['activity'].predict(public_features)
                if label:
                    activity_label=label;activity_confidence=score
                    activity=(label.title() if score>=.8 else 'Uncertain')+f' · public pretrain · vote {score:.0%}'
                else:mode.append('Public activity waiting for 4 s of continuous timestamped motion')
            if 'signal' not in self.models and 'ppg_quality' in self.public_models:
                if contact is True:
                    from public_model_runtime import ppg_features
                    f=ppg_features(self.public_optical,100)
                    label,score=self.public_models['ppg_quality'].predict(f)
                    quality=(label.replace('_',' ').title()+f' · public pretrain · vote {score:.0%}'
                             if label else f'Public PPG: collecting {len(self.public_optical)/100:.0f}/10 s')
                else:quality='No contact / unavailable'
            mode.append('Public pretrain enabled · bracelet accuracy unmeasured · votes uncalibrated')
        self.latest.update(signal=quality,activity=activity,mode=' | '.join(mode),activity_label=activity_label,activity_confidence=activity_confidence,activity_accepted=activity_confidence is not None and activity_confidence>=.8,activity_min_confidence=.8)
        usable=(quality.startswith('Usable pulse') or quality.startswith('Usable Pulse'))
        hr=packet.get('heart_rate')
        if self.learn and usable and finite(hr) and 40<=hr<=200 and not packet.get('demo',False):
            context=activity.split(' · ')[0]
            baseline=self.baselines.setdefault(context,[])
            if len(baseline)<60:
                baseline.append(hr)
                self.latest['personal']=f'Learning {context}: {len(baseline)}/60 usable windows'
            else:
                center=mean(baseline);spread=max(pstdev(baseline),3)
                unusual=abs(hr-center)>max(15,3*spread)
                self.pattern_streak[context]=self.pattern_streak.get(context,0)+1 if unusual else 0
                if self.pattern_streak[context]>=10:
                    self.latest['personal']=f'Pattern change: pulse {hr:.0f} vs personal {context} mean {center:.0f} BPM'
                else:self.latest['personal']=f'{context} baseline: {center:.0f} BPM · statistical comparison, not diagnosis'
        else:
            self.pattern_streak.clear()
            self.latest['personal']=('Waiting for usable, live pulse data' if self.learn else 'Baseline learning disabled')
        record=dict(time=time.time(),features=features,
                    motion_window=list(self.motion),optical_window=list(self.optical))
        return dict(self.latest),record,events


class SessionRecorder:
    """Scoped training JSONL plus full-rate raw CSVs in a session folder."""
    def __init__(self,directory,sensors='all'):
        self.directory=Path(directory);self.file=None;self.session=None
        self.sensors=sensors;self.csv_files={};self.writers={};self.counts={}
        self.session_dir=None;self.last_gps=None;self.started=0;self.rows=0

    def start(self):
        import uuid,csv
        if self.file:raise ValueError('A recording is already open')
        if self.sensors not in ('all','mpu','max30102','gps'):raise ValueError('Unknown sensor scope')
        self.directory.mkdir(parents=True,exist_ok=True)
        self.session=time.strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:8]
        self.session_dir=self.directory/'sessions'/self.session
        self.session_dir.mkdir(parents=True,exist_ok=True)
        self.started=time.time();self.rows=0;self.last_gps=None;self.counts={};self.label_sources=set()
        headers={
            'mpu':['received_epoch','device_monotonic','ax_g','ay_g','az_g','gx_dps','gy_dps','gz_dps','chip_temp_C'],
            'max30102':['received_epoch','sample_index','red_raw','ir_raw','contact_detected'],
            'gps':['received_epoch','utc','latitude','longitude','speed_kmh','altitude_m','satellites_used','status'],
            'combined':['received_epoch','ax_g','ay_g','az_g','gx_dps','gy_dps','gz_dps','chip_temp_C','red_raw','ir_raw',
                        'pulse_bpm_est','spo2_est','ir_amplitude_pct','latitude','longitude','speed_kmh','altitude_m','gps_status']}
        selected=list(headers) if self.sensors=='all' else [self.sensors]
        try:
            self.file=(self.directory/(self.session+'.jsonl')).open('w',encoding='utf-8')
            for key in selected:
                stream=(self.session_dir/(key+'.csv')).open('w',encoding='utf-8',newline='')
                self.csv_files[key]=stream;self.writers[key]=csv.writer(stream)
                self.writers[key].writerow(headers[key]+['activity_label','signal_label','label_source','protocol_step','settling']);self.counts[key]=0
            self.write_manifest(False)
        except OSError:
            self.close();raise
        return self.file.name

    def write_manifest(self,closed):
        if self.session_dir is None:return
        payload=dict(version=2,session=self.session,sensors=self.sensors,started_epoch=self.started,
            closed=closed,elapsed_seconds=round(time.time()-self.started,2),training_windows=self.rows,
            raw_rows=self.counts,files=[key+'.csv' for key in self.counts],
            training_file=str(self.directory/(str(self.session)+'.jsonl')),label_sources=sorted(self.label_sources),
            note='Raw samples and experimental estimates; labels may be unverified. See training JSONL label_source.')
        (self.session_dir/'manifest.json').write_text(json.dumps(payload,indent=2),encoding='utf-8')

    def capture(self,packet,activity_label='unlabelled',signal_label='unlabelled',label_source='manual',protocol_step=None,settling=False):
        """Called for EVERY packet, independently of 1 Hz training windows."""
        if self.file is None or packet.get('demo'):return
        received=time.time()
        if self.sensors=='mpu':signal_label='unlabelled'
        elif self.sensors=='max30102':activity_label='unlabelled'
        elif self.sensors=='gps':activity_label=signal_label='unlabelled'
        self.label_sources.add(label_source)
        metadata=[activity_label,signal_label,label_source,json.dumps(protocol_step) if protocol_step else '',settling]
        def emit(key,row):
            self.writers[key].writerow(row+metadata);self.counts[key]+=1
        if 'mpu' in self.writers:
            for sample in packet.get('imu_samples',[]):
                emit('mpu',[received,sample.get('t')]+list(sample['a'])+list(sample['g'])+[packet.get('temperature')])
        if 'max30102' in self.writers:
            for red,ir in packet.get('waveform',[]):
                emit('max30102',[received,self.counts['max30102'],red,ir,packet.get('optical_contact')])
        if 'gps' in self.writers:
            key=tuple(packet.get(k) for k in ('utc','lat','lon','gps_status','satellites'))
            if key!=self.last_gps:
                emit('gps',[received]+[packet.get(k) for k in ('utc','lat','lon','speed','altitude','satellites','gps_status')])
                self.last_gps=key
        if 'combined' in self.writers:
            emit('combined',[received]+list(packet.get('accel') or [None]*3)+list(packet.get('gyro') or [None]*3)+
                 [packet.get(k) for k in ('temperature','red','ir','heart_rate','spo2','pulse_amplitude',
                                         'lat','lon','speed','altitude','gps_status')])
        for stream in self.csv_files.values():stream.flush()

    def write(self,record,packet,activity_label,signal_label,label_source='manual',protocol_step=None):
        if self.file is None:return
        record=dict(record);packet=dict(packet)
        if self.sensors=='mpu':
            record['features']={k:v for k,v in record.get('features',{}).items() if k in MOTION_FEATURES}
            record.pop('optical_window',None)
            packet={k:v for k,v in packet.items() if k in ('imu_samples','accel','gyro','temperature','motion_status','demo')}
            signal_label='unlabelled'
        elif self.sensors=='max30102':
            record['features']={k:v for k,v in record.get('features',{}).items() if k in QUALITY_FEATURES}
            record.pop('motion_window',None)
            packet={k:v for k,v in packet.items() if k in ('red','ir','waveform','optical_contact','optical_status',
                'heart_rate','spo2','pulse_amplitude','pulse_quality','pulse_correlation','demo')}
            activity_label='unlabelled'
        elif self.sensors=='gps':
            record['features']={};record.pop('motion_window',None);record.pop('optical_window',None)
            packet={k:v for k,v in packet.items() if k in ('lat','lon','speed','altitude','satellites','utc','gps_status','demo')}
            activity_label=signal_label='unlabelled'
        record=dict(record,session=self.session,activity_label=activity_label,signal_label=signal_label,
                    label_source=label_source,protocol_step=protocol_step,
                    sensors=self.sensors,raw=packet)
        self.file.write(json.dumps(record,allow_nan=False)+'\n');self.file.flush()
        self.rows+=1
        self.label_sources.add(label_source)
        self.write_manifest(False)

    def close(self):
        if self.file:self.file.close();self.file=None
        for stream in self.csv_files.values():stream.close()
        self.write_manifest(True)
        self.csv_files={};self.writers={}


def train_directory(data_directory,model_directory,tasks=None):
    records=[]
    for path in Path(data_directory).glob('*.jsonl'):
        for line in path.open(encoding='utf-8'):
            try:
                row=json.loads(line)
                # Keep training metadata only; full raw windows remain on disk.
                records.append({key:row.get(key) for key in
                                ('features','session','activity_label','signal_label','label_source')})
            except ValueError:continue
    directory=Path(model_directory);directory.mkdir(parents=True,exist_ok=True)
    reports=[]
    for task in (tasks or LABELS):
        try:
            model,report=train_task(records,task)
            if report['held_out_accuracy']<0.75:
                reports.append(f"{task}: held-out accuracy {report['held_out_accuracy']:.1%}; model NOT activated (previous model, if any, retained)")
                continue
            target=directory/(task+'_model.json');temp=target.with_suffix('.tmp')
            temp.write_text(json.dumps(model),encoding='utf-8');temp.replace(target)
            qualification=(' against unverified protocol labels' if 'protocol_unverified' in report['label_sources'] else '')
            reports.append(f"{task}: held-out-session accuracy {report['held_out_accuracy']:.1%} on {report['test_windows']} windows{qualification}")
        except ValueError as exc:reports.append(str(exc))
    return '\n'.join(reports)
