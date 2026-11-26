import {defaults,validate,snapshot,Decisions,finite,PulseHold,pulseDisplay,piLinkState,pulseHoldSeconds,PI_LINK_GRACE_S} from './core.mjs';

const $=id=>document.getElementById(id),num=(n,d=1)=>finite(n)?n.toFixed(d):'—';

let extrasBusy=false,lastExtras=0;
let cloudReachable=null,pollStarted=null,lastPollSuccess=null,lastReportEpoch=null,lastLinkCode=null,everConnected=false;
let config,settings={...defaults},saved={...defaults},preview=false,current=null,lastNode=null,offset=0,busy=false,editor=null,audio=null,lastAlarm='',history=[],lastHistory=0;

const pageStarted=Date.now();const decisions=new Decisions(),pulseHold=new PulseHold(),localEvents=[];

async function request(url,options={},live=false){
 const r=await fetch(url,{...options,cache:'no-store',signal:AbortSignal.timeout(live?5000:12000)});
 if(!r.ok)throw Error('Cloud request HTTP '+r.status+'. Check Internet, Firebase access and Pi uploads.');
 if(live){const date=Date.parse(r.headers.get('Date'));if(Number.isFinite(date))offset=date-Date.now();}
 return r.status===204?null:r.json();
}

const base=()=>config.databaseURL.replace(/\/$/,'')+'/devices/'+encodeURIComponent(config.deviceId);

async function read(name,query=''){return request(base()+'/'+name+'.json'+query);}

function fields(){const hold=pulseHoldSeconds(settings);for(const [id,key]of [['lat','lat'],['lon','lon'],['radius','radius_m'],['pulseLimit','pulse_limit'],['pulseHold','pulse_hold_s'],['wifiHold','wifi_loss_hold_s'],['squareSide','square_side_m'],['gpsLoss','gps_loss_s']])$(id).value=key==='pulse_hold_s'?hold:settings[key];$('boundaryEnabled').checked=settings.boundary_enabled;$('boundaryShape').value=settings.boundary_shape;$('pulseRule').textContent='No alarm at ≤ '+settings.pulse_limit+' BPM · Alarm above '+settings.pulse_limit+' BPM'+(hold>0?' ('+hold+' s hold)':' · 60 s display hold');$('boundaryMessage').textContent=(preview?'LOCAL PREVIEW · ':'SAVED CLOUD SETTINGS · ')+(settings.boundary_enabled?(settings.boundary_shape==='square'?'Square '+settings.square_side_m+' × '+settings.square_side_m+' m at ':'Circle radius '+settings.radius_m+' m at ')+settings.lat+', '+settings.lon:'Boundary disabled; choose your real school location.');}

function formSettings(){return validate({...settings,pulse_limit:Number($('pulseLimit').value),pulse_hold_s:pulseHoldSeconds({pulse_hold_s:Number($('pulseHold').value)}),boundary_shape:$('boundaryShape').value,square_side_m:Number($('squareSide').value),gps_loss_s:Number($('gpsLoss').value),wifi_loss_hold_s:Number($('wifiHold').value),boundary_enabled:$('boundaryEnabled').checked,lat:Number($('lat').value),lon:Number($('lon').value),radius_m:Number($('radius').value)});}

function previewForm(e){e?.preventDefault();try{settings=formSettings();preview=true;decisions.reset();fields();render();$('saveMessage').textContent='Preview applies only to this browser until saved to cloud.';}catch(e){$('saveMessage').textContent=e.message;}}

function waveform(p){const canvas=$('wave'),ctx=canvas.getContext('2d'),w=canvas.width,h=canvas.height;ctx.clearRect(0,0,w,h);ctx.strokeStyle='rgba(110,145,255,0.12)';ctx.lineWidth=1;for(let y=32;y<h;y+=32){ctx.beginPath();ctx.moveTo(0,y);ctx.lineTo(w,y);ctx.stroke();}for(let x=100;x<w;x+=100){ctx.beginPath();ctx.moveTo(x,0);ctx.lineTo(x,h);ctx.stroke();}const rows=Array.isArray(p?.waveform)?p.waveform.slice(-400):[];if(rows.length<2)return;for(const [column,color,glow]of [[0,'#ff4d79','rgba(255,77,121,0.45)'],[1,'#23f0ff','rgba(35,240,255,0.45)']]){const values=rows.map(r=>r?.[column]).filter(finite);if(values.length!==rows.length)continue;const min=Math.min(...values),span=Math.max(1,Math.max(...values)-min);ctx.save();ctx.strokeStyle=color;ctx.shadowColor=glow;ctx.shadowBlur=10;ctx.lineWidth=2.4;ctx.beginPath();values.forEach((v,i)=>{const x=i/(values.length-1)*w,y=145-(v-min)/span*125;i?ctx.lineTo(x,y):ctx.moveTo(x,y);});ctx.stroke();ctx.restore();}}

