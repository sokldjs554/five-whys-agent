"""Identical per-namespace traffic for the original V19 single Redis and the Sentinel experiment."""
import asyncio,aiohttp,math
from test import job,clock,event,wait,Path,k,os,sys,cli,healthy
version=sys.argv[1]
async def suite(client,server):
 async def post(path,body):
  async with client.post('http://127.0.0.1:19090/'+path,json=body) as res:
   return res.status,await res.json()
 async def one(i,kind,start,speed):
  req=job(i,kind);await asyncio.sleep(max(0,start+(i/speed if speed else 0)-clock()))
  t=clock();d=dict(i=i,id=req['id'],q=i%2,issued=round(t-start,4),code=0)
  try:
   code,y=await post('submit',req)
   d.update(code=code,cause=y.get("cause"),depth=y.get("depth"),admitMs=round((clock()-t)*1000,2))
   if code not in [200,202]:return d
   c,x=await post('result',dict(id=req['id'],wait=55000))
   refs=x.get('refs') or [];body=' '.join(p['text'] for p in x.get('points',[]))
   ok=(x.get('echo')==req['id'] if kind=='infra' else x.get('calls')==1 and x.get('tokens',0)>0 and (('504' in body and 'change:2' in refs and any(v.startswith('log:') for v in refs)) if i%2==0 else '공통점' in body and '차이점' in body and {v.split(':')[1] for v in refs}=={'2025-11-14-db-connection-pool','2025-01-17-cache-stampede'}))
   d.update(response=c,valid=ok,**{f:x.get(f) for f in ['worker','server','calls','tokens','model','queue','refs','status','commits','attempts']})
   return d
  except Exception as exc:d['error']=type(exc).__name__;return d
  finally:d['ms']=round(1000*(clock()-t),3)
 for kind,counts,rate in [('model',[6],0),('model',[46],1.5),('model',[10,50,100,500,1000],0),('infra',[10,50,100,500,1000],0)]:
  for n in counts:
   for repeat in range(1 if n==6 else 3):
    if cli(server,'xlen','in')!='0':raise RuntimeError('not drained')
    cli(server,'del','rate')
    begin=clock()+.1
    a=await asyncio.gather(*(one(i,kind,begin,rate) for i in range(n)))
    elapsed=max(x['issued']+x['ms']/1000 for x in a)-min(x['issued'] for x in a)
    accepted=sum(x['code'] in (200,202) for x in a)
    done=[r for r in a if r.get('commits')==1]
    ms=sorted(x['ms'] for x in done)
    usage=k('top','pods','--no-headers') if n!=6 else ''
    m=dict(version=version,kind=kind,n=n,rate=rate,repeat=repeat,elapsed=round(elapsed,4),accepted=accepted,done=len(done),valid=sum(x['valid'] for x in done),tps=round(len(done)/elapsed,4),p95=ms[math.ceil(len(ms)*.95)-1] if ms else None,limited=sum(x['code']==429 for x in a),errors=sum(x['code']>=500 or bool(x.get('error')) for x in a),duplicate=sum((x.get("commits") or 0)>1 for x in a))
    with open('proof/'+version+'.jsonl','a') as f:print(__import__('json').dumps(dict(**m,rows=a,usage=usage)),file=f)
    print(m,flush=True)
    if len(done)!=accepted or m['errors']>n*.05 or len({v['id'] for v in a})!=n:raise AssertionError('safety stop')
async def main():
 async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(limit=1100,keepalive_timeout=1.0),headers={'X-Lab':os.environ['LAB_KEY']},timeout=aiohttp.ClientTimeout(total=74)) as client:
  await suite(client,'broker-0' if version=='v20' else __import__('test').pods('broker')[0]['metadata']['name'])
asyncio.run(main())
