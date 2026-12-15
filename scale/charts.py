"""Generate static, accessible charts from the checked-in tables."""
import csv,json,statistics
from pathlib import Path
from xml.sax.saxutils import escape
from datetime import datetime
root=Path('results')
navy='#101d39';blue='#194ee4';purple='#7742cb';pale='#e4ebfa';gray='#4b607b'
def rect(x,y,w,h,c,rad=4):
 doc.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rad}" fill="{c}"/>')
def label(x,y,value,size=15,color=navy,bold=400,align='start'):
 doc.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{bold}" fill="{color}" text-anchor="{align}">{escape(str(value))}</text>')
def start(h,title,sub):
 global doc
 doc=[f'<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-label="{escape(title)}" viewBox="0 0 1000 {h}" font-family="system-ui, sans-serif"><title>{escape(title)}</title>']
 rect(0,0,1000,h,'#f5f8ff',18)
 label(32,42,title,24,navy,700);label(32,72,sub,15,gray)
def save(name):
 (root/(name+'.svg')).write_text('\n'.join(doc+['</svg>','']))
def linechart(rows,x,key,title,fmt):
 maximum=max(float(r[key]) for _,items,_ in rows for r in items)*1.1
 label(x,147,title,17,navy,650)
 for j in range(5):
  y=175+j*52
  rect(x+53,y,370,1,'#d7dfee',0);label(x+45,y+5,fmt(maximum*(4-j)/4),13,gray,400,'end')
 for i,n in enumerate([10,50,100,200,500,1000]):label(x+54+i*73,409,n,13,gray,400,'middle')
 for name,items,col in rows:
  coords=[]
  for i,r in enumerate(items):
   a=x+54+i*73;b=383-float(r[key])/maximum*208
   coords.append(f'{a},{b:.1f}')
   doc.append(f'<circle cx="{a}" cy="{b:.1f}" r="5" fill="{col}"/>')
  doc.append(f'<polyline points="{" ".join(coords)}" fill="none" stroke="{col}" stroke-width="2.5"/>')
def plot_load():
 rows=list(csv.DictReader((root/'lab/summary.csv').open()))
 series=[]
 for name,v,w,s,m,col in [('V18 · 2W / 2S','v18',2,2,1,gray),('Streams · 2W / 2S · 2 servers','stream',2,2,2,blue),('Streams · 4W / 8S','stream',4,8,1,purple)]:
  items=[r for r in rows if r['tag']=='spike' and r['kind']=='model' and r['path']==v and int(r['workers'])==w and int(r['slots'])==s and int(r['models'])==m]
  assert [int(r['n']) for r in items]==[10,50,100,200,500,1000]
  series.append((name,items,col))
 start(475,'Qwen spike tests   /   3 trials per burst size','Synthetic model path only. No cache hits or scope holds. W = workers, S = total slots.')
 for i,(name,items,col) in enumerate(series):
  rect(35+310*i,97,14,14,col);label(59+310*i,109,name,15,col,650)
 linechart(series,32,'tps','Completed requests / second',lambda v:f'{v:.1f}')
 linechart(series,515,'p95','p95 completion time (seconds)',lambda v:f'{v/1000:.1f}')
 label(32,451,'X = offered requests per burst. Latencies exclude HTTP 429. See summary.csv for all rejection rates.',15,gray)
 save('bursts')
def plot_kind():
 rows=list(csv.DictReader((root/'kind.csv').open()))
 start(410,'Kubernetes    /    worker and model scaling','Kind on separate hosted runners. Each bar covers 36 Qwen requests per run, pooled by wall time.')
 combos=[('1 worker',1,1),('2 workers',2,1),('4 workers',4,1),('4 workers',4,2)]
 for i,(title,w,m) in enumerate(combos):
  a=[x for x in rows if (int(x['workers']),int(x['models']))==(w,m)]
  tps=sum(int(r['done']) for r in a)/sum(int(r['done'])/float(r['tps']) for r in a)
  y=108+65*i
  label(32,y+17,title,17,navy,600);label(32,y+38,f'{m} model pod(s), {2*m} slots',14,gray)
  rect(245,y,570,40,pale)
  rect(245,y,tps/9*570,40,blue if m==1 else purple)
  label(834,y+26,f'{tps:.2f} TPS',19,navy,700)
  label(965,y+26,f'×{len(a)}',14,gray,500,'end')
 label(32,393,'0–9 TPS scale. Doubling the model pods also doubles total slots. CPU performance varied across runners.',14,gray)
 save('kind')
def plot_public():
 rows=[json.loads(x) for x in (root/'availability.jsonl').read_text().splitlines()]
 test=json.loads((root/'live.json').read_text())['developerDbRow']
 a=sum(x.get('http')==200 and x.get('db') for x in rows)
 b=sum(bool(x.get('recent')) for x in rows)
 stamp=lambda r:datetime.fromisoformat(r['utc']).strftime('%H:%M')
 start(413,'Five Whys AI   /   V19 public observations',f"{rows[0]['utc'][:10]}   {stamp(rows[0])} – {stamp(rows[-1])} UTC     •     One read per minute     •     No participant requests generated")
 for i,(name,key,n,col) in enumerate([('HTTP 200 + DB','db',a,blue),('Recent worker','recent',b,purple)]):
  y=110+64*i
  label(32,y+11,name,17,navy,650);label(32,y+33,f'{n} / {len(rows)} samples',14,gray)
  for j,x in enumerate(rows):rect(220+j*24,y,19,34,col if x.get(key) else '#d9e1f0',3)
 label(220,232,stamp(rows[0]),14,gray);label(960,232,stamp(rows[-1]),14,gray,400,'end')
 label(32,276,'One developer check   /   Qwen 2.5 0.5B   /   answered',17,navy,650)
 t=test['finished']-test['created'];q=test['claimed']-test['created']
 w=930*q/t
 rect(32,296,w,45,blue);rect(36+w,296,928-w,45,purple)
 label(50,324,f'Queue    {q:.2f} s',17,'white',650)
 label(54+w,324,f'Processing    {t-q:.2f} s',17,'white',650)
 label(32,382,'Gray = signal absent. Worker recency uses a 100 s window. Idle time and outages cannot be distinguished here.',15,gray)
 save('public')
if __name__=='__main__':
 plot_kind();plot_public();plot_load()