function beep(){if(!audio)return;const o=audio.createOscillator(),g=audio.createGain();o.connect(g);g.connect(audio.destination);o.frequency.value=800;g.gain.value=.07;o.start();o.stop(audio.currentTime+.2);}

function eventsView(){const items=[...localEvents,...history].sort((a,b)=>(b.updated_epoch||0)-(a.updated_epoch||0)).slice(0,60);$('events').replaceChildren();for(const event of items){const li=document.createElement('li');li.textContent=(event.state||'event').toUpperCase()+' · '+(event.message||event.kind||'Event')+'\n'+(finite(event.updated_epoch)?new Date(event.updated_epoch*1000).toLocaleString():'Time unknown');$('events').appendChild(li);}if(!items.length){const li=document.createElement('li');li.textContent='No alerts received';$('events').appendChild(li);}}

function map(s){const square=settings.boundary_shape==='square';$('squareOutline').toggleAttribute('hidden',!square);$('circleOutline').toggleAttribute('hidden',square);$('accuracyWarning').textContent=square&&settings.square_side_m<5?'EXPERIMENTAL ONLY: 50 cm is below reliable GPS accuracy. Drift can cross this boundary while stationary. Satellite reception is unchanged.':'Satellite reception is independent of the software boundary. Real satellite count remains visible.';$('positionDot').setAttribute('visibility',s.fix?'visible':'hidden');$('mapLink').hidden=!s.fix;if(!s.fix){$('coordinates').textContent='No current valid GPS position';return;}const p=s.p;$('coordinates').textContent=num(p.lat,6)+', '+num(p.lon,6)+(s.metres!==null?' · '+num(s.metres,1)+' m from centre':'');$('mapLink').href='https://www.openstreetmap.org/?mlat='+encodeURIComponent(p.lat)+'&mlon='+encodeURIComponent(p.lon)+'#map=17/'+p.lat+'/'+p.lon;if(!settings.boundary_enabled){$('positionDot').setAttribute('visibility','hidden');return;}const north=(p.lat-settings.lat)*111195,east=(p.lon-settings.lon)*111195*Math.cos(settings.lat*Math.PI/180),scale=110/(square?settings.square_side_m/2:settings.radius_m);const x=east*scale,y=north*scale,length=Math.hypot(x,y),factor=length>145?145/length:1;$('positionDot').setAttribute('cx',200+x*factor);$('positionDot').setAttribute('cy',160-y*factor);$('mapNote').textContent=length>145?'Position is beyond the schematic edge; dot is clamped. North is up.':'Schematic relative position; north is up. Not a street map.';}

