"""Durable bounded Pi outbox; network work never runs on the sensor thread."""
import json
import os
from pathlib import Path
import sqlite3
import threading
import time
import uuid
from cloud_client import CloudHTTP,validate_cloud


class CloudPublisher:
    def __init__(self,config_path,state_dir):
        self.path=Path(config_path);self.state_dir=Path(state_dir);self.lock=threading.RLock()
        self.stop_event=threading.Event();self.thread=None;self.db=None;self.client=None
        self.enabled=False;self.connected=False;self.error=None;self.dropped=0;self.bytes=0;self.count=0;self.sent=0
        self.config=None;self.stamp=None;self.last_check=0
        self.generation=0
        self.reload()

    def reload(self):
        if time.monotonic()-self.last_check<2:return
        self.last_check=time.monotonic()
        try:
            stamp=self.path.stat().st_mtime_ns
            if stamp==self.stamp:return
            value=json.loads(self.path.read_text(encoding='utf-8'))
            if value.get('enabled') is not True:
                with self.lock:self.enabled=False;self.connected=False;self.config=None;self.client=None;self.stamp=stamp
                return
            config=validate_cloud(value)
            with self.lock:
                if self.config and any(self.config.get(k)!=config.get(k) for k in ('url','device_id')) and self.count:
                    raise ValueError('Outbox must drain before changing cloud/device identity')
                if self.db is None:
                    self.state_dir.mkdir(parents=True,exist_ok=True)
                    self.db=sqlite3.connect(self.state_dir/'cloud-outbox.sqlite3',check_same_thread=False)
                    self.db.execute('PRAGMA journal_mode=WAL');self.db.execute('PRAGMA synchronous=NORMAL')
                    self.db.execute('CREATE TABLE IF NOT EXISTS outbox(id INTEGER PRIMARY KEY,uid TEXT UNIQUE,payload TEXT)')
                    self.db.execute('CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY,value TEXT)')
                    binding=config['url']+'|'+config['device_id']
                    old=self.db.execute('SELECT value FROM metadata WHERE key=?',('binding',)).fetchone()
                    self.count,self.bytes=self.db.execute('SELECT count(*),coalesce(sum(length(payload)),0) FROM outbox').fetchone()
                    if old and old[0]!=binding and self.count:raise ValueError('Existing outbox belongs to another cloud/device')
                    self.db.execute('INSERT OR REPLACE INTO metadata VALUES(?,?)',('binding',binding))
                    old=self.db.execute('SELECT value FROM metadata WHERE key=?',('dropped',)).fetchone();self.dropped=int(old[0]) if old else 0
                    self.db.commit()
                binding=config['url']+'|'+config['device_id']
                old=self.db.execute('SELECT value FROM metadata WHERE key=?',('binding',)).fetchone()
                if old and old[0]!=binding and self.count:raise ValueError('Existing outbox belongs to another cloud/device')
                self.db.execute('INSERT OR REPLACE INTO metadata VALUES(?,?)',('binding',binding));self.db.commit()
                new_client=CloudHTTP(config)
                self.config=config;self.client=new_client;self.enabled=True;self.stamp=stamp;self.error=None
                self.generation+=1
            if self.thread is None:
                self.thread=threading.Thread(target=self.run,daemon=True);self.thread.start()
        except FileNotFoundError:
            with self.lock:self.enabled=False;self.connected=False;self.error='Cloud certificate file not found' if self.path.exists() else None
        except Exception as exc:
            with self.lock:self.enabled=False;self.connected=False;self.error=str(exc) if isinstance(exc,ValueError) else type(exc).__name__

    def submit(self,packet):
        self.reload()
        with self.lock:
            if not self.enabled:return False
            try:
                packet=dict(packet)
                if packet.get('device_id') not in (None,self.config['device_id']):raise ValueError('Pi identity does not match its cloud destination; packet not queued')
                packet['device_id']=self.config['device_id']
                payload=json.dumps(packet,allow_nan=False,separators=(',',':'))
                if self.bytes+len(payload)>100*1024*1024:
                    self.dropped+=1;self.error='100 MiB outbox full; new packets not queued'
                    self.db.execute('INSERT OR REPLACE INTO metadata VALUES(?,?)',('dropped',str(self.dropped)));self.db.commit();return False
                self.db.execute('INSERT INTO outbox(uid,payload) VALUES(?,?)',(uuid.uuid4().hex,payload));self.db.commit()
                self.bytes+=len(payload);self.count+=1
                return True
            except Exception as exc:self.error='Outbox write failed: '+type(exc).__name__;return False

    def run(self):
        while not self.stop_event.is_set():
            with self.lock:
                client=self.client;config=self.config
                rows=[]
                if self.enabled:
                    if config.get('provider')=='firebase':
                        # Send the newest sample alongside the oldest queued records after an outage.
                        rows=self.db.execute('SELECT id,uid,payload FROM outbox ORDER BY id DESC LIMIT 1').fetchall()
                        if rows:
                            rows.extend(self.db.execute('SELECT id,uid,payload FROM outbox WHERE id < ? ORDER BY id LIMIT 9',(rows[0][0],)).fetchall())
                    else:
                        rows=self.db.execute('SELECT id,uid,payload FROM outbox ORDER BY id LIMIT 10').fetchall()
                while len(rows)>1 and sum(len(row[2]) for row in rows)>800_000:rows.pop()
            if not rows or client is None:
                self.stop_event.wait(.2);continue
            try:
                result=client.request('/v1/devices/'+config['device_id']+'/telemetry',
                    dict(packets=[dict(upload_id=uid,packet=json.loads(payload)) for _,uid,payload in rows]))
                acknowledged=set(result.get('acknowledged',[]))
                with self.lock:
                    for key,uid,payload in rows:
                        if uid in acknowledged:
                            self.db.execute('DELETE FROM outbox WHERE id=?',(key,));self.bytes-=len(payload);self.count-=1;self.sent+=1
                    self.db.commit();self.connected=True
                    self.error=None if acknowledged else 'Cloud did not acknowledge this batch'
                if not acknowledged:self.stop_event.wait(2)
            except Exception as exc:
                with self.lock:self.connected=False;self.error='Cloud upload failed: '+type(exc).__name__
                self.stop_event.wait(2)

    def snapshot(self):
        with self.lock:return dict(enabled=self.enabled,connected=self.connected,queued_packets=self.count,
            queued_bytes=self.bytes,sent_packets=self.sent,dropped_packets=self.dropped,error=self.error or getattr(self.client,'maintenance_error',None),
            device_id=self.config['device_id'] if self.config else None,configuration_generation=self.generation)

    def close(self):
        self.stop_event.set()
        if self.thread:self.thread.join(timeout=6)
        if self.db and (not self.thread or not self.thread.is_alive()):self.db.close()
