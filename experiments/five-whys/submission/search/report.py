"""Recompute public metrics, retaining separate denominators. Inputs are path-controlled offline copies."""
from pathlib import Path
import sys, json, statistics as s, math
from score import read,score,stat,save
src,dst=map(Path,sys.argv[1:3])
dst.mkdir(exist_ok=True,parents=True)
means=[];stages=[];pred=[]
for cohort,levels in [('main',range(6)),('extra',[0,3,5]),('paired',[0,3,4,5]),('economy',[4])]:
 for level in levels:
    f=src/cohort/f'{level}.jsonl'
    if not f.exists():continue
    rows=read(f)
    n=56 if cohort=='extra' else (60 if any(r['split']=='paired' for r in rows) else 50)
    assert len(rows)==n*3 and len(set((r['rep'],r['case']) for r in rows))==len(rows)
    assert all(r['rep'] in [1,2,3] and r['level']==level for r in rows)
    scored=[score(r) for r in rows]
    for group in ['all','public','legacy','relations','test','paired']:
        chosen=[r for r in scored if (group=='all' and n==60) or (group=='public' and r['split']!='paired') or r['split']==group]
        if chosen:means.append(dict(batch=cohort,**stat(group,chosen)))
    pred.extend(dict(batch=cohort,**r) for r in scored if r['split']!='paired')
    for group in ['all','public']:
        if group=='all' and n!=60:continue
        calls=[r for r in rows if r['out'].get('modelCalls') and 'raw' in r and (group=='all' or r['split']!='paired')]
        if not calls:continue
        rec=dict(batch=cohort,group=group,level=level,n=len(calls))
        for field in ['rankUs','candidates','totalMs','mcpReused','mcpInitMs','searchMs','inferenceMs','modelInitMs','verifyMs','promptEvaluated']:
            vals=[]
            for r in calls:
                x={'rankUs':r.get('rank',{}).get('rank_us'),'candidates':r.get('rank',{}).get('rows'),'totalMs':r['ms']}.get(field,r['raw']['timings'].get(field))
                if x!=None:vals.append(x)
            rec[field]=round(s.mean(vals),4) if vals else None
            rec[field+'P95']=round(sorted(vals)[math.ceil(len(vals)*.95)-1],4) if vals else None
        stages.append(rec)
save(dst/'quality.csv',means);save(dst/'timings.csv',stages);save(dst/'predictions.csv',pred)
