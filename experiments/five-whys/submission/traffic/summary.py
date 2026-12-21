"""Recompute logical-request and HTTP-attempt metrics from completed Locust runs."""
from pathlib import Path
import json,csv,gzip,sys,statistics as st,math
from collections import defaultdict,Counter
src,dst=map(Path,sys.argv[1:3])
dst.mkdir(exist_ok=True,parents=True)
groups=defaultdict(list)
def read(path):
 with (gzip.open(path,'rt') if path.name.endswith('.gz') else open(path)) as f:
    return [json.loads(l) for l in f]
def save(name,rows):
 with (dst/name).open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=rows[0].keys(),lineterminator='\n')
    w.writeheader();w.writerows(rows)
def pct(n,m):
 return round(n*100/m,3) if m else None
def quantile(seq,p):
 return round(sorted(seq)[math.ceil(len(seq)*p)-1],3) if seq else None
def mean(seq):return round(st.mean(seq),3) if seq else None
cases=[]
for folder in sorted(src.iterdir()):
 if not folder.is_dir() or not (folder/'summary.jsonl').exists() or folder.name.endswith('trial'):continue
 records=read(folder/('raw.jsonl.gz' if (folder/'raw.jsonl.gz').exists() else 'raw.jsonl'))
 assert len(set(r['request'] for r in records))==len(records)
 audits={r['case']:r for r in read(folder/'audit.jsonl')}
 for a in read(folder/'summary.jsonl'):
    tag=a['case']
    if tag=='warm':continue
    rows=[r for r in records if r['case']==tag]
    assert len(rows)==a['sent'] and sum(r['ok'] for r in rows)==a['finished']
    assert sum(bool(r.get('quality')) for r in rows)==a['quality']
    # ETA probes deliberately retain preceding warm history. Count only this run.
    ids={r['id'] for r in rows if 'id' in r}
    for key in ('claims','commits'):
        a[key]=sum(v for k,v in audits[tag][key].items() if k in ids)
    op=tag.split('-')[0] if tag!='per-visitor' else tag
    size=a['arrival'] or a['n']
    cases.append(a)
    for key in ([str(size),'all']+(['high'] if op=='burst' and size>=20 else [])) if op in ('burst','retry','cap') else (str(size),):
        groups[(a['variant'],a['profile'],op,key)].append((a,rows))
def summary(idx,entries):
 variant,profile,test,param=idx
 cases=[a for a,rows in entries]
 rows=[r for a,arr in entries for r in arr]
 seconds=sum(a['seconds'] for a in cases)
 total=len(rows)
 complete=[r for r in rows if r['ok']]
 times=[r['ms'] for r in complete]
 est=[r for r in complete if r.get('eta') is not None]
 reasons=Counter(r['cause'] for r in rows if r.get('first')==429)
 retries=sum(r.get('retry',0) in range(1,9) and r.get('cause')=='queue' for r in rows) if test=='retry' else 0
 final=sum(r['code']==429 for r in rows)
 initial=sum(reasons.values())
 http=total+retries
 http429=final+retries
 if retries:assert sum('secondCause' in r for r in rows)+initial==http429
 def avg(k):return mean([r[k] for r in complete if r.get(k) is not None])
 return dict(variant=variant,profile=profile,test=test,param=param,runs=len(cases),sent=total,
    completed=len(complete),completionPct=pct(len(complete),total),tps=round(len(complete)/seconds,4),meanMs=mean(times),
    p50Ms=quantile(times,.50),p95Ms=quantile(times,.95),p99Ms=quantile(times,.99),queueMs=avg('queue'),inferMs=avg('infer'),
    peakMiB=max(a['rss'] for a in cases),cpuPct=round(sum(a['cpuPct']*a['seconds'] for a in cases)/seconds,2),
    initial429=initial,queue429=reasons['queue'],global429=reasons['rate'],visitor429=reasons['visitor'],other429=reasons['busy'],
    retries=retries,requests=http,http429=http429,http429Pct=pct(http429,http),final429=final,final429Pct=pct(final,total),
    passing=sum(a['quality'] for a in cases),qualityPct=pct(sum(a['quality'] for a in cases),len(complete)),
    estimates=len(est),etaMAEs=mean([abs(r['queue']/1000-r['eta']) for r in est]),
    seconds=round(seconds,3),**{k:sum(a[k] for a in cases) for k in ['cached','calls','server5xx','timeouts','missing','duplicates','claims','commits']})
save('traffic.csv',[summary(k,v) for k,v in groups.items()])
save('cases.csv',cases)
