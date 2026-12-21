"""Recompute summary.csv from independent HTTP observations, not averages of p95s."""
import csv,sys,math,statistics,itertools
from pathlib import Path
from collections import defaultdict,Counter

base=Path(sys.argv[1] if len(sys.argv)>1 else 'results/lab')
def load(name):
 with (base/(name+'.csv')).open() as f:return list(csv.DictReader(f))
def save(name,rows):
 with (base/(name+'.csv')).open('w',newline='') as f:
  w=csv.DictWriter(f,rows[0],lineterminator='\n')
  w.writeheader();w.writerows(rows)
def num(r,k):return float(r[k] or 0)
def total(rs,k):return sum(int(r[k] or 0) for r in rs)
def pct(d,p):return sorted(d)[math.ceil(len(d)*p/100)-1] if d else ''
def div(n,d):return round(n/d,4) if d else ''
def mean(xs):return div(sum(xs),len(xs))

req=defaultdict(list)
for r in load('requests'):req[r['run']].append(r)
groups=defaultdict(list)
cases=load('cases')
assert len(req)==len(cases)==len(set(r['run'] for r in cases))
names='tag kind path workers slots models batch n rate'.split()
for c in cases:
 rows=req[c['run']]
 assert sorted(int(r['i']) for r in rows)==list(range(int(c['n'])))
 good=[r for r in rows if r['ok']=='True']
 assert len(good)==int(c['done'])
 assert sum(r['valid']=='True' for r in good)==int(c['valid'])
 assert sum(r['code'] in ('202','200') for r in rows)==int(c['admitted'])
 assert sum(r['code']=='429' for r in rows)==int(c['limit'])
 assert sum(int(r['code'])>=500 for r in rows)==int(c['errors'])
 assert total(good,'calls')==int(c['calls'])
 assert total(good,'cache')==int(c['cached'])
 for p in (50,95,99):
  if good:assert pct([num(r,'ms') for r in good],p)==num(c,'p'+str(p))
 if c['tag']=='warm':continue
 groups[tuple(c[k] for k in names)].append(c)
def metrics(cs,rows):
 good=[r for r in rows if r['ok']=='True']
 admitted=sum(r['code'] in ('200','202') for r in rows)
 hits=total(good,'cache')
 valid=sum(r['valid']=='True' for r in good)
 elapsed=sum(num(c,'elapsed') for c in cs)
 span=sum(max(num(r,'at') for r in req[c['run']])-min(num(r,'at') for r in req[c['run']]) for c in cs)
 n=len(rows)
 limited=sum(r['code']=='429' for r in rows)
 calls=total(good,'calls')
 ms=[num(r,'ms') for r in good]
 inf=[num(r,'model') for r in good if num(r,'calls')]
 jobs=[r for r in good if num(r,'calls') or r['t']=='infra']
 queue=[num(r,'queue') for r in jobs]
 tok=total(good,'tokens')
 return dict(repeats=len(cs),offered=n,admitted=admitted,admitPct=div(100*admitted,n),done=len(good),
  completePct=div(100*len(good),n),valid=valid,validPct=div(100*valid,len(good)),elapsed=round(elapsed,4),
  issuedRps=div(n,span),tps=div(len(good),elapsed),modelTps=div(calls,elapsed),calls=calls,hits=hits,hitPct=div(100*hits,len(good)),
  generated=tok,genPerSec=div(tok,elapsed),inferenceMs=mean(inf),queueMs=mean(queue),queue95=pct(queue,95),
  avgMs=mean(ms),p50=pct(ms,50),p95=pct(ms,95),p99=pct(ms,99),
  limited=limited,limitPct=div(100*limited,n),serverErrors=sum(int(r['code'])>=500 for r in rows),
  timeouts=sum('Timeout' in r['error'] for r in rows),clientErrors=sum(bool(r['error']) for r in rows))
summary=[];split=[];byworker=[]
for key,cs in groups.items():
 params=dict(zip(names,key))
 rows=list(itertools.chain.from_iterable(req[c['run']] for c in cs))
 item=dict(**params,**metrics(cs,rows),miss=total(cs,'miss'),duplicate=total(cs,'dup'),
  peakMiB=max(num(c,'peak') for c in cs),cpuPct=mean([num(c,'cpu') for c in cs]),activeSample=max(int(c['active']) for c in cs))
 summary.append(item)
 if item['kind']=='mix':
  for t in ['model','cache','hold']:
   split.append(dict(**params,traffic=t,**metrics(cs,[r for r in rows if r['t']==t])))
 for c in cs:
  for (worker,server),n in sorted(Counter((r['worker'],r['server']) for r in req[c['run']] if r['ok']=='True' and r['worker']).items()):
   byworker.append(dict(run=c['run'],worker=worker,server=server,done=n,tps=div(n,num(c,'elapsed'))))
save('summary',summary)
if split:save('mixed',split)
save('workers',byworker)
print('verified',len(cases),'waves with warmups.',len(summary),'reported cells')
for k in ['offered','done','valid','limited','serverErrors','clientErrors','miss','duplicate','calls','hits']:
 print(k,sum(x[k] for x in summary))
