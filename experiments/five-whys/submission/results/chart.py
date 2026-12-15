"""Regenerate the two small-multiple figures from the public CSV with Python 3."""
from pathlib import Path
from html import escape
import csv
root=Path(__file__).parent
def get(name):
 with (root/(name+'.csv')).open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def chart(name,title,names,rows,metrics,legend):
    height=142+len(names)*42
    s=[f'<svg xmlns="http://www.w3.org/2000/svg" width="940" height="{height}" viewBox="0 0 940 {height}" role="img"><title>{escape(title)}</title><rect width="100%" height="100%" rx="14" fill="#f6f8ff"/><g font-family="Arial,sans-serif" fill="#14294e">']
    def txt(x,y,v,size=15,anchor="start"):s.append(f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}">{escape(str(v))}</text>')
    txt(24,34,title,20)
    for n,t in enumerate(names):
        y=91+n*42
        txt(24,y+6,t)
        for i,(field,label,scale,mul,digits,unit) in enumerate(metrics):
            x=190+i*246
            if n==0:txt(x,62,label,14)
            value=float(rows[n][field])*mul
            assert 0<=value<=scale
            color=['#2c5ae8','#7248dc','#1d488b'][i]
            s.append(f'<rect x="{x}" y="{y-6}" width="152" height="12" rx="4" fill="#e3e8f6"/><rect x="{x}" y="{y-6}" width="{152*value/scale:.2f}" height="12" rx="4" fill="{color}"/>')
            txt(x+224,y+5,f'{value:.{digits}f}'+unit,15,'end')
    txt(24,height-18,legend,13)
    (root/(name+'.svg')).write_text(''.join(s)+'</g></svg>\n')
q=[r for r in get('quality') if r['batch']=='main' and r['group']=='all']
chart('search','Search  /  180 runs per configuration',['V16','Rerank only','Hash k4','Hash k8','MiniLM k8','V18 web'],q,[('recall3','Recall @ 3',100,100,1,'%'),('passCheck','Evidence + status',100,100,1,'%'),('p95Ms','p95 latency',2000,1,0,' ms')],'Isolated Qwen, warm model, no answer cache. Each query runs three times. These are automated checks.')
t=get('traffic')
def find(p,test):return next(r for r in t if r['profile']==p and r['variant']=='edge' and r['test']==test and r['param']==('high' if test=='burst' else 'all'))
chart('pressure','V18  /  bursts of 20, 50 and 100 arrivals',['2x2  cap 12','2x2  cap 18','2x2  retry once','4x4  cap 12','4x4  cap 18','4x4  retry once'],[find(p,test) for p in ['C','E'] for test in ['burst','cap','retry']],[('completionPct','Completion',100,1,1,'%'),('http429Pct','HTTP 429 / attempts',100,1,1,'%'),('p95Ms','p95 latency',15,.001,2,' s')],'510 logical requests per row. Retries use the same request ID. Latency excludes rejected requests.')
