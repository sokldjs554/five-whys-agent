"""Recompute the measured Kind waves. Elapsed times include client and port forwarding."""
import math,csv,json
from pathlib import Path
from collections import Counter
root=Path('results')
out=[];worker=[];recovery=[]
def table(file,rows):
 with (root/file).open('w') as f:
  w=csv.DictWriter(f,rows[0],lineterminator='\n');w.writeheader();w.writerows(rows)
for d in sorted(root.glob('kind[0-9]*')):
 a=[json.loads(s) for s in (d/'events.jsonl').read_text().splitlines()]
 def event(k):return [r for r in a if r['event']==k]
 def one(k,prop='elapsed'):
  rows=event(k)
  return rows[0][prop] if rows else ''
 assert event('passed')
 assert event('rollback')[0]['success']
 assert len(event('cgroup'))==4 and all(r['ready'] and r['started'] for r in event('pods')[0]['rows'])
 assert one('scale-peak','peak')>1 and event('autoscaler')[-1]['replicas']==1
 req=event('request')
 assert len(set(r['id'] for r in req))==len(req)
 assert all(r['calls']==1 and r['tokens'] and r['commits']==1 and r['valid'] and not r['cache'] for r in req)
 recovery.append(dict(run=d.name,n=len(req),generated=sum(r['tokens'] for r in req),
  liveSec=one('liveness-restart'),replacementSec=one('replaced'),jobSec=one('job-recovery'),
  modelReadySec=one('model-ready'),modelJobSec=one('model-recovered'),hpaPeak=one('scale-peak','peak'),
  downSec=one('downscale'),postTestsDLQ=one('passed','queue')['dead']))
 for key,w,m in [('scale1-',1,1),('scale2-',2,1),('scale4-',4,1),('two-models-',4,2)]:
  waves=[b for b in event('batch') if b['stage'].startswith(key)]
  if not waves:continue
  times=[]
  assert len(waves)==3
  for b in waves:
   rows=[x for x in req if x['stage']==b['stage']]
   assert len(rows)==b['n']==12 and Counter(r['worker'] for r in rows)==b['workers']
   times.extend(r['wall'] for r in rows)
   for name,count in b['workers'].items():
    worker.append(dict(run=d.name,stage=b['stage'],name=name,done=count,wallSec=b['elapsed'],tps=round(count/b['elapsed'],4)))
  out.append(dict(run=d.name,workers=w,models=m,slots=2*m,done=len(times),
   tps=round(len(times)/sum(b['elapsed'] for b in waves),4),p95Sec=sorted(times)[math.ceil(.95*len(times))-1]))
table('kind.csv',out);table('recovery.csv',recovery);table('kind-workers.csv',worker)
print('verified',sum(x['n'] for x in recovery),'unique results across',len(recovery),'installations')
