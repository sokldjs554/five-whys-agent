"""Aggregate measured synthetic runs. Standard library only. Never use production records."""
from pathlib import Path
from collections import defaultdict
import statistics as st, os, sys, json, gzip, csv, math, hashlib
D=Path(sys.argv[1] if len(sys.argv)>1 else 'runs')
OUT=Path(sys.argv[2] if len(sys.argv)>2 else 'results')
OUT.mkdir(exist_ok=True,parents=True)
def read(p):
 with (gzip.open(p,'rt') if p.suffix=='.gz' else p.open()) as f:
  return [json.loads(line) for line in f]
def save(file,rows):
 if not rows:return
 with (OUT/file).open('w',encoding='utf-8-sig') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n");w.writeheader();w.writerows(rows)
def mean(x):return round(st.mean(x),2) if x else None
def pct(n,d):return round(n*100/d,3) if d else None
def quant(a,p):return round(sorted(a)[math.ceil(len(a)*p/100)-1],2) if a else None
def metrics(samples):
 rows=[r for sample in samples for r in sample['raw']]
 ok=[r for r in rows if r['ok']]
 n=len(rows); f=len(ok)
 times=[r['ms'] for r in ok]
 d=sum(s['seconds'] for s in samples)
 def values(name):return [r[name] for r in ok if r.get(name)!=None]
 def total(k):return sum(s[k] for s in samples)
 return dict(reps=len(samples),submitted=n,completed=f,seconds=round(d,3),rps=round(f/d,4),mean_ms=mean(times),p50_ms=quant(times,50),p95_ms=quant(times,95),p99_ms=quant(times,99),queue_ms=mean(values('queue')),queue_p95_ms=quant(values('queue'),95),infer_ms=mean(values('infer')),infer_p95_ms=quant(values('infer'),95),cpu_pct=round(sum(s['cpuPct']*s['seconds'] for s in samples)/d,2),rss_mib=round(max(s['rss'] for s in samples),2),http429=total('rate429'),http429_pct=pct(total('rate429'),n),http5xx=total('server5xx'),http5xx_pct=pct(total('server5xx'),n),timeouts=total('timeouts'),timeout_pct=pct(total('timeouts'),n),missing=total('missing'),double_write=total('duplicates'),unknown=total('unknown'),calls=total('calls'),cached=total('cached'),hit_pct=pct(total('cached'),f),quality=total('quality'),quality_pct=pct(total('quality'),f),quality_all_pct=pct(total('quality'),n),claims=total('claims'),commits=total('commits'),reack=total('reack'),start_span_avg_ms=mean([s['span'] for s in samples]))
def group(items,keys):
 groups=defaultdict(list)
 for r in items:groups[tuple(r[k] for k in keys)].append(r)
 return [dict(zip(keys,k),**metrics(v)) for k,v in sorted(groups.items())]
samples=[]
for folder in sorted(D.iterdir()):
 if not folder.is_dir() or not (folder/'summary.jsonl').is_file():continue
 name=folder.name
 audit={r['case']:r for r in read(folder/'audit.jsonl')}
 data=defaultdict(list)
 for r in read(folder/'raw.jsonl.gz'): data[r['case']].append(r)
 for s in read(folder/'summary.jsonl'):
  tag=s['case'];rows=data[tag];q=audit[tag]
  assert len(rows)==s['sent']==len(set(r['request'] for r in rows)),(name,tag)
  accepted=[r['id'] for r in rows if r['admitted']]
  assert len(accepted)==len(set(accepted)), (name,tag,'duplicate IDs')
  fresh=[j for j in q['jobs'] if j['created']>=s['t0']-.1]
  unknown=sum(j['id'] not in accepted for j in fresh)
  if not name.startswith('trial') and not unknown:
   assert len(accepted)==len(fresh),(name,tag,'unmatched admissions')
   assert sum(j['engine']=='local' and j['status'] in ('answered','held','failed') for j in fresh)==s['commits'], (name,tag,'commits')
  span=(max(r['start'] for r in rows)-min(r['start'] for r in rows))*1000
  samples.append(dict(s,raw=rows,unknown=unknown,folder=name,span=span))
def selected(*names):
 return [s for s in samples if s['folder'] in names and s['case']!='warm']
base=selected(*'ABCDE')
burst=[s for s in base if not s['arrival']]
paced=[s for s in base+selected(*['paced'+p for p in 'ABCDE']) if s['arrival']]
save('all-cases.csv',group(samples,['folder','case','profile','n','kind','arrival']))
save('bursts.csv',group(burst,['profile','kind','n']))
save('throughput.csv',group([s for s in burst if s['n']>=10 and s['kind']=='llm'],['profile','workers','slots']))
save('arrival.csv',group(paced,['profile','arrival']))
save('by-kind.csv',group(burst,['kind']))
save('fixed-cap.csv',group([s for s in selected('cap6','cap12','cap20') if s['n']==20],['cap']))
save('redis.csv',group(selected('redis','polling'),['folder','n','arrival']))
save('durability.csv',group(selected('stable','window'),['folder']))
save('recovery.csv',group(selected('recovery'),['case']))
save('expanded.csv',group(selected('expanded'),['profile','n']))
save('init.csv',group([dict(s,boot='prefix' if s['folder'].startswith('prefix') else 'cold',phase='first' if s['case']=='warm' else 'warm') for s in samples if s['folder'].startswith(('prefix','cold'))],['boot','phase']))
save('starts.csv',[dict(folder=f.name,**r) for f in sorted(D.iterdir()) if (f/'engine.jsonl').exists() for r in read(f/'engine.jsonl') if r['kind']=='initialized'])
save('quality.csv',group(burst,['profile','n','kind']))
save('integrity.csv',group([s for s in samples if s['case']!='warm' and not s['folder'].startswith('trial')],['folder','kind']))
save('matrix-total.csv',group(base,['kind']))
for s in selected('stable'):
 t0=s['t0'];intervals=[]
 for i in range(31):
  a=[r for r in s['raw'] if i<=((r['at']-t0)/60)<i+1]
  if not a:continue
  p=[r for r in read(D/'stable/resources.jsonl') if i<=((r['t']-t0)/60)<i+1]
  intervals.append(dict(minute=i+1,n=len(a),completed=sum(r['ok'] for r in a),p95=quant([r['ms'] for r in a if r['ok']],95),rss=mean([r['rssMiB'] for r in p]),quality=sum(r.get('quality',False) for r in a)))
 save('stable-minutes.csv',intervals)
