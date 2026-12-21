"""Score unchanged V16 and cumulative variants, independently of the retrieval implementation."""
import csv,gzip,json,math,sys,statistics as stats,collections
from pathlib import Path
def read(p):
 with (gzip.open(p,'rt') if str(p).endswith('.gz') else open(p)) as f:return [json.loads(line) for line in f]
def save(p,rows):
 with p.open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
def label(r):
 if r.get('doc')=='2025-01-17-cache-stampede':return 'cache' if r['section']=='근본 원인' else 'other'
 if r.get('doc')=='2025-11-14-db-connection-pool':return 'db' if r['section']=='근본 원인' else 'context'
 s=r.get('service');msg=r.get('message','').lower()
 if s=='order-service' and 'v2.4.0' in r.get('description','') and 'customer_ref' in r['description']:return 'D'
 if not r.get('ts','').startswith('2026-07-03T14:') or r.get('level') not in ['ERROR','WARN','FATAL']:return 'other'
 if s=='order-service' and 'hikaripool' in msg:return 'P'
 if s=='mysql' and 'slow query' in msg and 'customer_ref' in msg:return 'S'
 if s=='api-gateway' and 'order-service' in msg and '504' in msg:return 'G'
 return 'other'
def score(row):
 y=row['expected'];out=row['out'];src=out.get('sources',[])
 compare=y in ['R','X'];required={'db','cache'} if compare else set() if y=='H' else {'D','G' if y=='Y' else y}
 def tag(r):
  k=label(r)
  return 'A' if y=='A' and k in ['P','G','S'] else k
 lists=[s['data']['output'] for s in row.get('raw',out)['steps'] if s['tool'] in ('search_logs','list_change_events','search_past_incidents') and s['data'].get('output')]
 top=[tag(l[i]) for i in range(5) for l in lists if len(l)>i][:5]
 cited=[];proven=True
 for s in src:
  doc=s['key'].startswith('doc:')
  target={'doc':s['key'].split(':')[1],'section':s['raw'].split('\n')[0]} if doc else s['record']
  proven &= any((r.get('doc')==target['doc'] and r.get('text')==s['raw']) if doc else r==target and (r.get('message') or r.get('description'))==s['raw'] for l in lists for r in l)
  cited.append(tag(target))
 refs=set(i for p in out['points'] for i in p['refs'])
 allowed=required|({'db','context'} if required and not compare else set())
 invalid=bool(set(cited)-allowed) or refs!=set(range(1,len(src)+1)) or not proven
 answered=out['status']=='answered';held=out['status']=='held'
 ok=answered and not invalid and required<=set(cited) and bool(out.get('partial'))==(y in ('X','Y')) if required else held and not src
 return dict(level=row['level'],case=row['case'],split=row['split'],rep=row['rep'],expected=y,top5=' '.join(top),cited=' '.join(cited),status=out['status'],partial=int(bool(out.get('partial'))),all3=int(required<=set(top[:3])) if required else None,recall3=len(required&set(top[:3]))/len(required) if required else None,recall5=len(required&set(top))/len(required) if required else None,rr=next((1/i for i,k in enumerate(top,1) if k in required),0) if required else None,unnecessary=int(held) if y not in ['X','Y','H'] else None,wrong=int(invalid) if src else None,correctHold=int(held and not src) if y=='H' else None,passCheck=int(ok),ms=row['ms'],modelCalls=out['modelCalls'],cached=int(bool(out.get('cached'))))
def stat(group,items):
 d=dict(group=group,level=items[0]['level'],n=len(items))
 for k in ('all3','recall3','recall5','rr','unnecessary','wrong','correctHold','passCheck'):
  a=[i[k] for i in items if i[k]!=None]
  d[k]=round(stats.mean(a),5) if a else None;d[k+'N']=len(a)
 ms=sorted(r['ms'] for r in items)
 return dict(**d,answered=sum(i['status']=='answered' for i in items),held=sum(i['status']=='held' for i in items),failed=sum(i['status']=='failed' for i in items),partial=sum(i['partial'] for i in items),meanMs=round(stats.mean(ms),3),p95Ms=ms[math.ceil(.95*len(ms))-1],calls=sum(i['modelCalls'] for i in items),cached=sum(i['cached'] for i in items))
if __name__=='__main__':
 src=Path(sys.argv[1]);dst=Path(sys.argv[2]);dst.mkdir(exist_ok=True,parents=True)
 results=[];samples=[]
 for level in range(6):
  path=src/f'{level}.jsonl'
  rows=read(path if path.exists() else str(path)+'.gz')
  public=[r for r in rows if r['split']!='paired']
  assert len(rows) in (150,180) and len(public)==150
  assert len(set((r['case'],r['rep']) for r in rows))==len(rows)
  assert all(r['level']==level for r in rows)
  scored=[score(r) for r in rows]
  samples.extend(r for r in scored if r['split']!='paired')
  for name,subset in [('combined',scored),('synthetic',[r for r in scored if r['split']!='paired'])]+[(split,[r for r in scored if r['split']==split]) for split in ['dev','test','paired']]:
   if subset and (name!='combined' or len(subset)==180):results.append(stat(name,subset))
  if len(rows)==180:
   with gzip.open(dst/f'{level}.jsonl.gz','wt',compresslevel=9) as f:
    for r in public:print(json.dumps(r,ensure_ascii=False),file=f)
 save(dst/'synthetic.csv',samples)
 save(dst/'metrics.csv',results)
