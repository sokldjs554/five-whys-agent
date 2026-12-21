"""Rebuild the Korean charts from measured CSV files with Python 3."""
from pathlib import Path
from xml.sax.saxutils import escape
from math import ceil
import sys,csv
dst=Path(sys.argv[1] if len(sys.argv)>1 else 'results')
def read(name):
 with (dst/(name+'.csv')).open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
navy='#12204b'; muted='#526283';blue='#2553dd';purple='#7545d8';sky='#ecf2ff';pale='#e5eafe'
def box(x,y,w,h,fill,r=0):
 out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}"/>')
def text(x,y,s,size=17,fill=navy,bold=400,anchor='start'):
 out.append(f'<text x="{x}" y="{y}" fill="{fill}" font-size="{size}" font-weight="{bold}" text-anchor="{anchor}">{escape(str(s))}</text>')
def begin(title,subtitle,height):
 out.clear()
 out.append(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1120 {height}" role="img" aria-label="{title}" font-family="Pretendard, Noto Sans KR, Malgun Gothic, sans-serif"><title>{title}</title>')
 box(0,0,1120,height,'#fafbff',20);box(40,32,40,5,blue,2)
 text(40,77,title,30,navy,700);text(40,112,subtitle,18,muted)
def end(filename):
 out.append('</svg>')
 (dst/filename).write_text('\n'.join(out))
out=[]
begin('워커와 추론 슬롯을 늘리면 얼마나 빨라질까?', '실제 Qwen 추론   ·   동시 10, 20, 50, 100건을 각각 세 차례 제출   ·   구성별 540건 중 138건 완료',564)
for x,s in [(42,'구성'),(115,'워커 × 슬롯'),(258,'초당 완료 건수  ↑'),(568,'완료 시간 p95  ↓'),(890,'최대 합산 RSS')]:text(x,164,s,17,muted,600)
for i,r in enumerate(read('throughput')):
 y=212+59*i
 if r['profile']=='C':box(24,y-33,1072,52,sky,8)
 color=purple if r['profile']=='E' else blue
 text(46,y,r['profile'],22,color,700);text(136,y,r['workers']+' × '+r['slots'],19)
 for x,k,div,d,suffix in [(258,'rps',3,1,''),(568,'p95_ms',9000,1000,' 초')]:
  num=float(r[k]);box(x,y-15,198,13,pale,6);box(x,y-15,198*num/div,13,color,6);text(x+210,y,f'{num/d:.2f}'+suffix,18,navy,600)
 text(900,y,r['rss_mib']+' MiB',19)
text(40,512,'C는 V16과 같은 2개 슬롯을 사용한다. E는 격리 실험에서만 실행 중인 작업과 추론 슬롯을 4개로 늘렸다.',17,muted)
text(40,539,'대기열 상한은 12건이다. 응답 시간은 완료 건 기준이며 거절된 402건은 포함하지 않았다.',17,muted)
end('workers.svg')
begin('대기열을 늘렸을 때의 처리량과 지연', 'C 구성   ·   동시 20건씩 3회   ·   왼쪽은 제출 60건의 결과, 오른쪽은 완료된 요청의 p95',466)
text(42,170,'상한',17,muted,600);text(199,170,'완료',17,blue,700);text(268,170,'HTTP 429',17,purple,700)
text(645,170,'완료 시간 p95',17,muted,600)
for i,r in enumerate(read('fixed-cap')):
 y=218+63*i
 text(44,y,r['cap']+' 건',21,navy,600)
 w=int(r['completed'])*6
 box(162,y-25,w,34,blue);box(162+w,y-25,360-w,34,purple)
 text(162+w/2,y,r['completed'],19,'white',700,'middle')
 if w<360:text(342+w/2,y,r['http429'],19,'white',700,'middle')
 val=float(r['p95_ms'])/1000
 box(645,y-17,val*26,16,blue,6);text(656+val*26,y,f'{val:.2f} 초',18,navy,600)
ex=read('expanded')[0]
text(40,408,f"추가 실험에서 동시 100건을 모두 받도록 두 제한을 함께 완화했다. 300건 중 {ex['completed']}건을 완료했다.",17,muted)
text(40,435,f"이때 평균 큐 대기는 {float(ex['queue_ms'])/1000:.2f}초, 완료 시간 p95는 {float(ex['p95_ms'])/1000:.2f}초였다.",17,muted)
end('capacity.svg')
if (dst/'stable-minutes.csv').exists():
 series=read('stable-minutes')[:30]
 assert len(series)==30
 begin('30분 동안의 응답 시간과 메모리', 'C 구성   ·   초당 0.3건 도착   ·   1분 단위 집계   ·   마지막 1분 미만 구간은 원본 CSV에 별도 기록',615)
 for key,y,label,color,div in [('p95',172,'분별 완료 시간 p95  (초)',blue,1000),('rss',382,'분별 평균 합산 RSS  (MiB)',purple,1)]:
  vals=[float(s[key])/div for s in series]
  top=ceil(max(vals)*1.06*(2 if div==1000 else .01))/(2 if div==1000 else .01)
  text(40,y,label,19,color,600)
  for pct in [0,.5,1]:
   yy=y+155-pct*122;box(104,yy,960,1,pale)
   text(86,yy+7,f'{pct*top:g}',16,muted,400,'end')
  points=[]
  for i,v in enumerate(vals):
   x=110+946*i/29;yy=y+155-v/top*122
   points.append(f'{x:.1f},{yy:.1f}')
   out.append(f'<circle cx="{x:.1f}" cy="{yy:.1f}" r="4" fill="{color}"/>')
   if (i+1)%5==0 or i==0:text(x,y+179,str(i+1),15,muted,400,'middle')
  out.append(f'<polyline points="{" ".join(points)}" fill="none" stroke="{color}" stroke-width="3" stroke-linejoin="round"/>')
 text(1064,588,'경과 구간 (분)',16,muted,400,'end')
 end('soak.svg')
