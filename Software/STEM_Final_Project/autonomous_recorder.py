"""Bounded background raw recording, never inventing supervised labels."""
import json
from pathlib import Path
import queue
import shutil
import sqlite3
import threading
import time

class Recorder:
    def __init__(self,state_dir,max_bytes=128*1024*1024,retention_s=86400):
        self.path=Path(state_dir)/'sensor-dataset.sqlite3';self.limit=max_bytes;self.retention=retention_s
        self.queue=queue.Queue(maxsize=64);self.stop=threading.Event();self.lock=threading.Lock()
        self.value=dict(enabled=True,rows=0,bytes=0,dropped=0,error=None,label_source='unlabelled')
        self.thread=threading.Thread(target=self.run,daemon=True);self.thread.start()
    def submit(self,packet):
        try:self.queue.put_nowait(dict(packet))
        except queue.Full:
            with self.lock:self.value['dropped']+=1
    def snapshot(self):
        with self.lock:return dict(self.value,queued=self.queue.qsize())
    def run(self):
        db=None
        try:
            self.path.parent.mkdir(exist_ok=True,parents=True)
            db=sqlite3.connect(self.path);db.execute('PRAGMA journal_mode=WAL');db.execute('PRAGMA synchronous=NORMAL')
            db.execute('CREATE TABLE IF NOT EXISTS samples(id INTEGER PRIMARY KEY,ts REAL,packet_json TEXT,motion_json TEXT,optical_json TEXT,gps_json TEXT,bytes INTEGER,label_source TEXT)')
            db.execute('CREATE INDEX IF NOT EXISTS samples_time ON samples(ts)');db.commit()
            count,used=db.execute('SELECT COUNT(*),COALESCE(SUM(bytes),0) FROM samples').fetchone()
            while not self.stop.is_set() or not self.queue.empty():
                try:p=self.queue.get(timeout=.2)
                except queue.Empty:continue
                try:
                    if shutil.disk_usage(self.path.parent).free<100*1024*1024:raise OSError('Low disk space; automatic recording paused')
                    all_json=json.dumps(p,allow_nan=False,separators=(',',':'))
                    motion=json.dumps({k:p.get(k) for k in ('accel','gyro','temperature','imu_samples','motion_status')},allow_nan=False)
                    optical=json.dumps({k:p.get(k) for k in ('red','ir','waveform','heart_rate','spo2','pulse_amplitude','pulse_quality','optical_contact','optical_status','pulse_provisional')},allow_nan=False)
                    gps=json.dumps({k:p.get(k) for k in ('lat','lon','gps_status','gps_tone','satellites','speed','altitude')},allow_nan=False)
                    size=sum(len(x.encode('utf-8')) for x in (all_json,motion,optical,gps))
                    if size>self.limit:raise ValueError('Recording packet exceeds storage limit')
                    cutoff=time.time()-self.retention
                    removed,removed_bytes=db.execute('SELECT COUNT(*),COALESCE(SUM(bytes),0) FROM samples WHERE ts < ?',(cutoff,)).fetchone()
                    if removed:db.execute('DELETE FROM samples WHERE ts < ?',(cutoff,));count-=removed;used-=removed_bytes
                    while used+size>self.limit:
                        removed,removed_bytes=db.execute('SELECT COUNT(*),COALESCE(SUM(bytes),0) FROM (SELECT bytes FROM samples ORDER BY id LIMIT 100)').fetchone()
                        db.execute('DELETE FROM samples WHERE id IN (SELECT id FROM samples ORDER BY id LIMIT 100)');count-=removed;used-=removed_bytes
                    db.execute('INSERT INTO samples(ts,packet_json,motion_json,optical_json,gps_json,bytes,label_source) VALUES(?,?,?,?,?,?,?)',(p.get('captured_epoch',time.time()),all_json,motion,optical,gps,size,'unlabelled'));db.commit()
                    count+=1;used+=size
                    if count%100==0:db.execute('PRAGMA wal_checkpoint(TRUNCATE)')
                    with self.lock:self.value.update(rows=count,bytes=used,error=None)
                except (OSError,ValueError,sqlite3.Error) as exc:
                    if db:
                        db.rollback();count,used=db.execute('SELECT COUNT(*),COALESCE(SUM(bytes),0) FROM samples').fetchone()
                    with self.lock:self.value['error']=str(exc);self.value['dropped']+=1
                finally:self.queue.task_done()
        except (OSError,sqlite3.Error) as exc:
            with self.lock:self.value['error']=str(exc);self.value['enabled']=False
        finally:
            if db:db.close()
    def close(self):self.stop.set();self.thread.join(timeout=3)
