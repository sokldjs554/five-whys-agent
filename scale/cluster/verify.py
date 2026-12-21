"""Run only against the ephemeral kind-proof namespace through a loopback port-forward."""
import json,os,time,subprocess as sp,uuid,statistics
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from collections import Counter

assert sp.check_output(['kubectl','config','current-context']).strip()==b'kind-proof'
log=Path('proof/events.jsonl')
start=time.monotonic()
def note(event,**kw):
    row=dict(event=event,seconds=round(time.monotonic()-start,3),**kw)
    with log.open('a') as f:print(json.dumps(row),file=f)
    if event!='request':print(row,flush=True)
def k(*a):
    return sp.check_output(['kubectl','-n','fw-proof',*a],text=True,timeout=170)
def read(*a):return json.loads(k('get',*a,'-o','json'))
def until(f,timeout=120,period=2):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        result=f()
        if result:return result
        time.sleep(period)
    raise TimeoutError(str(f))
def pod(name='worker'):
    return [p for p in read('pods','-l','app='+name)['items'] if not p['metadata'].get('deletionTimestamp')]
def state():
    rows=[]
    for p in read('pods')['items']:
        c=(p['status'].get('containerStatuses') or [dict(ready=False,restartCount=0)])[0]
        rows.append(dict(name=p['metadata']['name'],phase=p['status']['phase'],ready=c['ready'],
                         started=c.get('started'),restarts=c['restartCount'],resources=p['spec']['containers'][0]['resources']))
    note('pods',rows=rows)
    return rows
def ready(n):
    ps=pod()
    return len(ps)==n and all(any(c['type']=='Ready' and c['status']=='True' for c in x['status']['conditions']) for x in ps)
def scale(n):
    k('scale','deploy/worker','--replicas='+str(n))
    until(lambda:ready(n))
    state()
def call(path,data=None,key=True):
    req=Request('http://127.0.0.1:19090/'+path, data=json.dumps(data).encode() if data else None,
        headers={'x-lab':os.environ['LAB_KEY']} if key else {})
    with urlopen(req,timeout=75) as r:return json.load(r)
def submit(q=0):
    x=dict(id=uuid.uuid4().hex,client=uuid.uuid4().hex,type='model',q=q)
    call('submit',x)
    return x
def result(x,stage,issued):
    y=call('result',dict(id=x['id'],wait=60000))
    refs=y.get('refs') or []
    text=' '.join(p['text'] for p in y.get('points',[]))
    quality=(('504' in text and 'change:2' in refs and any(k.startswith('log:') for k in refs)) if not x['q']
             else ('공통점' in text and '차이점' in text and len(refs)==2 and {k.split(':')[1] for k in refs}=={'2025-11-14-db-connection-pool','2025-01-17-cache-stampede'}))
    note('request',stage=stage,id=x['id'],q=x['q'],wall=round(time.monotonic()-issued,3),valid=quality,
         **{a:b for a,b in y.items() if a!='points'})
    assert y.get('status')=='answered' and y['calls']==1 and y['tokens']>0 and y['commits']==1 and quality,y
    return y
def req(i,tag):
    t=time.monotonic()
    return result(submit(i%2),tag,t)
def workload(n,tag,concurrency=8):
    t=time.monotonic()
    with ThreadPoolExecutor(max_workers=concurrency) as pool:rows=list(pool.map(lambda i:req(i,tag),range(n)))
    elapsed=time.monotonic()-t
    note('batch',stage=tag,n=n,elapsed=round(elapsed,3),tps=round(n/elapsed,3),workers=dict(Counter(r['worker'] for r in rows)),
         avgMs=round(statistics.mean(r['ms'] for r in rows)),p95Ms=sorted(r['ms'] for r in rows)[int(.95*n-.00001)])
    assert not call('stats')['active']
def control(name,*cmd):return k('exec',name,'--',*cmd)
def rollout():
    k('rollout','status','deploy/worker','--timeout=140s')
    until(lambda:ready(1))
    state()
def endpoints():
    return sum(len(s.get('addresses',[])) for s in read('endpoints','worker').get('subsets') or [])
def hpa():
    d=read('hpa','worker')['status']
    n=d.get('currentReplicas',0)
    note('autoscaler',replicas=n,target=d.get('desiredReplicas'),metrics=d.get('currentMetrics'),ready=sum(
        p['status'].get('containerStatuses',[{}])[0].get('ready',False) for p in pod()))
    return n

initial=state()
assert len(initial)==4 and all(x['phase']=='Running' and x['started'] and x['ready'] for x in initial)
try:call('stats',key=False);raise AssertionError('missing auth')
except HTTPError as e:assert e.code==403
note('unauthorized',status=403)
for name in ('api','broker','worker','model'):
    cmd='cat /sys/fs/cgroup/cpu.max /sys/fs/cgroup/memory.max'
    note('cgroup',service=name,limits=k('exec','deploy/'+name,'--','sh','-c',cmd).splitlines())
workload(2,'warm',1)
t=time.monotonic()
first=submit()
assert call('submit',first)['duplicate']
try:call('submit',dict(first,q=1));raise AssertionError('conflict accepted')
except HTTPError as e:assert e.code==409
prior=result(first,'cache-seed',t)
assert call('submit',first)['duplicate']
hit=dict(first,id=uuid.uuid4().hex,type='cache')
assert call('submit',hit)['cached']==1
a=call('result',dict(id=hit['id']))
assert a['cache'] and not a['calls'] and a['points']==prior['points'] and a['refs']==prior['refs']
miss=dict(hit,id=uuid.uuid4().hex,client=uuid.uuid4().hex)
t=time.monotonic()
assert call('submit',miss)['cached']==0
result(miss,'other-client',t)
note('cache-scope',callsOnHit=a['calls'],crossClient=False,duplicateBefore=True,duplicateAfter=True,conflict=409)
for count in [1,2,4]:
    scale(count)
    workload(4*count,'preload'+str(count),count)
    for r in range(3):workload(12,f'scale{count}-{r}')