function render(){const now=(Date.now()+offset)/1000,s=snapshot(navigator.onLine?lastNode:null,now,settings);current=s;const p=s.p;$('uploadHelp').hidden=s.fresh;$('uploadReason').textContent=lastNode?'A cloud sample exists but is stale or invalid. Check Pi power, Internet, clock and upload errors.':'No sample received. Complete the one-time setup and check its result; UNKNOWN does not mean every sensor is disconnected.';const link=piLinkState({fresh:s.fresh,node:lastNode,now,waitingSeconds:(Date.now()-pageStarted)/1000,browserOnline:navigator.onLine,cloudReachable:lastPollSuccess!==null&&performance.now()-lastPollSuccess<=PI_LINK_GRACE_S*1000?true:cloudReachable,pendingSeconds:pollStarted===null?0:(performance.now()-pollStarted)/1000});
$('connection').textContent=s.fresh&&p.demo?'SIMULATED':link.label;$('connection').dataset.state=link.state;
$('piState').textContent=s.fresh&&p.demo?'SIMULATED DATA':link.label;$('piLinkPanel').dataset.state=link.state;$('piLinkDetail').textContent=link.detail;
$('piLastSeen').textContent=finite(lastReportEpoch)?'Last Pi sample: '+new Date(lastReportEpoch*1000).toLocaleString():'No Pi sample received in this session';
if(link.code!==lastLinkCode){if(link.code==='connected'){localEvents.unshift({state:'connected',message:everConnected?'Pi connection restored · fresh uploads resumed':'Pi connected · fresh uploads received',updated_epoch:now});everConnected=true;}else if(link.code==='disconnected'){localEvents.unshift({state:'disconnected',message:'Pi reports stopped · power, network or service problem; location unknown',updated_epoch:now});}lastLinkCode=link.code;if(localEvents.length>30)localEvents.length=30;eventsView();}
$('age').textContent=lastNode&&finite(lastNode.captured_epoch)?num(Math.max(0,now-lastNode.captured_epoch),1)+' s':'—';for(const [id,v]of [['motionState',s.motion],['opticalState',s.optical],['gpsState',s.gps],['presence',s.presence]])$(id).textContent=v;
const heldPulse=pulseHold.update(s,performance.now()/1000);$('pulse').textContent=pulseDisplay(heldPulse.value);$('pulseHoldInfo').textContent=heldPulse.held?'Held sample · refresh in '+heldPulse.remaining+' s · live estimate '+num(heldPulse.live)+' BPM':heldPulse.value===null?'Waiting for confirmed finger contact on MAX30102':'Live estimate '+num(heldPulse.live)+' BPM';$('pulseStage').textContent=p?.pulse_provisional?'Early / provisional · acquiring beats (not used for alarms)':'BPM · experimental';$('oxygen').textContent=num(p?.spo2);$('raw').textContent='RED '+num(p?.red,0)+' / IR '+num(p?.ir,0);$('amplitude').textContent='IR amplitude '+num(p?.pulse_amplitude,3)+' % RMS/DC';$('quality').textContent=p?.pulse_quality||'No current optical estimate';
const fLabels={contact:'FINGER DETECTED',detecting:'CONFIRMING FINGER…',removing:'WEAK CONTACT',calibrating:'CALIBRATING SENSOR',no_finger:'NO FINGER ON SENSOR',sensor_unavailable:'SENSOR OFFLINE',unknown:'FINGER UNKNOWN'};
const fState=s.fresh?s.fingerState:'unknown';
$('fingerBadge').textContent=(fLabels[fState]||'FINGER UNKNOWN')+(s.fresh&&s.fingerContact&&finite(s.fingerContactSeconds)?' · '+num(s.fingerContactSeconds,0)+'s':'');
$('fingerBadge').dataset.finger=fState;
$('fingerDetail').textContent=!s.fresh?'Waiting for fresh Pi report to check MAX30102 finger contact.':s.fingerStatus;
$('opticalReadBadge').textContent=!s.fresh?'OFFLINE':s.pulseKnown?'READING ACTIVE':s.fingerContact?'ACQUIRING BEATS':'PLACE FINGER';
$('opticalReadBadge').dataset.state=!s.fresh?'offline':s.pulseKnown?'active':s.fingerContact?'acquiring':'waiting';
const mLabels={stationary:'MPU: STATIONARY (< 60 BPM)',small_move:'MPU: SMALL MOVE (~70 BPM)',sudden_active:'MPU: SUDDEN ACTIVE (~90 BPM)'};
const mState=s.fresh&&p?.mpu_motion_state?p.mpu_motion_state:'unknown';
$('mpuMotionBadge').textContent=mLabels[mState]||(s.fresh&&s.motion==='CONNECTED'?'MPU: READY':'MPU STATE: —');
$('mpuMotionBadge').dataset.motion=mState;
$('signal').textContent=!s.fresh?'Pi data is missing or stale. Readings and location are unknown.':s.fingerContact?'Finger confirmed on MAX30102 · '+(p.pulse_phase||'analysing')+'. Hold still for steady readings.':'No finger confirmed on MAX30102; reading paused and pulse alarms suppressed.';$('distance').textContent=s.metres===null?'Distance from school centre unavailable':num(s.metres,2)+' m from centre · '+(settings.boundary_shape==='square'?settings.square_side_m+' m square (experimental)':settings.radius_m+' m radius');$('gpsInfo').textContent=p?(p.gps_status||'GPS unknown')+' · satellites '+num(p.satellites,0):'GPS fix unknown';const vector=v=>Array.isArray(v)?v.map(x=>num(x,3)).join(' / '):'—';$('imu').textContent='Accel (g): '+vector(p?.accel);$('gyro').textContent='Gyro (°/s): '+vector(p?.gyro);$('temp').textContent='Motion chip: '+num(p?.temperature)+' °C';$('activity').textContent=p?.website_ai?.activity||'Waiting for trained model window';const vote=p?.website_ai?.activity_confidence;$('liveConfidence').textContent=finite(vote)?'Model vote '+num(vote*100)+'% · '+(vote>=.8?'ACCEPTED':'UNCERTAIN · below 80%'):'Model vote: waiting for a valid motion window · minimum 80%';$('trainingVote').textContent=finite(vote)?num(vote*100)+'%':'—';$('fall').textContent=p?.website_ai?.fall||'Possible fall: motion evidence unavailable';$('model').textContent=p?.website_ai?.mode||'Pi update installs the source-dataset activity model. No health diagnosis model is claimed.';const d=p?.device||{},w=p?.wifi||{};$('diagnostics').textContent='Pi '+num(d.cpu_temperature_c)+' °C · service '+(d.service_state||'unknown');$('wifi').textContent=s.wifiKnown?'Wi-Fi '+(w.connected?(w.ssid||'connected'):'disconnected')+' · '+num(w.signal_dbm,0)+' dBm':'Wi-Fi unknown';$('storage').textContent='Storage '+num(d.storage_used_pct)+'% · uptime '+num(finite(d.boot_uptime_s)?d.boot_uptime_s/3600:null)+' h';$('transport').textContent='Internet: '+(d.network_transport||'unknown')+(d.network_interface?' / '+d.network_interface:'');$('recording').textContent=p?.dataset?'Automatic raw recording: '+(p.dataset.enabled?'enabled':'disabled')+' · '+num(p.dataset.rows,0)+' rows · dropped '+num(p.dataset.dropped,0)+(p.dataset.error?' · '+p.dataset.error:''):'Automatic recording status unavailable';$('queue').textContent=p?.cloud?'Queued '+num(p.cloud.queued_packets,0)+' · dropped '+num(p.cloud.dropped_packets,0)+(p.cloud.error?' · '+p.cloud.error:''):'Cloud outbox unknown';$('updated').textContent=s.fresh?'Last capture '+new Date(lastNode.captured_epoch*1000).toLocaleString():'Waiting for a fresh Pi upload';map(s);waveform(p);

const alarms=decisions.update(s,settings,now),ps=decisions.pulseState;
const displayHoldActive=heldPulse.held&&finite(heldPulse.value)&&heldPulse.value>ps.limit;
const guiPulseAlarm=ps.state==='alarm'||displayHoldActive;
if(guiPulseAlarm&&!alarms.includes('pulse'))alarms.unshift('pulse');
const uiState=guiPulseAlarm?'alarm':ps.state;
$('pulseCard').dataset.alarm=uiState;$('pulseCountdownBox').dataset.alarm=uiState;
const barMax=ps.hold>0?ps.hold:60,barVal=ps.hold>0?Math.min(ps.hold,ps.elapsed):(displayHoldActive?Math.max(1,60-heldPulse.remaining):guiPulseAlarm?60:0);
$('pulseCountdownBar').max=barMax;$('pulseCountdownBar').value=barVal;
$('pulseRule').textContent='No alarm at ≤ '+ps.limit+' BPM · Alarm above '+ps.limit+' BPM'+(ps.hold>0?' ('+ps.hold+' s hold)':' · held 60 s on display');
$('pulseCountdownValue').textContent=uiState==='alarm'?'ALARM ACTIVE (> '+ps.limit+' BPM)':uiState==='counting'?'HOLDING '+Math.floor(ps.elapsed)+' / '+ps.hold+' s':uiState==='paused'?'PAUSED · '+Math.floor(ps.elapsed)+' / '+ps.hold+' s':uiState==='normal'?'SAFE (≤ '+ps.limit+' BPM)':uiState==='acquiring'?'STARTING READING…':'PLACE FINGER';
$('pulseCountdownDetail').textContent=uiState==='alarm'?'MAX30102 reading '+num(p?.heart_rate??heldPulse.value)+' BPM is above '+ps.limit+' BPM — alarm active'+(displayHoldActive?' (held '+heldPulse.remaining+' s remaining on 60 s display hold).':'.'):uiState==='counting'?'Above '+ps.limit+' BPM ('+num(ps.bpm)+' BPM) · alarm triggers in '+Math.ceil(ps.remaining)+' s.':uiState==='paused'?'Brief signal gap with finger still on sensor · timer held at '+num(ps.elapsed,0)+' s.':uiState==='normal'?'Live pulse '+num(ps.bpm)+' BPM is at or below '+ps.limit+' BPM — no alarm.':uiState==='acquiring'?'Finger detected on MAX30102 — collecting optical beats.':'No confirmed finger contact — place finger on MAX30102 to start reading.';
if(link.code==='disconnected')alarms.push('connection');
const gpsLost=alarms.includes('gps_lost');
$('gpsSignal').textContent=s.gps==='DISCONNECTED'?'GPS module disconnected':
 s.gps!=='CONNECTED'?'Waiting for GPS connection status':
 s.fix?'Valid GPS position fix':
 gpsLost?'GPS signal lost · zero satellites for '+settings.gps_loss_s+' seconds':
 p.satellites>0?'Satellites detected · waiting for a position fix':'Searching for satellites';
const key=alarms.join(',');
const alertTexts={
 pulse:'PULSE ALERT · MAX30102 reading '+num(p?.heart_rate??heldPulse.value)+' BPM (> '+ps.limit+' BPM)',
 gps_lost:'GPS SIGNAL LOST · zero satellites for '+settings.gps_loss_s+' seconds',
 connection:'NO FRESH PI REPORTS · check power, Internet and the sensor service',
 student_out:'STUDENT OUT · Wi-Fi and GPS are both disconnected',
};
const texts=alarms.map(k=>alertTexts[k]);
$('currentAlert').hidden=!texts.length;$('currentAlert').textContent=(preview?'PREVIEW · ':'')+texts.join(' | ');if(key!==lastAlarm){if(key){beep();localEvents.unshift({state:preview?'preview':'website alert',message:texts.join(' | '),updated_epoch:now});}else if(lastAlarm)localEvents.unshift({state:s.fresh?'ended / no longer confirmed':'unknown',message:s.fresh?'Website alert condition no longer confirmed':'Fresh data lost; previous alert state is unknown',updated_epoch:now});lastAlarm=key;if(localEvents.length>30)localEvents.length=30;eventsView();}}

