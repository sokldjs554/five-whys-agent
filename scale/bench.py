"""Loopback only. Synthetic HTTP driver for the fixed V18 fixtures and isolated Redis lab."""
import os,sys,json,time,statistics as st,shutil,uuid,hashlib,subprocess as sp,asyncio,math,tempfile,signal,secrets
from pathlib import Path
from collections import Counter
import psutil,redis,aiohttp
from urllib.request import urlopen
root=Path(__file__).resolve().parent
os.chdir(root)
base=Path(os.environ['BASE']).resolve()
home=Path(os.environ['QWEN_HOME']).resolve()
old=root.parent/'experiments/five-whys/submission/traffic'
P=int(os.getenv('LAB_PORT',19120))
assert 19000<=P<22000
origin='http://127.0.0.1:'+str(P)
key=secrets.token_hex(32)
out=Path(sys.argv[1]).resolve()
out.mkdir(exist_ok=False,parents=True)
procs=[]
env=dict(os.environ,LAB_KEY=key,REDIS_PORT=str(P+1),PORT=str(P),BASE=str(base),QWEN_SIZE='0.5',LAB_API=origin,OPENBLAS_NUM_THREADS='1',FIVEWHYS_LOCAL_ENABLED='1',NO_PROXY='*',PYTHONDONTWRITEBYTECODE='1')
for k in ('FIVEWHYS_WORKER_KEY','DESK_EMBEDDING_URL','CAP','RATE','BIND','PRIVATE','REDIS_HOST'):env.pop(k,None)
log=(out/'service.log').open('w')
db=redis.Redis(port=P+1,password=key,decode_responses=True)
def spawn(*cmd,cwd=root,**extra):
    p=sp.Popen(cmd,env={**env,**extra},cwd=cwd,stdout=log,stderr=log,start_new_session=True)
    procs.append(p)
    return p
def kill(p):
    if p.poll() is None:
        os.killpg(p.pid,signal.SIGTERM)
        try:p.wait(3)
        except sp.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);p.wait()
def clean():
    for p in reversed(procs):kill(p)
    procs.clear()
def record(file,**d):
    with (out/(file+'.jsonl')).open('a') as f:print(json.dumps(d,separators=(',',':')),file=f)
def guard():
    mem=cpu=0
    for child in [psutil.Process(),*psutil.Process().children(recursive=True)]:
        try:
            mem+=child.memory_info().rss
            c=child.cpu_times();cpu+=c.user+c.system
        except psutil.NoSuchProcess:pass
    if mem>6*1024**3 or shutil.disk_usage(out).free<1024**3:raise RuntimeError('resource stop')
    return mem/1048576,cpu
def model(port,slots,batch):
    cmd=[str(home/'llama-b7757/llama-server'),'-m',str(home/'weights.gguf'),'-a','qwen2.5-0.5b-instruct','--host','127.0.0.1','--port',str(port),'-np',str(slots),'-c',str(1536*slots),'-t','1','-tb','1','-b','64','-ub','32','--no-warmup','--no-repack','--no-direct-io','--no-webui','--cache-ram','0','--threads-http',str(max(slots,2)),'-ctk','q8_0','--cont-batching' if batch else '--no-cont-batching']
    return spawn(*cmd)
async def ready(url,proc):
    for i in range(500):
        if proc.poll()!=None:raise RuntimeError('startup '+str(proc.args[:1]))
        try:
            with urlopen(url,timeout=.5) as r:
                if r.status==200:return
        except OSError:pass
        await asyncio.sleep(.1)
    raise RuntimeError('not ready')
def worker():
    return spawn(sys.executable,'-u','consumer.py',PORT='')