scale(1)
# Avoid targeting a terminating Pod left over from scale-down.
until(lambda:len(read('pods','-l','app=worker')['items'])==1 and ready(1) and endpoints()==1)
p=pod()[0]['metadata']['name']
priorRestarts=pod()[0]['status']['containerStatuses'][0]['restartCount']
control(p,'touch','/tmp/fail-ready')
until(lambda:endpoints()==0 and not ready(1),40)
note('removed-from-service',pod=p)
control(p,'rm','/tmp/fail-ready')
until(lambda:endpoints()==1 and ready(1),45)
note('rejoined-service',pod=p)
control(p,'touch','/tmp/fail-live')
t=time.monotonic()
until(lambda:pod()[0]['status']['containerStatuses'][0]['restartCount']>priorRestarts,100)
until(lambda:ready(1))
note('liveness-restart',elapsed=round(time.monotonic()-t,3))
req(0,'pre-kill')
control(p,'touch','/tmp/hold-claim')
issued=time.monotonic()
x=submit()
assert call('submit',x)['duplicate']
until(lambda:call('result',dict(id=x['id']))['attempts']==1,15,.2)
t=time.monotonic()
k('delete','pod',p,'--wait=false')
until(lambda:ready(1))
replacement=pod()[0]['metadata']['name']
assert replacement!=p
note('replaced',before=p,after=replacement,elapsed=round(time.monotonic()-t,3))
y=result(x,'reclaimed',issued)
assert y['attempts']==2
note('job-recovery',elapsed=round(time.monotonic()-t,3),attempts=y['attempts'],commits=y['commits'])
workload(4,'post-kill')
# Drain the only endpoint, submit a real question while absent, then restore it.
k('scale','deploy/model','--replicas=0')
until(lambda:not read('endpoints','model').get('subsets') and not pod('model'))
issued=time.monotonic()
x=submit(0)
until(lambda:call('result',dict(id=x['id'])).get('attempts')==1,10,.15)
time.sleep(1)
assert 'status' not in call('result',dict(id=x['id']))
t=time.monotonic()
k('scale','deploy/model','--replicas=1')
k('rollout','status','deploy/model','--timeout=120s')
note('model-ready',elapsed=round(time.monotonic()-t,3))
y=result(x,'model-retry',issued)
assert y['attempts']==2
note('model-recovered',elapsed=round(time.monotonic()-issued,3),attempts=y['attempts'],writes=y['commits'])
# Two replicas behind one service. New connections are balanced by kube-proxy.
scale(4)
k('scale','deploy/model','--replicas=2')
k('rollout','status','deploy/model','--timeout=120s')
until(lambda:sum(len(s.get('addresses',[])) for s in read('endpoints','model').get('subsets',[]))==2)
workload(8,'replica-preload')
for i in range(3):workload(12,'two-models-'+str(i))
for server in pod('model'):
    name=server['metadata']['name']
    lines=k('logs',name).splitlines()
    requests=sum('POST /v1/chat/completions' in line and '200' in line for line in lines)
    note('model-request-count',name=name,n=requests)
    assert requests>0
k('scale','deploy/model','--replicas=1')
k('rollout','status','deploy/model','--timeout=100s')
scale(1)
req(0,'pre-update')
old=pod()[0]['metadata']['name']
k('set','env','deploy/worker','REVISION_PROBE=2')
rollout()
new=pod()[0]['metadata']['name']
assert old!=new
req(0,'rollout')
k('rollout','undo','deploy/worker')
rollout()
assert pod()[0]['metadata']['name']!=new
assert 'REVISION_PROBE' not in [v['name'] for v in pod()[0]['spec']['containers'][0]['env']]
req(1,'rollback')
note('rollback',success=True)
k('apply','-f','cluster/hpa.yaml')
until(lambda:(read('hpa','worker').get('status',{}).get('currentMetrics') or [{}])[0].get('resource',{}).get('current',{}).get('averageValue'),120,5)
initial=hpa()
maximum=initial
t=time.monotonic()
with ThreadPoolExecutor(max_workers=6) as pool:
    i=0
    while time.monotonic()-t<110:
        list(pool.map(lambda j:req(j,'hpa'),range(i,i+6)))
        i+=6
        maximum=max(maximum,hpa())
        if maximum>=2 and endpoints()>=2 and time.monotonic()-t>45:break
        time.sleep(1.8)
note('scale-peak',peak=maximum,requests=i)
assert maximum>1
state()
t=time.monotonic()
until(lambda:hpa()==1 and ready(1),300,10)
note('downscale',elapsed=round(time.monotonic()-t,3))
req(0,'post-hpa')
assert call('stats')==dict(active=0,dead=0)
state()
note('clean-drain',queue=call('stats'))
# Poison message has no model cost and is not included in quality statistics.
x=dict(id=uuid.uuid4().hex,client=uuid.uuid4().hex,type='poison',q=0)
call('submit',x)
assert call('submit',x)['duplicate']
y=call('result',dict(id=x['id'],wait=55000))
assert y['status']=='failed' and y['attempts']==2 and y['commits']==1 and y['calls']==0
assert call('stats')==dict(active=0,dead=1)
note('passed',queue=call('stats'),poisonAttempts=y['attempts'],poisonCommits=y['commits'])
