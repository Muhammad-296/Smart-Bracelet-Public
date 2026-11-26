export const PULSE_MIN_HOLD_S=0;
export const PULSE_GAP_GRACE_S=5;
export const PI_LINK_GRACE_S=15;
export const defaults={schema:1,pulse_limit:80,pulse_hold_s:0,boundary_enabled:false,lat:0,lon:0,radius_m:30,boundary_hold_s:0,wifi_enabled:false,wifi_ssid:'',wifi_loss_hold_s:8,boundary_shape:'square',square_side_m:50,gps_loss_s:45};
export const finite=n=>typeof n==='number'&&Number.isFinite(n);
export function pulseHoldSeconds(c){const v=c?.pulse_hold_s;return Math.max(PULSE_MIN_HOLD_S,finite(v)?v:0);}
export function piLinkState({fresh=false,node=null,now=0,waitingSeconds=0,browserOnline=true,cloudReachable=null,pendingSeconds=0}={}){
 if(!browserOnline)return {code:'browser_offline',state:'unknown',label:'BROWSER OFFLINE',detail:'This viewing device has no Internet. Pi connection cannot be confirmed.'};
 if(cloudReachable===false)return {code:'cloud_unknown',state:'unknown',label:'CONNECTION UNKNOWN',detail:'Cannot reach Firebase. Check this device’s network; Pi power state is unknown.'};
 if(cloudReachable===null)return {code:'checking',state:'checking',label:'CONNECTING',detail:'Checking Firebase for fresh Pi reports…'};
 if(node){try{if(JSON.parse(node.payload_json)?.demo)return {code:'demo',state:'unknown',label:'SIMULATED DATA',detail:'The preview is receiving simulated reports.'};}catch{}}
 if(fresh)return {code:'connected',state:'connected',label:'PI CONNECTED',detail:'Fresh sensor reports received through Firebase.'};
 let age=null;
 if(node){try{const p=JSON.parse(node.payload_json);if(!p||!finite(node.captured_epoch)||!finite(node.received_ms)||(p.device_id&&p.device_id!=='bracelet-01'))throw Error();age=Math.max(now-node.captured_epoch,now-node.received_ms/1000);if(node.captured_epoch>now+5||node.received_ms/1000>now+5)throw Error();}catch{return {code:'invalid',state:'unknown',label:'PI DATA UNAVAILABLE',detail:'Received an invalid, mismatched or future-dated packet. Check device identity and clock.'};}}
 if(age!==null&&age<=8)return {code:'connected',state:'connected',label:'PI CONNECTED',detail:'Waiting for the next sensor report.'};
 if((age??waitingSeconds)<=PI_LINK_GRACE_S)return {code:'reconnecting',state:'reconnecting',label:'PI RECONNECTING',detail:'Waiting for a fresh Pi report. The preview retries automatically.'};
 if(pendingSeconds>3)return {code:'cloud_checking',state:'unknown',label:'CHECKING CONNECTION',detail:'Cloud response is delayed. Pi connection is not confirmed.'};
 return {code:'disconnected',state:'disconnected',label:'PI DISCONNECTED',detail:`No fresh Pi reports for more than ${PI_LINK_GRACE_S} seconds. Check Pi power, Internet and the sensor service.`};
}
export function pulseDisplay(n){return finite(n)?n>100?'100+':n.toFixed(1):'—';}
export class PulseHold {
 constructor(){this.clear();}
 clear(){this.value=null;this.at=null;this.duration=0;}
 update(s,now){
  const p=s?.p,live=p?.heart_rate;
  if(!s?.fresh||p?.optical_contact!==true||!String(p.optical_status||'').startsWith('Connected')||!finite(live)||live<=0){this.clear();return {value:null,held:false,remaining:0,live:null};}
  if(p.pulse_provisional===true){this.clear();return {value:live,held:false,remaining:0,live};}
  const band=v=>v>100?3:v>80?2:v>=60?1:0;
  const upwardCrossing=(live>80&&this.value!==null&&this.value<=80)||(live>100&&this.value!==null&&this.value<=100);
  const mpuBandShift=Boolean(p?.mpu_motion_state)&&this.value!==null&&this.value<=80&&band(live)!==band(this.value);
  if(this.at===null||now<this.at||now-this.at>=this.duration||upwardCrossing||mpuBandShift){this.value=live;this.at=now;this.duration=live>80?60:30;}
  return {value:this.value,held:true,remaining:Math.max(0,Math.ceil(this.duration-(now-this.at))),duration:this.duration,live};
 }
}
export function validate(s){s=s?{...defaults,...s,boundary_shape:s.boundary_shape??'circle'}:s;if(!s||s.schema!==1||typeof s.boundary_enabled!=='boolean')throw Error('Invalid settings');for(const [k,a,b] of [['pulse_limit',30,240],['pulse_hold_s',0,300],['boundary_hold_s',0,300],['lat',-90,90],['lon',-180,180],['radius_m',5,50000],['wifi_loss_hold_s',0,300],['square_side_m',.1,100000],['gps_loss_s',30,60]])if(!finite(s[k])||s[k]<a||s[k]>b)throw Error('Invalid '+k);if(typeof s.wifi_enabled!=='boolean'||typeof s.wifi_ssid!=='string'||new TextEncoder().encode(s.wifi_ssid).length>32||(s.wifi_enabled&&!s.wifi_ssid))throw Error('Invalid school Wi-Fi settings');if(!['circle','square'].includes(s.boundary_shape))throw Error('Invalid boundary shape');return Object.fromEntries(Object.keys(defaults).map(k=>[k,s[k]]));}
export function distance(a,b,c,d){const r=Math.PI/180,x=Math.sin((c-a)*r/2)**2+Math.cos(a*r)*Math.cos(c*r)*Math.sin((d-b)*r/2)**2;return 6371000*2*Math.asin(Math.sqrt(Math.min(1,x)));}
export function boundaryMetrics(c,lat,lon){const metres=distance(c.lat,c.lon,lat,lon),north=(lat-c.lat)*Math.PI/180*6371000,delta=((lon-c.lon+180)%360+360)%360-180,east=delta*Math.PI/180*6371000*Math.cos(c.lat*Math.PI/180),square=c.boundary_shape==='square',limit=square?c.square_side_m/2:c.radius_m,value=square?Math.max(Math.abs(north),Math.abs(east)):metres;return {metres,north,east,value,limit,outside:value>limit,experimental:square&&c.square_side_m<5};}
export function snapshot(node,now,settings=defaults){let p;try{p=JSON.parse(node?.payload_json);}catch{}const fresh=!!p&&finite(node.captured_epoch)&&finite(node.received_ms)&&now-node.captured_epoch<=5&&now-node.received_ms/1000<=5&&node.captured_epoch<=now+5&&node.received_ms/1000<=now+5&&(!p.device_id||p.device_id==='bracelet-01');if(!fresh)return {fresh:false,p:null,motion:'UNKNOWN',optical:'UNKNOWN',gps:'UNKNOWN',fix:false,metres:null,presence:'UNKNOWN',pulseAlert:false,outside:false,fingerContact:false,pulseKnown:false,fingerState:'unknown',fingerStatus:'Waiting for fresh Pi report',fingerContactSeconds:null};
const motion=String(p.motion_status||'').startsWith('Connected')?'CONNECTED':p.motion_status?'DISCONNECTED':'UNKNOWN';
const optical=String(p.optical_status||'').startsWith('Connected')?'CONNECTED':p.optical_status?'DISCONNECTED':'UNKNOWN';
const gpsConnected=typeof p.gps_connected==='boolean'?p.gps_connected:p.gps_tone==='error'?false:p.gps_status?true:null;
const gps=gpsConnected===true?'CONNECTED':gpsConnected===false?'DISCONNECTED':'UNKNOWN';
const zeroSat=gpsConnected===true&&p.satellites===0;const fix=!zeroSat&&gpsConnected===true&&p.gps_tone==='ok'&&finite(p.lat)&&finite(p.lon)&&Math.abs(p.lat)<=90&&Math.abs(p.lon)<=180;
const geometry=fix&&settings.boundary_enabled?boundaryMetrics(settings,p.lat,p.lon):null;const metres=geometry?.metres??null;
const w=p.wifi||{},wifiKnown=w.known===true&&typeof w.connected==='boolean'&&finite(w.age_seconds)&&w.age_seconds>=0&&w.age_seconds<=6;
const presence=!p.demo&&wifiKnown&&gpsConnected!==null&&w.connected===gpsConnected
 ?(w.connected?'IN SCHOOL':'STUDENT OUT'):'UNKNOWN';
const fingerContact=optical==='CONNECTED'&&p.optical_contact===true;
const pulseKnown=p.pulse_provisional!==true&&fingerContact&&finite(p.heart_rate);
const fingerState=p.finger_state||(optical!=='CONNECTED'?'sensor_unavailable':fingerContact?'contact':'no_finger');
const fingerStatus=p.finger_status||(optical!=='CONNECTED'?'Optical sensor disconnected':fingerContact?'Finger detected on sensor':'Place finger gently on MAX30102 sensor');
const fingerContactSeconds=finite(p.finger_contact_s)?p.finger_contact_s:null;
return {fresh:true,p,motion,optical,gps,fix,zeroSat,metres,presence,geometry,wifiKnown,fingerContact,pulseKnown,fingerState,fingerStatus,fingerContactSeconds,pulseAlert:pulseKnown&&p.heart_rate>settings.pulse_limit};}
export class Decisions{
 constructor(){this.reset();}
 reset(){this.starts={};this.pulseGapSince=null;this.pulseState={state:'no_reading',elapsed:0,remaining:PULSE_MIN_HOLD_S,hold:PULSE_MIN_HOLD_S,limit:defaults.pulse_limit,bpm:null};}
 update(s,c,now){
  const out=[],pulseHold=pulseHoldSeconds(c),limit=c?.pulse_limit??defaults.pulse_limit;
  if(!s?.fresh){
   this.starts={};this.pulseGapSince=null;
   this.pulseState={state:'no_reading',elapsed:0,remaining:pulseHold,hold:pulseHold,limit,bpm:null};
   return out;
  }
  const hasContactInfo=typeof s.fingerContact==='boolean'||typeof s.p?.optical_contact==='boolean';
  const contact=s.fingerContact===true||(s.fingerContact===undefined&&s.p?.optical_contact===true);
  const pulseKnown=s.pulseKnown===true||(s.pulseKnown===undefined&&!hasContactInfo&&Boolean(s.pulseAlert));
  const hr=finite(s.p?.heart_rate)?s.p.heart_rate:null;
  let pulseGrace=false;
  if(pulseKnown)this.pulseGapSince=null;
  else if(contact&&this.starts.pulse!==undefined){
   if(this.pulseGapSince===null)this.pulseGapSince=now;
   pulseGrace=now-this.pulseGapSince<=PULSE_GAP_GRACE_S;
  }else this.pulseGapSince=null;
  const pulseHigh=Boolean(s.pulseAlert);
  if((!pulseKnown&&!pulseGrace)||(!pulseHigh&&!pulseGrace)){delete this.starts.pulse;this.pulseGapSince=null;}
  else{
   if(this.starts.pulse===undefined){
    const piElapsed=finite(s.p?.website_status?.pulse_high_elapsed_s)?Math.max(0,s.p.website_status.pulse_high_elapsed_s):0;
    this.starts.pulse=now-piElapsed;
   }
   if(now-this.starts.pulse>=pulseHold&&(pulseKnown||!hasContactInfo))out.push('pulse');
  }
  const elapsed=this.starts.pulse!==undefined?Math.max(0,now-this.starts.pulse):0;
  const remaining=Math.max(0,pulseHold-elapsed);
  const state=out.includes('pulse')?'alarm':pulseGrace?'paused':this.starts.pulse!==undefined?'counting':pulseKnown?'normal':contact?'acquiring':'no_reading';
  this.pulseState={state,elapsed,remaining,hold:pulseHold,limit,bpm:pulseKnown?hr:null};
  for(const [key,yes,hold]of [['student_out',s.presence==='STUDENT OUT',c.wifi_loss_hold_s],['gps_lost',s.zeroSat,c.gps_loss_s]]){
   if(!yes){delete this.starts[key];continue;}
   if(this.starts[key]===undefined){const e=key==='gps_lost'&&finite(s.p?.website_status?.gps_zero_elapsed_s)?Math.max(0,s.p.website_status.gps_zero_elapsed_s):0;this.starts[key]=now-e;}
   if(now-this.starts[key]>=hold)out.push(key);
  }
  return out;
 }
}