async function refreshExtras(){
 if(extrasBusy||Date.now()-lastExtras<10000)return;extrasBusy=true;lastExtras=Date.now();
 try{
  const c=await read('settings');if(c){saved=validate(c);if(!preview&&JSON.stringify(settings)!==JSON.stringify(saved)){settings={...saved};decisions.reset();fields();}}
  try{const h=await read('events','?orderBy=%22%24key%22&limitToLast=40');history=Object.values(h||{}).flatMap(n=>{try{return [JSON.parse(n.event_json)];}catch{return [];}});lastHistory=Date.now();eventsView();}catch{}
 }catch{}finally{extrasBusy=false;}
}
async function poll(){
 if(!config||busy||!navigator.onLine)return;busy=true;pollStarted=performance.now();
 try{
  const node=await request(base()+'/latest.json',{},true);
  cloudReachable=true;lastPollSuccess=performance.now();lastNode=node;
  if(node&&finite(node.captured_epoch)&&node.captured_epoch<=(Date.now()+offset)/1000+5){try{const packet=JSON.parse(node.payload_json);if(!packet.device_id||packet.device_id===config.deviceId)lastReportEpoch=node.captured_epoch;}catch{}}
  void refreshExtras();
  $('message').textContent='Public Firebase feed · automatically refreshed every second'+(preview?' · LOCAL SETTINGS PREVIEW':'');
 }catch(e){cloudReachable=false;$('message').textContent='Retrying the live feed. '+e.message;}
 finally{busy=false;pollStarted=null;render();}
}

