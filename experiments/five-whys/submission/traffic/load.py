from gevent import monkey
monkey.patch_all()
import os,time,json,subprocess,sys,gevent,uuid,hashlib,psutil,requests,statistics as st,math,gzip,signal
from pathlib import Path
from locust import HttpUser,task
from locust.env import Environment
config=json.load(open("config.json"))
profile,mode,name=sys.argv[1:4]
w,slots=config['profiles'][profile]
out=Path(name).resolve();out.mkdir(exist_ok=False,parents=True)
port=int(os.getenv('PORT','19620'))
base='http://127.0.0.1:'+str(port)
os.environ.update(PORT=str(port),LOCAL_QWEN_PORT=str(port+1),WORKERS=str(w),SLOTS=str(slots),OUT=str(out),NO_PROXY='*',PYTHONDONTWRITEBYTECODE='1')
class Client(HttpUser):
 host=base
 @task
 def submit(self):pass
env=Environment(user_classes=[Client])
runner=env.create_local_runner()
def append(file,r):
 with (out/file).open('a') as f:f.write(json.dumps(r,ensure_ascii=False)+'\n')
def ctl(path,data=None):
 r=requests.request('POST' if data is not None else 'GET',base+'/'+path,json=data,timeout=12)
 r.raise_for_status();return r.json()
def cookie(i):return hashlib.sha256(('isolated-'+str(i)).encode()).hexdigest()
def quality(q,r,kind):
 src=r.get('sources',[]);refs=[s['key'] for s in src]
 if kind=="hold":return r['status']=='held' and not refs and r.get('modelCalls')==0 and r.get('scopeReason')=='rec'
 if r['status']!='answered' or (kind=='cache')!=bool(r.get('cached')) or r.get('modelCalls')!=int(kind!='cache'):return False
 if not all(0<i<=len(src) for p in r['points'] for i in p['refs']):return False
 txt=' '.join(p['text'] for p in r['points'])
 if '504' in q:return '504' in txt and 'customer_ref' in txt and 'change:2' in refs and any('504' in s['raw'] and s.get('record',{}).get('service')=='api-gateway' for s in src)
 return '공통점' in txt and '차이점' in txt and {s.split(':')[1] for s in refs}=={'2025-01-17-cache-stampede','2025-11-14-db-connection-pool'}
def one(i,kind,tag,due,seed=0):
 u=Client(env)
 c=cookie(0 if tag=='per-visitor' else i)
 q=config.get(kind) or config['mix'][(i+seed)%2]
 key=str(uuid.uuid4())
 b=dict(requestId=key,service="주문 서비스",period="전체 기간",question=q,engine="local",refresh=kind!="cache")
 headers={'Cookie':'__Host-fw='+c}
 gevent.sleep(max(0,due-time.perf_counter()))
 start=time.perf_counter()
 r=dict(i=i,kind=kind,case=tag,q=q,request=key,scheduled=due,at=time.time(),start=start,admitted=False,ok=False,code=0)
 try:
  ans=u.client.post('/api/investigate',json=b,headers=headers,timeout=15,name="submit/"+kind)
  r.update(first=ans.status_code)
  if ans.status_code==429:
   r['cause']=ans.json().get('cause')
   r['retry']=int(ans.headers.get('Retry-After','0'))
   if tag.startswith('retry-') and r['cause']=='queue' and 0<r['retry']<=8:
    gevent.sleep(r['retry']+((i*37+seed*53)%100)/100)
    ans=u.client.post('/api/investigate',json=b,headers=headers,timeout=15,name='bounded retry')
    if ans.status_code==429:r['secondCause']=ans.json().get('cause')
  r.update(code=ans.status_code,submitMs=(time.perf_counter()-start)*1000)
  if ans.status_code not in [200,202]:return r
  job=ans.json()['id']
  r.update(id=job,admitted=True)
  if kind=='llm' and tag.startswith('eta-'):
   state=u.client.get('/api/run/'+job,headers=headers,timeout=10).json()
   r.update(position=state.get('position'),eta=state.get('eta'))
  res=u.client.get('/done/'+job,headers=headers,timeout=config['timeout'],name="result/"+kind)
  r.update(resultCode=res.status_code)
  if res.status_code!=200:return r
  x=res.json();t=x.get("timings") or {}
  ok=x.get("status") in ['answered','held']
  r.update(ok=ok,status=x['status'],queue=x.get('queueMs'),infer=t.get('inferenceMs'),calls=x.get('modelCalls'),cache=bool(x.get('cached')),quality=quality(q,x,kind),elapsed=x.get('duration'),reason=x.get('reason'),model=x.get('model'),timings=t,refs=[s['key'] for s in x.get('sources',[])])
  r['answer']=dict(summary=x.get('summary'),points=x.get('points'),sources=x.get('sources'))
  return r
 except Exception as exc:
  r['exception']=str(exc)[:120];return r
 finally:
  r.update(ms=(time.perf_counter()-start)*1000,end=time.perf_counter())
  u.client.close()
def resources():
 cpu=0;rss=0
 for p in [parent,*parent.children(recursive=True)]:
  try:
   c=p.cpu_times();cpu+=c.user+c.system;rss+=p.memory_info().rss
  except psutil.Error:pass
 return cpu,rss/1048576
def sample(tag,record):
 while True:
  t=time.time();cpu,rss=resources();record.append(rss)
  append('resources.jsonl',dict(t=t,case=tag,cpu=cpu,rssMiB=rss))
  gevent.sleep(.5)