print('runs',len(samples),'requests',sum(s['sent'] for s in samples),'matrix',len(base),'burst',len(burst),'paced',len(paced))
# Compare answer text, points and full evidence to the first successful single-user
# output for each probe. Equality measures stability, not semantic correctness.
def digest(r):
 return hashlib.sha256(json.dumps(r['answer'],sort_keys=True,ensure_ascii=False).encode()).hexdigest()
ref={}
for s in burst:
 if s['n']==1:
  for r in s['raw']:
   if r['ok']:ref.setdefault((r['kind'],r['q']),digest(r))
consistency=[]
for s in samples:
 if s['case']=='warm' or s['folder'].startswith('trial'):continue
 for r in s['raw']:
  if not r['ok']:continue
  consistency.append(dict(folder=s['folder'],case=s['case'],kind=r['kind'],q=r['q'],sha=digest(r),passed=r.get('quality')==True,same=digest(r)==ref.get((r['kind'],r['q']))))
outcomes=defaultdict(list)
for a in consistency:outcomes[(a['folder'],a['kind'],a['q'])].append(a)
save('consistency.csv',[dict(folder=k[0],kind=k[1],q=k[2],successful=len(v),passed=sum(a['passed'] for a in v),same=sum(a['same'] for a in v),variants=len({a['sha'] for a in v}),reference=ref.get(k[1:])) for k,v in sorted(outcomes.items())])
save('mismatches.csv',[a for a in consistency if not a['passed'] or not a['same']])
recoveries=['recovery','recovery2','recovery3']
save('recovery.csv',group(selected(*recoveries),['case']))
save('supervisor.csv',group([dict(s,trial=s['case'].split('-')[0]) for s in selected('fenced')],['trial']))
records=[]
for n in recoveries+['fenced']:
 path=D/n/'engine.jsonl'
 if not path.exists():continue
 rows=read(path)
 for r in rows:
  if r['kind']!='terminate-after-claim':continue
  events=[a for a in rows if a['t']>r['t']]
  def first(kind,job=False):
   return next((x for x in events if x['kind']==kind and (not job or x['job']==r['job'])),None)
  take=first('take',True)
  if not take:continue
  restart=next(x for x in events if x['kind']=='worker-ready')
  task=next((j for s in selected(n) for j in s['raw'] if j.get('id')==r['job']),None)
  if not task:continue
  records.append(dict(run=n,id=r['job'],ready_ms=round((restart['t']-r['t'])*1000,2),reclaim_ms=round((take['t']-r['t'])*1000,2),client_ms=round(task['ms'],2),status=task['status'],stale=(first('release',True) or {}).get('staleStatus')))
save('restart.csv',records)
save('stages.csv',group([dict(s,stage='burst' if not s['arrival'] else 'fixed') for s in burst+paced],['stage','kind']))
if '--verify' in sys.argv:
 assert len(burst)==270 and len(paced)==45
 assert len(records)==6 and len(selected('expanded'))==3
 assert len(selected('stable'))==1 and selected('stable')[0]['seconds']>=1800
 for g in (group(burst,['profile','n','kind']),group(paced,['profile','arrival'])):
  assert all(r['reps']==3 for r in g)
 assert len(selected('window'))==3
 assert len(selected('redis'))==len(selected('polling'))==6
 assert len(selected('cap6','cap12','cap20'))==18
 assert len(selected('fenced'))==9
 assert len(selected(*recoveries))==24
 assert len(selected(*[k+str(i) for i in (1,2,3) for k in ('cold','prefix')]))==18
 for s in samples:
  if s['folder'].startswith('trial'):continue
  assert s['missing']==s['duplicates']==s['unknown']==0,s['case']
  assert s['finished']+s['rate429']==s['sent'],s['case']
  assert s['finished']==s['quality'],s['case']
 rows=read(D/'fenced'/'retry.jsonl')
 assert len(rows)==15 and all(r['same'] and r['conflict']==400 for r in rows)
 assert sum(s['reack'] for s in selected('fenced'))==3
 print('Coverage, terminal IDs, unique commits, retry safety and quality rules verified.')
drain=[]
for s in selected('drain'):
 first=s['raw'][:100];follow=s['raw'][100:]
 assert min(r['start'] for r in follow)>max(r['end'] for r in first)
 drain.append(dict(case=s['case'],completed=sum(r['ok'] for r in first),rejected=sum(r['code']==429 for r in first),subsequent=len(follow),succeeded=sum(r['ok'] for r in follow),quality=sum(r.get('quality',False) for r in follow),gap_ms=round((min(r['start'] for r in follow)-max(r['end'] for r in first))*1000,2),next_p95_ms=quant([r['ms'] for r in follow if r['ok']],95),commits=s['commits']))
save('drain.csv',drain)
if '--verify' in sys.argv:
 assert len(drain)==3 and all(r['succeeded']==r['quality']==5 and r['commits']==17 for r in drain)
