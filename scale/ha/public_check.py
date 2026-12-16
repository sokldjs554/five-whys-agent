"""One developer-only pair, gated on absence of recent worker signal. Never schedules wakeups."""
import httpx,time,datetime,uuid,sys,json
s=httpx.Client(base_url="https://five-whys-ai.ykh13571.chatgpt.site",timeout=20,headers={'User-Agent':'FiveWhys-CheckBot'})
def get(url):
 r=s.get('/api/'+url);r.raise_for_status();return r.json()
release=get('session')['release']
assert release==sys.argv[1]
pre=get("availability")
if pre['workerRecent'] and '--ready' not in sys.argv:sys.exit("already active")
for i in ([2] if '--different' in sys.argv else range(2)):
 q="주문 연동부가 상류 서버의 응답을 기다리다 끊긴 건 어느 배포와 관련 있어? (개발자 테스트)"
 if i==2:q='주문 504 원인? (개발자 테스트)'
 t=time.monotonic()
 d=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),release=release,index=i,recent=get('availability')['workerRecent'],steps=[])
 r=s.post('/api/investigate',json=dict(question=q,engine='local',service='주문 서비스',period='전체 기간',refresh=True,requestId=str(uuid.uuid4())))
 assert r.status_code==202,r.status_code
 key=r.json()['id']
 for j in range(90):
  try:x=get('run/'+key)
  except httpx.HTTPError:
   time.sleep(3);continue
  state=x['status']
  if not d['steps'] or d['steps'][-1][0]!=state:d['steps'].append([state,round(time.monotonic()-t,2)])
  if state not in ['running','queued']:break
  time.sleep(2)
 for name in ['status','model','modelCalls','duration','queueMs','category','timings']:d[name]=x.get(name)
 d['refs']=[item['key'] for item in x.get('sources',[])]
 d['wall']=round(time.monotonic()-t,2)
 print(json.dumps(d,ensure_ascii=False),flush=True)
 assert state=='answered' and x['modelCalls']==1 and 'change:2' in d['refs']