def aggregate(rows,elapsed):
 success=[r for r in rows if r['ok']]
 def avg(k):
  x=[r[k] for r in success if r.get(k)!=None];return round(st.mean(x),3) if x else None
 latency=sorted(r['ms'] for r in success)
 return dict(sent=len(rows),finished=len(success),quality=sum(r['quality'] for r in success),rate429=sum(r['code']==429 for r in rows),server5xx=sum(max(r['code'],r.get('resultCode',0))>=500 for r in rows),timeouts=sum('timeout' in str(r.get('exception','')).lower() or r.get('code')==0 or r.get('reason')=='timeout' for r in rows),cached=sum(r['cache'] for r in success),calls=sum(r['calls'] or 0 for r in success),mean=avg('ms'),queue=avg('queue'),infer=avg('infer'),seconds=elapsed,rps=len(success)/elapsed,**{'p'+str(p):latency[math.ceil(len(latency)*p/100)-1] if latency else None for p in (50,95,99)})
def run(tag,n,kind='llm',rate=0,seed=0,inject=None):
 if not tag.startswith('eta-known-'):ctl('reset')
 if kind=="cache":ctl('prime',[cookie(i) for i in range(n)])
 if inject in ['interrupt','delay']:(out/inject).touch()
 if inject=="lose":ctl("lose")
 if rate and rate<1:(out/'idle').touch()
 else:(out/'idle').unlink(missing_ok=True)
 samples=[];watch=gevent.spawn(sample,tag,samples)
 tasks=[];beg=time.perf_counter()+.1
 for i in range(n):
  due=beg+(i/rate if rate else 0)
  tasks.append(gevent.spawn(one,i,kind,tag,due,seed))
 gevent.sleep(max(0,beg-time.perf_counter()-.005))
 cpu1,rss1=resources()
 gevent.joinall(tasks,raise_error=True)
 rows=[t.value for t in tasks]
 cpu2,rss2=resources();watch.kill()
 duration=max(r['end'] for r in rows)-min(r['start'] for r in rows)
 audit=ctl("rows")
 ids=[r['id'] for r in rows if 'id' in r]
 known={j['id'] for j in audit['jobs'] if j['id'] in ids and j['status'] in ['held','answered','failed']}
 unique=len(set(ids));stuck=len(set(ids)-known)
 dup=len(ids)-unique+sum(max(0,v-1) for v in audit['commits'].values())
 record=dict(case=tag,profile=profile,variant=os.getenv('PROFILE'),initial429=sum(r.get('first')==429 for r in rows),n=n,kind=kind,arrival=rate,seed=seed,t0=min(r['at'] for r in rows),workers=w,slots=slots,cap=int(os.getenv('CAP','12')),cpuPct=round((cpu2-cpu1)*100/duration,2),rss=round(max([rss1,rss2,*samples]),1),missing=stuck,duplicates=dup,claims=sum(audit['claims'].values()),commits=sum(audit['commits'].values()),reack=audit['reack'],**aggregate(rows,duration))
 append('summary.jsonl',record)
 append('audit.jsonl',dict(case=tag,**audit))
 with gzip.open(out/'raw.jsonl.gz','at') as f:
  for r in rows:f.write(json.dumps(r,ensure_ascii=False)+'\n')
 print(profile,tag,record['finished'],record['rate429'],record['quality'],round(duration,2),flush=True)
 return record
proc=subprocess.Popen([os.getenv("RUNPY","../../../.venv/bin/python"),'-u','engine.py'],stdout=open(out/'service.log','w'),stderr=subprocess.STDOUT)
parent=psutil.Process(proc.pid)
try:
 for _ in range(400):
  if (out/'ready').exists():break
  if proc.poll()!=None:raise RuntimeError("engine failed")
  gevent.sleep(.15)
 else:raise TimeoutError("startup")
 warm=run('warm',max(2,w))
 assert warm['finished']==warm['quality']==max(2,w) and ctl('seed')['ok'],warm
 if mode in ('trial','matrix'):
  for rep in range(1,(config['repeats'] if mode=='matrix' else 1)+1):
   for n in (config['burst'] if mode=='matrix' else [5]):
    for kind in ['llm','hold','cache']:run(f"{rep}-{kind}-{n}",n,kind,seed=rep-1)
   for rate in config['paceds']:run(f"{rep}-fixed-{rate}",config['arrivalCount'],rate=rate,seed=rep-1)
 elif mode=='soak':
  run('stable',721,rate=.4)
 elif mode=='compare':
  for i in range(3):
   for n in (1,5,10,20,50,100):run(f'burst-{i}-{n}',n,seed=i)
   run(f'fixed-{i}',12,rate=2,seed=i)
 elif mode=='policy':
  for i in range(3):
   for n in (20,50,100):
    run(f'retry-{i}-{n}',n,seed=i)
   run(f'eta-{i}',12,rate=3,seed=i)
   run(f'cache-{i}',50,kind='cache')
   run(f'hold-{i}',50,kind='hold')
  run('per-visitor',10,kind='hold')
 elif mode=='paced':
  for i in range(3):
   run(f'normal-{i}',12,rate=.4,seed=i)
   run(f'eta-known-{i}',12,seed=i)
 elif mode=='rates':
  for i in range(3):
   for rate in (.42,.6,1.0):run(f'rate-{i}-{rate}',1+round(70*rate),rate=rate,seed=i)
 elif mode=='bounded':
  for i in range(3):
   for n in (20,50,100):run(f'cap-{i}-{n}',n,seed=i)
 elif mode=='fault':
  for inject in ('delay','lose','interrupt'):
   run(inject,5,inject=inject);run("recovered-"+inject,2)
  run('spike',100);run('recovered-spike',5)
 elif mode=='cap':
  for i in range(3):
   run("limit-"+str(i),20,seed=i);run("recovered-"+str(i),2)
 elif mode=='cold':
  for i in range(3):run("hot-"+str(i),2)
finally:
 proc.terminate();proc.wait(timeout=30)
 runner.quit()
