"""Recompute joint statistics from client records. No production or credential dependencies."""
from collections import defaultdict,Counter
from pathlib import Path
from statistics import mean
import csv,json,math,re
base=Path(__file__).resolve().parent/'results'
def read(path):return [json.loads(l) for l in path.read_text().splitlines()] if path.is_file() else []
def save(name,rows):
 if not rows:return
 with (base/(name+'.csv')).open('w',newline='') as f:
  w=csv.DictWriter(f,list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
def div(n,d):return round(n/d,4) if d else None
def avg(values):
 a=[v for v in values if v!=None]
 return round(mean(a),3) if a else None
def pct(values,p=95):
 a=sorted(v for v in values if v!=None)
 return round(a[math.ceil(len(a)*p/100)-1],3) if a else None
def stats(rows):
 return dict(avgMs=avg(rows),p50=pct(rows,50),p95=pct(rows),p99=pct(rows,99))
def resource(text):
 mem=cpu=broker=0
 for line in text.splitlines():
  name,m,r=line.strip().split()
  if '<unknown>' in (m,r):continue
  used=int(r.removesuffix('Mi'))
  mem+=used
  if name.startswith(('broker','sentinel')):broker+=used
  cpu+=int(m.removesuffix('m'))
 return cpu,mem,broker
def grouped(seq,fn):
 d=defaultdict(list)
 for r in seq:d[fn(r)].append(r)
 return d
def answer(r):
 if r.get('status')!='answered' or r.get('calls')!=1 or not r.get('tokens'):return False
 ids=r.get('refs') or []
 if r['q']==0:return 'change:2' in ids and any(i.startswith('log:') for i in ids)
 return {i.split(':')[1] for i in ids}=={'2025-11-14-db-connection-pool','2025-01-17-cache-stampede'}
def bursts(folder='paired'):
 out=[]
 for file in sorted((base/folder).glob('v??.jsonl')):
  for (kind,n,rate),g in grouped(read(file),lambda r:(r['kind'],r['n'],r['rate'])).items():
   if n==6: continue
   assert len(g)==3 and {row['repeat'] for row in g}=={0,1,2}
   rows=sum((x['rows'] for x in g),[])
   assert len(rows)==3*n==len({x['id'] for x in rows})
   accepted=[x for x in rows if x['code'] in (200,202)]
   good=[x for x in accepted if x.get('commits')==1 and x.get('response')==200]
   lat=[x['ms'] for x in good]
   t=sum(x['elapsed'] for x in g)
   assert all(x['valid'] and (kind=='infra' or answer(x)) for x in good)
   usage=[resource(x['usage']) for x in g]
   out.append(dict(version=file.stem,kind=kind,n=n,rate=rate,repeats=len(g),sent=len(rows),
    accepted=len(accepted),complete=len(good),valid=sum(x['valid'] for x in good),
    completePct=div(100*len(good),len(rows)),tps=div(len(good),t),**stats(lat),
    waitMs=avg(x.get('queue') for x in good),wait95=pct(x.get('queue') for x in good),
    inferMs=avg(x.get('model') for x in good),calls=sum(x['calls'] or 0 for x in good),tokensPerSec=div(sum(x['tokens'] or 0 for x in good),t),
    depth=max(x.get('depth') or 0 for x in rows),rate429=sum(x.get('cause')=='rate' for x in rows),queue429=sum(x.get('cause')=='queue' for x in rows),
    pct429=div(100*sum(x['code']==429 for x in rows),len(rows)),serverErrors=sum(x['code']>=500 or (x.get('response',0) or 0)>=500 for x in rows),
    clientErrors=sum(bool(x.get('error')) for x in rows),timeouts=sum('Timeout' in str(x.get('error')) for x in rows),
    unconfirmed=len(accepted)-len(good),multi=sum((x.get('commits') or 0)>1 for x in rows),
    sampledCpuM=avg(c for c,m,b in usage),maxSampleMiB=max(m for c,m,b in usage),redisMiB=avg(b for c,m,b in usage)))
 save('pair' if folder=='paired' else 'final-pair',out)
def soak():
 out=[];windows=[];series=[];workers=[];autos=[]
 for test in ['aborted-node','control','chained','hour-race','hour-sync','hour','drain-stable','drain','leader-first','leader-sync','leader-timeout','leader','replicas','settled','hour-retry']:
  root=base/test; events=read(root/'events.jsonl')
  if not events:continue
  named=lambda name:[e for e in events if e['event']==name]
  probes=read(root/'availability.jsonl')
  resources=read(root/'resources.jsonl')
  for e in resources:
   cpu,ram,broker=resource(e['usage'])
   series.append(dict(run=test,t=e['t'],mCPU=cpu,MiB=ram,redisMiB=broker))
  data=[x for x in series if x['run']==test]
  rr=named('request')
  assert len({r['id'] for r in rr})==len(rr)
  assert all(answer(r) and r['commits']==1 for r in rr if r['ok'])
  bg=[r for r in rr if r['tag']=='background']
  for (tag,worker),rows in grouped(rr,lambda r:(r['tag'],r.get('worker','-'))).items():
   batch=next((e for e in named('batch') if e['tag']==tag),None)
   dur=(batch['done']/batch['tps']) if batch and batch['tps'] else (named('sustained')[0]['seconds'] if tag=='background' and named('sustained') else None)
   workers.append(dict(run=test,tag=tag,worker=worker,n=len(rows),ok=sum(x['ok'] for x in rows),tps=div(sum(x['ok'] for x in rows),dur),**stats([1000*x['wall'] for x in rows])))
  for b in named('scaled'):autos.append(dict(run=test,peak=b['peak'],downSec=b['down']))
  if not bg:continue
  valid=[r for r in bg if r['ok']]
  seconds=named('sustained')[0]['seconds'] if named('sustained') else max(r['t'] for r in bg)-min(r['t']-r['wall'] for r in bg)
  if named('sustained'):assert len(bg)==1801 and seconds>=3600
  codes=Counter(x for r in bg for x in r['codes'])
  out.append(dict(run=test,seconds=round(seconds,3),fullHour=bool(named('sustained')),sent=len(bg),
    accepted=sum(r['admitted'] for r in bg),single=sum(r.get('commits')==1 for r in bg),
    valid=len(valid),tps=div(len(valid),seconds),**stats([1000*r['wall'] for r in valid]),
    wait95=pct(r['queue'] for r in valid),modelMs=avg(r['model'] for r in valid),
    tokPerSec=div(sum(r['tokens'] for r in valid),seconds),reacquired=sum(r.get('attempts',0)>1 for r in bg),
    pending=sum(r['admitted'] and not r.get('commits') for r in bg),duplicate=sum(r.get('commits',0)>1 for r in bg),
    http429=codes[429],http5xx=sum(v for k,v in codes.items() if k>=500),transport=codes[0],
    reqWith5xx=sum(any(c>=500 for c in r['codes']) for r in bg),probes=len(probes),badProbes=sum(x['code']!=200 for x in probes),
    depth=max((x.get('active') or 0 for x in probes),default=0),
    cpuM=avg(x['mCPU'] for x in data),memMiB=avg(x['MiB'] for x in data),
    first5m=avg(x['MiB'] for x in data if x['t']<=300),last5m=avg(x['MiB'] for x in data if x['t']>=seconds-300),
    maxMiB=max((x['MiB'] for x in data),default=0),redisMiB=avg(x['redisMiB'] for x in data),
    redisFirst=avg(x['redisMiB'] for x in data if x['t']<=300),redisLast=avg(x['redisMiB'] for x in data if x['t']>=seconds-300)))
  for e in named('inject'):
   end=next((x for x in named('recovered') if x['test']==e['test'] and x['rep']==e['rep']),None)
   if not end:continue
   start=e['t'];finish=end['t']
   during=[p for p in probes if start<=p['t']<finish]
   vals=dict(run=test,event=e['test'],rep=e['rep'],t=start,recovery=end['elapsed'],
    checks=len(during),bad=sum(p['code']!=200 for p in during),
    maxProbeMs=max([x['ms'] for x in during] or [0]))
   for name,a,b in [('before',start-15,start),('during',start,finish),('after',finish,finish+15)]:
    here=[r for r in bg if a<=r['t']-r['wall']<b]
    vals[name+'N']=len(here)
    vals[name+'Pass']=sum(r['ok'] for r in here)
    vals[name+'P95']=pct(1000*r['wall'] for r in here)
    vals[name+'TPS']=div(sum(a<=r['t']<b for r in valid),b-a)
   windows.append(vals)
 save('soak',out);save('windows',windows);save('capacity',series);save('workers',workers);save('autoscale',autos)
def cold():
 lab=read(base/'cold.jsonl')
 assert len(lab)==30
 for q,rows in grouped(lab,lambda x:x['q']).items():
  assert len({r['digest'] for r in rows})==1 and len(rows)==6
  assert all(r['calls']==(q!=4) for r in rows)
 d=read(base/'public.jsonl')
 if d:
  assert len(d)==10
  for r in d:
   assert (r['timings']['trigger']=='startup')==(r['index']==0)
   assert r['recent']==(r['index']>0)
   assert sorted(r['refs'])==sorted(d[0]['refs'])
 for r in d:
  assert r['modelCalls']==1 and r['status']=='answered' and 'change:2' in r['refs']
 out=[]
 for key,rows in grouped(d,lambda r:(r['release'],r['index'])).items():
  ver,i=key
  out.append(dict(version=ver,index=i,n=len(rows),serverSec=avg(x['duration'] for x in rows),
   queueSec=avg(x['queueMs']/1000 for x in rows),workerSec=avg(x['timings']['workerMs']/1000 for x in rows),
   inferSec=avg(x['timings']['inferenceMs']/1000 for x in rows),clientSec=avg(x['wall'] for x in rows)))
 save('public',out)
bursts();bursts('stable');soak();cold()
def pacing():
 out=[]
 for f in sorted((base/'pacing').glob('v*-pacing.jsonl')):
  for mode,sets in grouped(read(f),lambda r:r['mode']).items():
   if mode=='warm':continue
   rows=sum([r['rows'] for r in sets],[])
   assert len(rows)==300==len({x['id'] for x in rows})
   ok=[x for x in rows if x.get('ok')]
   assert all(answer(x) and x['commits']==1 for x in ok)
   assert len(ok)==sum(202 in x['codes'] for x in rows)
   codes=Counter(c for r in rows for c in r['codes'])
   out.append(dict(version=sets[0]['version'],mode=mode,n=len(rows),http=sum(codes.values()),done=len(ok),completePct=div(100*len(ok),len(rows)),
    tps=div(len(ok),sum(r['duration'] for r in sets)),**stats([x['ms'] for x in ok]),http429=codes[429],http429Pct=div(100*codes[429],sum(codes.values())),
    retrySuccess=sum(len(r['codes'])>1 for r in ok),worstSlip=max(r['slip'] for r in rows)))
 save('pacing',out)
def quota(name='cpu'):
 rows=read(base/name/'cold-limit.jsonl')
 if not rows:return
 out=[]
 for version,items in grouped(rows,lambda x:x['version']).items():
  first=[r for r in items if r['q']==0]
  follow=[r for r in items if r['q']==1]
  out.append(dict(version=version,n=len(items),firstMs=avg(x['wall'] for x in first),warmMs=avg(x['wall'] for x in follow),
   initMs=avg(x['timings']['modelInitMs'] for x in first),prepareMs=avg(x['timings']['prepareMs'] for x in first),inferenceMs=avg(x['timings']['inferenceMs'] for x in first),
   peakMiB=round(max(x['cgroupPeak'] or 0 for x in items)/1048576,2)))
 save('quota' if name=='cpu' else name,out)
 assert len(rows)==75
 for group in grouped(rows,lambda x:x['q']).values():assert len({x['digest'] for x in group})==1
pacing();quota();quota('wide')
def scaling():
 rows=[]
 for folder in ['replicas','settled']:
  a=read(base/folder/'events.jsonl')
  for n in [1,2,4]:
   selected=[e for e in a if e.get('tag','').startswith(f'scale-n{n}-')]
   batches=[e for e in selected if e['event']=='batch']
   rr=[e for e in selected if e['event']=='request']
   assert len(rr)==48 and len(batches)==3 and all(e['ok'] for e in rr)
   rows.append(dict(run=folder,n=n,sent=len(rr),valid=sum(e['ok'] for e in rr),
    tps=div(len(rr),sum(e['n']/e['tps'] for e in batches)),redos=sum(e['attempts']>1 for e in rr),
    maxQueue=max(r['queue'] for r in rr),**stats([1000*r['wall'] for r in rr])))
 save('scale',rows)
scaling()
# Separate response success from the cluster ever returning to the intended topology.
def invariants():
 runs=[]
 for folder in ['aborted-node','chained','control','hour-race','hour-sync','hour','leader-first','leader-sync','leader-timeout','leader','replicas','settled','drain','drain-stable']:
  data=read(base/folder/'events.jsonl')
  if not data:continue
  def ev(name):return [x for x in data if x['event']==name]
  repeated=ev('replication')
  def correct(sample):
   return len(sample['brokers'])==3 and all(
    (r['direct']==2 and r['role']=='master') if r['name']==sample['master'] else
    (r['role']=='slave' and r['status']=='up' and r['upstream']==sample['address'] and not r['direct']) for r in sample['brokers'])
  if folder in ['leader','hour'] and ev('done'):assert repeated and all(map(correct,repeated))
  if folder=='leader':
   assert len(ev('leader-new'))==3==len(ev('leader-reclaimed'))==len(ev('leader-recovered'))
   assert all(x['present']=='1' for x in ev('leader-new'))
  req=ev('request')
  finished=ev('recovered')
  if folder=='hour' and ev('done') and not ev('fault-error'):
   assert {x['test'] for x in finished}=={'crashWorker','crashModel','crashRedis','nodeCrash','drain','roll'}
   assert len(finished)==18 and all(list(sorted(e['rep'] for e in all_events))==[0,1,2] for all_events in grouped(finished,lambda e:e['test']).values())
   assert len(repeated)==7 and len(ev('promoted'))==3 and len(ev('rejoined'))==3
   assert all(e['present']=='1' for e in ev('promoted'))
   assert ev('dlq')[0]['commits']==1 and ev('dlq')[0]['attempts']==2
   assert len(ev('scaled'))==1 and ev('scaled')[0]['peak']>2 and all(r['ok'] for r in req)
  runs.append(dict(run=folder,fullHour=len(ev('sustained')),injected=len(ev('inject')),recovered=len(finished),
   faultErrors=len(ev('fault-error')),checkedDirect=len(repeated),passedDirect=sum(map(correct,repeated)),observedSyncing=len(ev("replication-syncing")),closed=len(ev('done')),hpaCycles=len(ev('scaled')),
   allLoggedJobs=len(req),validated=sum(r['ok'] for r in req),claimsOverOne=sum(r.get('attempts',0)>1 for r in req),
   non200Stats=sum(r['code']!=200 for r in read(base/folder/'availability.jsonl'))))
 save('integrity',runs)
invariants()
def impact():
 p=base/'hour'
 if not p.exists():return
 probes=read(p/'availability.jsonl')
 out=[]
 with (base/'windows.csv').open() as f:
  rows=[x for x in csv.DictReader(f) if x['run']=='hour']
 for name,tests in grouped(rows,lambda x:x['event']).items():
  rec=[float(x['recovery']) for x in tests]
  longest=0
  for r in tests:
   a=float(r['t']);b=a+float(r['recovery'])
   valid=[s['t'] for s in probes if s['code']==200]
   longest=max([longest]+[y-x for x,y in zip(valid,valid[1:]) if y>=a and x<=b])
  val=dict(test=name,reps=len(rec),avg=avg(rec),min=min(rec),max=max(rec),longestGoodProbeGap=round(longest,3),
    failedProbes=sum(int(r['bad']) for r in tests),probes=sum(int(r['checks']) for r in tests))
  for tag in ['before','during','after']:
   v=rec if tag=='during' else [15 for r in tests]
   val[tag+'Tps']=div(sum(round(float(r[tag+'TPS'])*t) for t,r in zip(v,tests)),sum(v))
   val[tag+'N']=sum(int(r[tag+'N']) for r in tests)
   val[tag+'Pass']=sum(int(r[tag+'Pass']) for r in tests)
  out.append(val)
 save('impact',out)
impact()