for(const b of document.querySelectorAll('[data-tab]'))b.addEventListener('click',()=>{for(const t of document.querySelectorAll('.tab'))t.hidden=t.id!==b.dataset.tab;for(const n of document.querySelectorAll('[data-tab]'))n.classList.toggle('selected',n===b);});

$('tinySquare').addEventListener('click',()=>{$('boundaryShape').value='square';$('squareSide').value=50;previewForm();});$('boundaryForm').addEventListener('submit',previewForm);$('previewSettings').addEventListener('click',previewForm);$('loadSettings').addEventListener('click',()=>{preview=false;settings={...saved};decisions.reset();fields();render();});$('useGps').addEventListener('click',()=>{if(!current?.fix){$('boundaryMessage').textContent='A current GPS fix is required. Indoor no-fix cannot set a boundary.';return;}$('lat').value=current.p.lat;$('lon').value=current.p.lon;$('boundaryEnabled').checked=true;previewForm();});

$('sound').addEventListener('click',async()=>{try{audio=audio||new AudioContext();await audio.resume();$('sound').textContent='Alert sound enabled';beep();}catch{$('sound').textContent='Sound unavailable';}});

function lock(){editor=null;$('settingsFile').value='';$('saveSettings').disabled=true;$('editorState').textContent='Settings editing locked';}

