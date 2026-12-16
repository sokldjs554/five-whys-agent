"""Run after test.py bootstrap in a disposable named Kind cluster only."""
import concurrent.futures as cf,shutil
run=Path('ha/RUN').read_text().strip()
long=run.startswith('hour')
interval=2
duration=3600 if long else 460
rounds=3 if long else 1
stop=threading.Event()
pool=ThreadPoolExecutor(max_workers=12)
pending=[];aborted=[]
def podname(p):return p['metadata']['name']
def node(p):return p['spec']['nodeName']
def pick(a):return next(podname(p) for p in pods(a) if ready(p))
def full(a,n):return sum(map(ready,pods(a)))>=n
def state(tag):
 d=read('pods')
 event('snapshot',tag=tag,rows=[dict(pod=podname(p),node=p['spec'].get('nodeName'),phase=p['status']['phase'],ready=ready(p),restarts=sum(c['restartCount'] for c in p['status'].get('containerStatuses',[]))) for p in d['items']])
def seconds(t):return round(clock()-t,3)
def safety():
 try:
  with open('/proc/meminfo') as f:mem=next(int(x.split()[1]) for x in f if x.startswith('MemAvailable:'))
  free=shutil.disk_usage('.').free//1048576
  if free<800 or mem<550000:raise RuntimeError('runner safety cap')
  return free,mem
 except Exception as exc:aborted.append(str(exc));stop.set();raise
def monitor():
 n=0
 while not stop.is_set():
  t=clock();c,x=call('stats')
  event_data=dict(t=seconds(start),code=c,ms=round((clock()-t)*1000),active=x.get('active'))
  with open('proof/availability.jsonl','a') as f:print(json.dumps(event_data),file=f)
  if n%15==0:
   free,mem=safety()
   try:
    usage=k('top','pods','--no-headers',timeout=6)
    with open('proof/resources.jsonl','a') as f:print(json.dumps(dict(t=seconds(start),freeMiB=free,memKiB=mem,usage=usage)),file=f)
   except Exception:pass
  n+=1;stop.wait(max(0,1+ t-clock()))