async def start(cfg):
    global models,workers
    v,w,s,replicas,batch=cfg
    env.update(WORKERS=str(w),SLOTS=str(s),PROFILE='edge',LAB_MODEL=','.join('http://127.0.0.1:'+str(P+2+i) for i in range(replicas)))
    models=[model(P+2+i,s//replicas,batch) for i in range(replicas)] if s else []
    if v=='v18':
        adapter=(old/'queue.mjs').read_text()
        if not s:
            adapter=adapter.replace('const worker=(await import',"""source=source.replace('reconcile(audit(original.question,original.release), b.result)','b.result');
const worker=(await import""")
        api=spawn('node','--input-type=module','-e',adapter,cwd=old)
        await ready(origin+'/rows',api)
        workers=[spawn(sys.executable,'-u','poll.py',PORT='') for _ in range(w)]
    else:
        with (out/'redis.conf').open('w') as f:
            f.write(f'bind 127.0.0.1\nport {P+1}\nrequirepass {key}\nsave ""\nappendonly no\nmaxmemory 192mb\nmaxmemory-policy noeviction\n')
        (out/'redis.conf').chmod(0o600)
        red=spawn(os.environ['REDIS_BINARY'],str(out/'redis.conf'))
        for i in range(80):
            try:
                if db.ping():break
            except redis.ConnectionError:await asyncio.sleep(.05)
        assert red.poll() is None and db.info()['process_id']==red.pid
        (out/'redis.conf').unlink()
        api=spawn('node','gateway.mjs',**({'CAP':'12','RATE':'25'} if v=='same' else {}))
        await ready(origin+'/ready',api)
        workers=[worker() for _ in range(w)]
    for i,p in enumerate(models):await ready('http://127.0.0.1:'+str(P+2+i)+'/health',p)
    await asyncio.sleep(.5)
    assert all(p.poll() is None for p in workers)
qs=['주문 504 원인?','커넥션 풀 고갈과 캐시 스탬피드 차이?','추천 모델 지연 원인은?','주문 서비스 장애의 매출 손실이 얼마야?']
async def post(path,body,headers=None):
    async with session.post(origin+path,json=body,headers=headers) as res:
        return res.status,await res.json()
async def get(path,headers=None):
    async with session.get(origin+path,headers=headers) as res:
        return await res.json()
def check(x,t,q,k):
    if t=='infra':return x.get('echo')==k
    if t=='hold':return x['status']=='held' and not x['refs'] and not x['calls']
    if x['status']!='answered' or x['calls']!=int(not x['cache']):return False
    text=' '.join(p['text'] for p in x['points'])
    refs=x['refs']
    if set(i for p in x['points'] for i in p['refs'])!=set(range(1,len(refs)+1)):return False
    if q==0:return '504' in text and 'customer_ref' in text and 'change:2' in refs and any(i.startswith('log:') for i in refs)
    return '공통점' in text and '차이점' in text and {i.split(':')[1] for i in refs}=={'2025-11-14-db-connection-pool','2025-01-17-cache-stampede'}
async def one(i,t,q,due,client=None,fixed=None):
    client=client or 'b'+str(i)
    k=fixed or uuid.uuid4().hex
    await asyncio.sleep(max(0,due-time.monotonic()))
    at=time.monotonic()
    d=dict(i=i,t=t,q=q,at=round(at-beg,4),code=0)
    try:
        if classic:
            cookie=hashlib.sha256(client.encode()).hexdigest()
            headers={'Cookie':'__Host-fw='+cookie}
            code,b=await post('/api/investigate',dict(question=qs[q],period='전체 기간',service='주문 서비스',engine='local',refresh=t!='cache',requestId=str(uuid.UUID(k))),headers)
        else:code,b=await post('/submit',dict(id=k,client=client,type=t,q=q))
        d.update(code=code,admit=round((time.monotonic()-at)*1000,2),depth=b.get('depth'))
        if code not in [200,202]:return d
        if classic:
            k=b['id']
            x=await get('/done/'+k,headers)
            tm=x.get('timings') or {}
            x.update(calls=x.get('modelCalls'),cache=int(x.get('cached',False)),queue=x.get('queueMs') or 0,model=tm.get('inferenceMs',0),tokens=tm.get('generated',0),worker=tm.get('worker'),refs=[s['key'] for s in x.get('sources',[])])
        else:
            c,x=await post('/result',dict(id=k,wait=60000))
            if c==202:c,x=await post('/result',dict(id=k,wait=50000))
            if c!=200:d.update(error='result'+str(c));return d
        d.update({a:x.get(a) for a in ('queue','model','calls','cache','tokens','status','worker','attempts','server')},ok=x['status'] in ['answered','held','ack'],valid=check(x,t,q,k))
        if t=='cache' and x.get('cache'):d.update(model=0,tokens=0)
        return d
    except Exception as e:
        d.update(error=type(e).__name__);return d
    finally:d['ms']=round((time.monotonic()-at)*1000,3)
async def clear():
    if classic:await get('/reset')
    else:
        assert db.xlen('in')==0 and db.xpending('in','agents')['pending']==0
        # Only the randomly authenticated disposable server created for this test.
        keys=[k for k in db.scan_iter() if k.startswith(('j:','cache:','user:','rate','dead','balance'))]
        if keys:db.unlink(*keys)
async def case(cfg,tag,n,rep=0,rate=0,kind='model'):
    global beg
    await clear()
    if kind=='mix':
        if classic:await post('/prime',[hashlib.sha256(('b'+str(i)).encode()).hexdigest() for i in range(n) if i%5==1])
        else:
            beg=time.monotonic()
            x=await one(0,'model',0,beg,'warm')
            assert x.get('valid'),x
            # Materialize a prior response for each matching synthetic browser only.
            for i in range(1,n,5):db.setex(f'cache:v18:b{i}:0:m',900,db.get('cache:v18:warm:0:m'))
            db.delete('rate')
    mem,cpu=guard();peak=mem;depth=0
    beg=time.monotonic()+.05
    tasks=[]
    for i in range(n):
        t,q=[('model',0),('cache',0),('hold',2),('model',1),('hold',3)][i%5] if kind=='mix' else (kind,(i+rep)%2)
        tasks.append(asyncio.create_task(one(i,t,q,beg+(i/rate if rate else 0))))
    group=asyncio.gather(*tasks)
    while not group.done():
        await asyncio.wait([group],timeout=.25)
        m,_=guard();peak=max(peak,m)
        if time.monotonic()-beg>120+((n-1)/rate if rate else 0):raise TimeoutError('drain')
        try:dep=sum(j['status'] in ['queued','running'] for j in (await get('/rows'))['jobs']) if classic else db.xlen('in')
        except (aiohttp.ClientError,asyncio.TimeoutError) as exc:
            record('samples',tag=tag,rep=rep,sampleError=type(exc).__name__)
            continue
        depth=max(depth,dep)
        if rate:record('samples',tag=tag,rep=rep,t=round(time.monotonic()-beg,2),active=dep,rss=round(m,2))
    rows=await group
    elapsed=max(r['at']+r['ms']/1000 for r in rows)-min(r['at'] for r in rows)
    cpu=round((guard()[1]-cpu)*100/elapsed,2)
    good=[r for r in rows if r.get('ok')]
    accepted=sum(r['code'] in (200,202) for r in rows)
    if classic:
        a=await get('/rows')
        commits=[a['commits'].get(j['id'],0) if j['engine']=='local' else 1 for j in a['jobs'] if j['created']>time.time()-elapsed-3]
    else:commits=[int(db.hget(k,'commits') or 0) for k in db.scan_iter('j:*') if db.hget(k,'identity').split(':')[0]!='warm']
    valid=sum(r['valid'] for r in good)
    def avg(k):return round(st.mean([r[k] or 0 for r in good]),2) if good else None
    def pct(k):return sorted(r['ms'] for r in good)[math.ceil(len(good)*k/100)-1] if good else None
    summary=dict(cfg=cfg,tag=tag,rep=rep,n=n,kind=kind,rate=rate,elapsed=round(elapsed,4),admitted=accepted,done=len(good),valid=valid,tps=round(len(good)/elapsed,4),p50=pct(50),p95=pct(95),p99=pct(99),queue=avg('queue'),active=depth,peak=round(peak,1),cpu=cpu,miss=abs(accepted-sum(v>0 for v in commits)),dup=sum(max(0,v-1) for v in commits),limit=sum(r['code']==429 for r in rows),errors=sum(r['code']>=500 for r in rows),timeouts=sum('error' in r for r in rows),calls=sum(r.get('calls') or 0 for r in good),cached=sum(r.get('cache') or 0 for r in good))
    idx=uuid.uuid4().hex[:12]
    for r in rows:record('requests',run=idx,**r)
    record('cases',run=idx,**summary)
    print(cfg,tag,n,rep,rate,len(good),valid,summary['p95'],summary['tps'],summary['miss'],summary['dup'],flush=True)
    assert not summary['miss']+summary['dup'] and summary['errors']+summary['timeouts']<=.05*n,summary
    if tag=='warm':
        assert valid==n,rows[:2]
        if classic and kind!='infra':assert (await get('/seed'))['ok']
async def suite(cfg,run):
    global classic,session
    classic=cfg[0]=='v18'
    try:
        await start(cfg)
        async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(limit=1100,keepalive_timeout=1),headers={'X-Lab':key},timeout=aiohttp.ClientTimeout(total=119)) as session:
            await case(cfg,'warm',min(8,max(2,cfg[1])),kind='model' if cfg[2] else 'infra')
            await run(cfg)
    finally:clean()
async def execute(cfg):
    if mode=='test':
        await case(cfg,'test',10)
        await case(cfg,'mix',10,kind='mix')
    elif mode=='soak':await case(cfg,'soak',3601,rate=1)
    elif mode=='matrix':
        for r in range(3):await case(cfg,'matrix',10,r)
    elif mode=='quota':
        for r in range(3):await case(cfg,'steady',113,r,1.5)
    elif mode=='steady':
        for rate in (1.5,1.9,2,2.1):
            for r in range(3):await case(cfg,'steady',int(75*rate)+1,r,rate)
    elif mode=='rates':
        for rate in (.8,1,1.5,2,2.5,3,4,6):
            for r in range(3):await case(cfg,'stress',int(30*rate)+1,r,rate)
    else:
        for n in [10,50,100,200,500,1000]:
            for r in range(3):await case(cfg,'spike',n,r,kind=mode)
mode=sys.argv[2]
async def main():
    for arg in sys.argv[3:]:
        v,w,s,c,b=arg.split('-')
        await suite((v,int(w),int(s),int(c),bool(int(b))),execute)
if __name__=='__main__':asyncio.run(main())
