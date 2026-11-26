"""Export local raw datasets. Model predictions are not ground-truth labels."""
import argparse
import json
from pathlib import Path
import sqlite3

def main():
    p=argparse.ArgumentParser();p.add_argument('--sensor',choices=['all','motion','optical','gps'],default='all');p.add_argument('--database',default=str(Path(__file__).resolve().parent/'bracelet_state/sensor-dataset.sqlite3'));p.add_argument('--out',required=True);a=p.parse_args()
    column={'all':'packet_json','motion':'motion_json','optical':'optical_json','gps':'gps_json'}[a.sensor]
    db=sqlite3.connect(Path(a.database).resolve().as_uri()+'?mode=ro',uri=True)
    with Path(a.out).open('w',encoding='utf-8') as f:
        for ts,payload in db.execute('SELECT ts,'+column+' FROM samples ORDER BY id'):
            f.write(json.dumps(dict(captured_epoch=ts,sensor=a.sensor,label_source='unlabelled',data=json.loads(payload)))+'\n')
    db.close();print('Exported unlabelled raw data. Add independently verified labels before supervised training.')
if __name__=='__main__':main()