def load():
 for i in range(duration//interval+1):
  if stop.wait(max(0,begin+interval*i-clock())):break
  if sum(not f.done() for f in pending)>=18 or sum(f.done() and not f.result() for f in pending)>=8:
   aborted.append('outstanding/errors');stop.set();return
  pending.append(pool.submit(request,i,'background'))
def claim():
 x=job(0,'probe')
 assert call('submit',x)[0]==202 and call('submit',x)[0]==200
 def owner():
  _,a=call('result',dict(id=x['id']))
  if a.get('attempts')==1 and a.get('worker'):return a['worker'].rsplit('-',1)[0]
 p=wait(owner,12,.12)
 event('pending',job=x['id'],owner=p)
 return x,p
def topology():
 wait(replication_ready,60,.5)
def replication_ready():
 p=healthy()
 if not p:return False
 addr=read('pod',p)['status']['podIP']
 rows=[]
 for a in pods('broker'):
  x=podname(a)
  info=dict(line.split(':',1) for line in cli(x,'info','replication').splitlines() if ':' in line)
  rows.append(dict(name=x,role=info['role'],upstream=info.get('master_host'),status=info.get('master_link_status'),direct=int(info['connected_slaves'])))
 ok=len(rows)==3 and all((r['role']=='master' and r['direct']==2) if r['name']==p else
       (r['role']=='slave' and r['status']=='up' and r['upstream']==addr and r['direct']==0) for r in rows)
 event('replication' if ok else 'replication-syncing',master=p,address=addr,brokers=rows)
 return ok
def spare():
 return wait(lambda:healthy() and full('worker',2) and full('api',2) and full('model',2),210)
def result(x):
 assert request(0,'reclaim','probe',x,True)
 y=wait(lambda:call('result',dict(id=x['id']))[1],45)
 assert y['commits']==1 and y['attempts']>=2,y.get('attempts')
def crashWorker():
 x,p=claim()
 t=clock()
 k('delete','pod',p,'--force','--grace-period=0','--wait=false')
 result(x)
 event('worker-job',elapsed=seconds(t),job=x['id'])
 wait(lambda:full('worker',2))
def crashModel():
 p=pick('model')
 k('delete','pod',p,'--force','--grace-period=0','--wait=false')
 assert request(0,'model-survivor')
 wait(lambda:full('model',2))
def crashRedis():
 old=wait(healthy)
 x,owner=claim()
 mid=cli(old,'xpending','in','agents')
 event('redis-stop',master=old,pending=mid.splitlines()[0],job=x['id'])
 t=clock()
 try:
  try:k('exec',old,'--','sh','-c','touch /data/suspended; export REDISCLI_AUTH="$LAB_KEY"; redis-cli shutdown nosave',timeout=10)
  except (sp.CalledProcessError,sp.TimeoutExpired):pass
  new=wait(lambda: (p if (p:=primary()) and p!=old and 'role:master' in cli(p,'info','replication') else None),60,.4)
  event('promoted',old=old,new=new,elapsed=seconds(t),present=cli(new,'exists','j:'+x['id']))
 finally:
  def release():
   return k('exec',old,'--','sh','-c','rm -f /data/suspended; echo ready')=='ready'
  wait(release,60,1)
 result(x)
 event('redis-job',elapsed=seconds(t),job=x['id'])
 wait(healthy,100)
 assert 'role:slave' in cli(old,'info','replication')
 event('rejoined',replica=old,elapsed=seconds(t))
def nodeUp(n):
 return next(c['status'] for c in read('node',n)['status']['conditions'] if c['type']=='Ready')=='True'
def nodeCrash():
 x,p=claim()
 n=node(read('pod',p))
 assert n in ['proof-worker','proof-worker2','proof-worker3']
 event('node-stop',node=n,job=x['id'])
 t=clock()
 try:
  sp.check_call(['docker','stop','--timeout','1',n],timeout=35)
  result(x)
  event('node-job',node=n,elapsed=seconds(t))
  wait(lambda:not nodeUp(n),90,3)
  event('node-notready',node=n,elapsed=seconds(t))
  state('down')
 finally:
  sp.check_call(['docker','start',n],timeout=60)
 wait(lambda:nodeUp(n),180)
 event('node-ready',node=n,elapsed=seconds(t))
 spare()
def drain():
 old=wait(healthy)
 orig=pods('worker')
 p=next(p for p in orig if node(p)!=node(read('pod',old)))
 n=node(p)
 assert n in ['proof-worker','proof-worker2','proof-worker3']
 event('draining',node=n,pod=podname(p))
 try:
  # The local PV stays pinned. Drain the stateless agent workload only.
  k('drain',n,'--pod-selector=app=worker','--ignore-daemonsets','--timeout=120s',timeout=135)
  wait(lambda:full('worker',2) and all(node(a)!=n for a in pods('worker')))
  state('drained')
 finally:k('uncordon',n)
def roll():
 p=pick('worker')
 k('set','env','deploy/worker','REVISION_PROBE=2')
 k('rollout','status','deploy/worker','--timeout=100s',timeout=120)
 assert p not in [podname(x) for x in pods('worker')]
 assert request(0,'update')
 k('rollout','undo','deploy/worker')
 k('rollout','status','deploy/worker','--timeout=100s',timeout=120)
 assert 'REVISION_PROBE' not in json.dumps(read('deploy','worker')['spec']['template'])
 assert request(1,'undo')
def exercise(fn,r):
 spare();t=clock();event('inject',test=fn.__name__,rep=r)
 fn();spare()
 if fn in (nodeCrash,crashRedis):topology()
 event('recovered',test=fn.__name__,rep=r,elapsed=seconds(t))
 batch(fn.__name__+str(r),4)
def hpa():
 d=read('hpa','worker')['status']
 n=d.get('currentReplicas',0)
 event('hpa',n=n,desired=d.get('desiredReplicas'),metric=d.get('currentMetrics'))
 return n
def autoscale():
 k('apply','-f','ha/hpa.yaml')
 wait(lambda:read('hpa','worker').get('status',{}).get('currentMetrics'),120,5)
 peak=0;t=clock()
 while seconds(t)<140:
  peak=max(hpa(),peak)
  if peak>2 and full('worker',3):break
  batch('hpa',6);time.sleep(3.3)
 assert peak>2
 t=clock();wait(lambda:hpa()==2 and len(pods('worker'))==2,300,12)
 event('scaled',peak=peak,down=seconds(t))
 k('delete','hpa','worker')
def poison():
 x=job(0,'poison')
 assert call('submit',x)[0]==202 and call('submit',x)[0]==200
 y=wait(lambda:(r if (r:=call('result',dict(id=x['id'])))[0]==200 else None),45)[1]
 assert y['status']=='failed' and y['attempts']==2 and y['commits']==1
 event('dlq',attempts=y['attempts'],commits=y['commits'])
state('before')
for a in ['broker','sentinel','worker','api','model']:
 assert len({node(p) for p in pods(a)})==min(3,len(pods(a)))
for name in ('api','worker','model','broker','sentinel'):
 event('limits',app=name,values=k('exec',pick(name),'--','sh','-c','cat /sys/fs/cgroup/cpu.max /sys/fs/cgroup/memory.max').splitlines())
begin=clock()
event('start',duration=duration,interval=interval)
background=threading.Thread(target=load,daemon=True);background.start()
threading.Thread(target=monitor,daemon=True).start()
try:
 for r in range(rounds):
  for i,fn in enumerate([crashRedis,crashWorker,crashModel,nodeCrash,drain,roll]):
   due=begin+(r*1080+i*105+20 if long else i*45)
   if stop.wait(max(0,due-clock())):raise AssertionError(aborted)
   try:exercise(fn,r)
   except Exception as exc:
    import traceback
    event('fault-error',test=fn.__name__,rep=r,error=type(exc).__name__)
    traceback.print_exc()
    if not long:raise
  if not long:break
 background.join()
 assert all(f.result() for f in pending) and not aborted
 event('sustained',seconds=seconds(begin),n=len(pending))
finally:stop.set();pool.shutdown()
poison()
autoscale()
state('final')
topology()
assert call('stats')[1]==dict(active=0,dead=1)
event('done',master=wait(healthy))
assert not any(json.loads(line)['event']=='fault-error' for line in Path('proof/events.jsonl').read_text().splitlines())