$('lockSettings').addEventListener('click',lock);$('settingsFile').addEventListener('change',async()=>{try{const f=$('settingsFile').files[0];if(!f||f.size>20000)throw Error('Choose a valid private JSON file');const c=JSON.parse(await f.text());if(c.provider!=='firebase'||c.device_id!==config.deviceId||c.url.replace(/\/$/,'')!==config.databaseURL.replace(/\/$/,'')||typeof c.refresh_token!=='string')throw Error('Private configuration must match this Firebase device');editor={refresh:c.refresh_token,uid:c.uid};$('settingsFile').value='';$('saveSettings').disabled=false;$('editorState').textContent='Private settings file loaded in memory. Saving checks permission on Firebase.';}catch(e){lock();$('saveMessage').textContent=e.message;}});

$('saveSettings').addEventListener('click',async()=>{if(!editor)return;const credential=editor;$('saveSettings').disabled=true;try{const c=formSettings();const t=await request('https://securetoken.googleapis.com/v1/token?key='+encodeURIComponent(config.apiKey),{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:new URLSearchParams({grant_type:'refresh_token',refresh_token:credential.refresh})});if(editor!==credential)return;if(credential.uid&&credential.uid!==t.user_id)throw Error('Credential identity mismatch');credential.refresh=t.refresh_token;await request(base()+'/settings.json?auth='+encodeURIComponent(t.id_token),{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(c)});saved={...c};settings={...c};preview=false;decisions.reset();fields();render();$('saveMessage').textContent='Saved to Firebase. Online Pi reloads within about 15 seconds; other browsers refresh automatically.';}catch(e){$('saveMessage').textContent=e.message;}finally{$('saveSettings').disabled=!editor;}});

window.addEventListener('online',poll);window.addEventListener('offline',()=>{render();$('message').textContent='Browser offline. Current readings unavailable.';});

async function loadTraining(){try{const t=await request('training/summary.json'),a=t.activity,accuracy=a.accuracy*100;$('trainingAccuracy').textContent=num(accuracy,2)+'%';$('accuracyMeter').value=accuracy;$('balancedAccuracy').textContent=num(a.balanced_accuracy*100,2)+'%';$('modelAcceptance').textContent=a.balanced_accuracy>=.8?'EVALUATION ACCEPTED · above 80%':'EVALUATION BELOW 80%';$('datasetBadge').textContent='Trained activity model: '+num(accuracy,2)+'% held-out dataset accuracy';$('datasetName').textContent=t.dataset;$('trainingCounts').textContent=a.train_windows.toLocaleString()+' training windows / '+a.test_windows.toLocaleString()+' held-out test windows';$('trainingSplit').textContent='Training subjects '+a.train_subjects.join(', ')+' · held-out subjects '+a.test_subjects.join(', ');$('trainingNote').textContent=t.note;$('ppgEvaluation').textContent='PPG quality candidate: '+num(t.ppg.accuracy*100,2)+'% accuracy / '+num(t.ppg.balanced_accuracy*100,2)+'% balanced accuracy. DISABLED: failed acceptance.';$('trainingRows').replaceChildren();for(const row of t.sample_records){const tr=document.createElement('tr');for(const key of ['source_id','subject','label','partition']){const td=document.createElement('td');td.textContent=row[key];tr.appendChild(td);}$('trainingRows').appendChild(tr);}}catch(e){$('datasetBadge').textContent='Training report unavailable';$('trainingNote').textContent=e.message;}}
async function start(){
 void loadTraining();
 try{
  const value=await request('config.json').catch(()=>{throw Error('Live telemetry needs a local config.json. Copy config.example.json and enter your Firebase settings.');});
  const u=new URL(value.databaseURL);
  if(u.protocol!=='https:'||!u.hostname.endsWith('.firebasedatabase.app')||value.deviceId!=='bracelet-01'||typeof value.apiKey!=='string'||!value.apiKey)throw Error('Invalid Firebase project configuration');
  config=value;fields();void poll();
  setInterval(poll,1000);setInterval(render,1000);
 }catch(e){$('message').textContent=location.protocol==='file:'?'Run START_FIREBASE_WEB.cmd instead of opening index.html directly.':e.message;}
}

start();
