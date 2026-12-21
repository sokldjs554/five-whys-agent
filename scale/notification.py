"""Reconstruct old notification vs polling costs from the already published control artifact."""
from zipfile import ZipFile
import json,statistics as st,csv,gzip,math
from pathlib import Path
z=ZipFile(Path(__file__).parent/'../experiments/five-whys/results/raw/controls.zip')
def pct(a):return sorted(a)[math.ceil(len(a)*.95)-1] if a else None
def avg(a):return round(st.mean(a),2) if a else None
out=[]
for c in ('polling','redis'):
    def data(file):
        b=z.read('runs/'+c+'/'+file)
        if file.endswith('.gz'):b=gzip.decompress(b)
        return [json.loads(x) for x in b.splitlines()]
    e=data('engine.jsonl')
    a=data('raw.jsonl.gz')
    wakes={}
    took={}
    for x in e:
        if x['kind']=='redis-dequeue':wakes[x['pid']]=x['t']
        elif x['kind']=='take':
            v=wakes.pop(x['pid'],None)
            took[x['job']]=None if v is None else round((x['t']-v)*1000,3)
    for test in ['pulse','comparison']:
        rows=[x for x in a if x['case'].startswith(test) and x['ok']]
        gaps=[took[x['id']] for x in rows if took[x['id']]!=None]
        out.append(dict(path=c,experiment=test,n=len(rows),observedNotifications=len(gaps),
                 notificationToClaimMs=avg(gaps),notificationToClaimP95=pct(gaps),
                 acceptMs=avg([x['submitMs'] for x in rows]),queue=avg([x['queue'] for x in rows]),
                 inference=avg([x['infer'] for x in rows]),total=avg([x['ms'] for x in rows]),
                 p95=round(pct([x['ms'] for x in rows]),2)))
with open(Path(__file__).parent/'results/notification.csv','w') as f:
    w=csv.DictWriter(f,fieldnames=list(out[0]),lineterminator='\n');w.writeheader();w.writerows(out)
