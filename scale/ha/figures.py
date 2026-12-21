"""Produce deterministic vector plots directly from verified CSVs. Python 3.10+."""
import csv,math,html
from pathlib import Path
base=Path(__file__).resolve().parent/'results'
def src(name):
 with (base/(name+'.csv')).open() as f:return list(csv.DictReader(f))
blue='#79b7ff';violet='#b69cff';muted='#bac9e6';fg='#f6f8ff';amber='#ffba72'
def begin(title,subtitle,height):
 global svg
 svg=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1100 {height}" width="1100" height="{height}" role="img"><title>{html.escape(title)}</title><rect width="1100" height="{height}" rx="24" fill="#0b142e"/><g font-family="Pretendard, Noto Sans KR, sans-serif">']
 label(36,48,title,27,fg,700);label(36,82,subtitle,17,muted)
def label(x,y,s,size=16,fill=fg,weight=400,anchor='start'):
 svg.append(f'<text x="{x}" y="{y}" fill="{fill}" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}">{html.escape(str(s))}</text>')
def bar(x,y,w,h,fill,r=3):
 svg.append(f'<rect x="{x}" y="{y}" width="{max(0,w):.2f}" height="{h}" rx="{r}" fill="{fill}"/>')
def save(name):
 (base/(name+'.svg')).write_text('\n'.join(svg+['</g></svg>'])+'\n')
def pair():
 rows=src('final-pair')
 for kind in ['model','infra']:
  title='실제 Qwen 조사' if kind=='model' else '모델을 제외한 인프라'
  begin(title+' · 동시 제출 실험','같은 Kind 러너, 단계별 3회 합산    /    첫째 줄 V19 단일 Redis    ·    둘째 줄 V20 Sentinel',580)
  label(36,130,'제출 수',17,muted)
  for j,(key,title) in enumerate([('tps','완료 TPS ↑'),('p95','완료 p95 (초) ↓'),('pct429','HTTP 429 (%) ↓')]):
   series=[r for r in rows if r['kind']==kind and r['rate']=='0']
   top=max(float(r[key]) for r in series) if j!=2 else 100
   x=145+j*312
   label(x,130,title,18,fg,600)
   for i,n in enumerate([10,50,100,500,1000]):
    y=169+77*i
    if j==0:label(36,y+20,f'{n:,}',20,fg,600)
    for k,v in enumerate(['v19','v20']):
     row=next(r for r in series if r['n']==str(n) and r['version']==v)
     value=float(row[key])
     bar(x,y+23*k,208,13,'#1d2d51')
     bar(x,y+23*k,208*value/top,13,[blue,violet][k])
     label(x+285,y+23*k+12,format(value/(1000 if j==1 else 1),'.2f'),16,[blue,violet][k],500,'end')
  label(36,557,'한 번에 보낸 요청 수와 동시 추론 수는 다릅니다. 지연은 완료된 요청만 집계합니다.',16,muted)
  save('burst-'+kind)
def cold():
 rows=src('public')
 begin('무료 공개 서비스 · 첫 조사와 후속 조사','서버 접수부터 완료까지 평균 (초)    /    개발자 점검 · 캐시 미사용 · 동일 질문',425)
 label(36,136,'실행 조건',17,muted)
 bar(290,123,18,14,blue);label(320,136,'큐 대기',16,muted)
 bar(432,123,18,14,violet);label(463,136,'획득 후 완료까지',16,muted)
 scale=656/max(float(r['serverSec']) for r in rows)
 for i,(ver,j) in enumerate([('V19','0'),('V20','0'),('V19','1'),('V20','1')]):
  y=165+48*i+(11 if i>1 else 0)
  row=next(r for r in rows if r['version']==ver and r['index']==j)
  value=float(row['serverSec']);wait=float(row['queueSec'])
  label(36,y+19,ver+'   '+('유휴 후' if j=='0' else '같은 질문')+'   n='+row['n'],18,fg,600)
  bar(290,y,wait*scale,23,blue,1);bar(290+wait*scale,y,(value-wait)*scale,23,violet,1)
  label(1050,y+19,f'{value:.2f} s',18,fg,600,'end')
 label(36,390,'과거에 보고된 96.55초 단일 사례와 다른 후속 질문은 이 평균에서 제외했습니다.',16,muted)
 save('public-latency')
def soak():
 data=src('capacity')
 rows=[x for x in data if x['run'] in ('control','hour')]
 if not any(r['run']=='hour' for r in rows):return
 begin('1시간 동안 관측한 애플리케이션 메모리','kubectl top pods 합계 (MiB)    /    V19 무장애 대조와 V20 장애 주입은 별도 러너에서 실행',500)
 ymax=math.ceil(max(float(r['MiB']) for r in rows)/250)*250
 for i in range(5):
  y=405-i*65
  bar(105,y,930,1,'#33436a')
  label(88,y+5,round(ymax*i/4),15,muted,400,'end')
 for i in range(7):label(105+i*155,432,f'{i*10}분',15,muted,400,'middle')
 for run,c in [('control',blue),('hour',violet)]:
  traces=[x for x in rows if x['run']==run]
  pts=' '.join('{:.2f},{:.2f}'.format(105+930*float(r['t'])/3600,405-260*float(r['MiB'])/ymax) for r in traces)
  svg.append(f'<polyline fill="none" stroke="{c}" stroke-width="2" points="{pts}"/>')
  label(290 if run=='control' else 640,478,'V19 무장애 대조' if run=='control' else 'V20 장애 주입',18,c,600)
 save('soak')
pair()
if (base/'public.csv').is_file():cold()
soak()
