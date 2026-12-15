"""Export only numeric synthetic observations and controlled labels. No service.log or environment."""
import csv,json,sys,collections
from pathlib import Path
out=Path(sys.argv[1])
out.mkdir(exist_ok=True,parents=True)
def read(d,name):
 p=d/(name+'.jsonl')
 if p.exists():
  for s in p.open():yield json.loads(s)
def save(file,rows,fields):
 with (out/(file+'.csv')).open('w',newline='') as f:
  w=csv.DictWriter(f,fields.split(),lineterminator='\n');w.writeheader();w.writerows(rows)
cases=[];requests=[];samples=[]
for src in sys.argv[2:]:
 d=Path(src)
 assert d.is_dir()
 ids=set()
 for c in read(d,'cases'):
  v,w,s,m,b=c.pop('cfg')
  ids.add(c['run'])
  cases.append(dict(suite=d.name,path=v,workers=w,slots=s,models=m if s else 0,batch=int(b),**c))
 workers={}
 for r in read(d,'requests'):
  assert r['run'] in ids
  if r.get('worker'):
   k=r['run'],r['worker']
   r['worker']=workers.setdefault(k,len(workers)+1)
  requests.append(r)
 paced=iter(c for c in cases if c['run'] in ids and c['rate'])
 current=None
 for x in read(d,'samples'):
  if 'sampleError' not in x:
   if not current or (x['tag'],x['rep'])!=(current['tag'],current['rep']):
    current=next(paced)
    assert (current['tag'],current['rep'])==(x['tag'],x['rep'])
   x['run']=current['run']
  samples.append(dict(suite=d.name,**x))
 assert next(paced,None)==None
save('cases',cases,'run suite path workers slots models batch tag rep n kind rate elapsed admitted done valid tps p50 p95 p99 queue active peak cpu miss dup limit errors timeouts calls cached')
save('requests',requests,'run i t q at code admit depth queue model calls cache tokens status worker attempts server ok valid ms error')
save('samples',samples,'suite run tag rep t active rss sampleError')
print(len(cases),len(requests),len(samples))
