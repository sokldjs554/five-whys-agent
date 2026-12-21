"""Offline verification on macOS/Linux, Python 3.10+. No network calls or installs."""
import csv,statistics as s, math
from pathlib import Path
from collections import defaultdict
def rows(name):
    with (Path(__file__).resolve().parent/'results'/(name+'.csv')).open(encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))
def quantile(seq,p):return sorted(seq)[math.ceil(p*len(seq))-1]
def near(a,b):assert abs(float(a)-float(b))<.0001,(a,b)
data=rows('predictions')
metrics=rows('quality')
for m in metrics:
    if m['group'] in ('all','paired'): continue
    sel=[x for x in data if x['batch']==m['batch'] and x['level']==m['level'] and (m['group']=='public' or x['split']==m['group'])]
    assert len(sel)==int(m['n'])==len({(x['case'],x['rep']) for x in sel})
    for key in ['passCheck','all3','recall3','recall5','rr','wrong','unnecessary']:
        a=[float(r[key]) for r in sel if r[key]!='']
        assert len(a)==int(m[key+'N'])
        if a: near(s.mean(a),m[key])
    times=[float(r['ms']) for r in sel]
    assert abs(s.mean(times)-float(m['meanMs']))<=.00051
    near(quantile(times,.95),m['p95Ms'])
    if m['group']=='public':print(m['batch'],m['level'],m['n'],m['passCheck'],m['meanMs'],m['p95Ms'])
runs=rows('cases')
traffic=rows('traffic')
for m in traffic:
    def match(r):
        test=m['test']
        if r['profile']!=m['profile'] or r['variant']!=m['variant']:return False
        tag=r['case']
        if not (tag==test or tag.startswith(test+'-')):return False
        if m['param']=='high':return int(r['n'])>=20
        return m['param']=='all' or float(m['param'])==(float(r['arrival']) or float(r['n']))
    parts=[r for r in runs if match(r)]
    assert len(parts)==int(m['runs']),(m['test'],m['param'])
    for k,j in [('finished','completed'),('sent','sent'),('rate429','final429'),('initial429','initial429'),('quality','passing'),('missing','missing'),('duplicates','duplicates'),('calls','calls'),('cached','cached')]:
        assert sum(int(r[k]) for r in parts)==int(m[j]),(k,j)
    near(sum(int(r['finished']) for r in parts)/sum(float(r['seconds']) for r in parts),m['tps'])
    assert int(m['completed'])+int(m['final429'])<=int(m['sent'])
print(len(data),'public evaluations,',len(runs),'load cases verified')
