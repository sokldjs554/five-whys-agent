"""Same client IDs across retries of a logical job. Fixed budget, disjoint steady and burst windows."""
import asyncio,aiohttp,random,math,json,statistics
from test import job,clock,Path,k,os,sys,cli,pods,healthy
version=sys.argv[1]
async def run(client):
 broker=healthy() if version=='v20' else pods('broker')[0]['metadata']['name']
 async def one(i,begin,mode,rep):
  rng=random.Random(rep*100+i)
  j=job(i)
  target=begin+(i/1.8 if mode=='smooth' else i/5 if mode=='stress' else 0)
  await asyncio.sleep(max(0,target-clock()))
  start=clock()
  row=dict(i=i,q=j['q'],id=j['id'],sent=round(start-begin,4),slip=round(start-target,4),codes=[],sleeps=[])
  try:
   for attempt in range(4):
    async with client.post('http://127.0.0.1:19090/submit',json=j) as res:
     row['codes'].append(res.status)
     ack=await res.json()
     if res.status==202:
      row.update(admit=round(clock()-start,4),depth=ack['depth'])
      break
     if res.status!=429 or mode not in ['fixed','jitter'] or attempt==3:return row
     delay=int(res.headers['Retry-After'])
     if mode=='jitter':delay+=rng.uniform(0,2**(attempt+1))
     if delay+clock()-start>21:return row
     row['sleeps'].append(round(delay,4))
    await asyncio.sleep(delay)
   async with client.post('http://127.0.0.1:19090/result',json=dict(id=j['id'],wait=50000)) as res:
    r=await res.json()
    assert res.status==200
    row.update({f:r.get(f) for f in ('status','attempts','commits','queue','calls','tokens','model','refs','worker')})
    text=' '.join(a['text'] for a in r['points'])
    if j['q']:ok='공통점' in text and '차이점' in text and {x.split(':')[1] for x in r['refs']}=={'2025-11-14-db-connection-pool','2025-01-17-cache-stampede'}
    else:ok='504' in text and 'change:2' in r['refs'] and any(v.startswith('log:') for v in r['refs'])
    row['ok']=ok and r['status']=='answered' and r['calls']==1 and r['commits']==1 and r['tokens']>0
    return row
  except Exception as e:row['error']=type(e).__name__;return row
  finally:row['ms']=round(1000*(clock()-start),3)
 async def trial(mode,rep,n):
  assert cli(broker,'xlen','in')=='0'
  cli(broker,'del','rate')
  begin=clock()+.2
  rows=await asyncio.gather(*(one(i,begin,mode,rep) for i in range(n)))
  duration=round(clock()-begin,4)
  valid=[x for x in rows if x.get('ok')]
  info=dict(mode=mode,rep=rep,version=version,n=n,duration=duration,done=len(valid),attempts=sum(len(x['codes']) for x in rows),limited=sum(x['codes'].count(429) for x in rows))
  print(info,flush=True)
  with Path('proof/'+version+'-pacing.jsonl').open('a') as f:print(json.dumps(dict(**info,rows=rows)),file=f)
  assert len(valid)==sum(202 in r['codes'] for r in rows) and not any(r.get('error') for r in rows)
  assert info['attempts']==info['limited']+len(valid)
 await trial('warm',0,6)
 for rep in range(3):
  modes=['once','fixed','jitter','smooth','stress']
  for mode in modes[rep:]+modes[:rep]:await trial(mode,rep,100)
async def main():
 async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(limit=180,keepalive_timeout=1),headers={'X-Lab':os.environ['LAB_KEY']},timeout=aiohttp.ClientTimeout(total=62)) as client:await run(client)
asyncio.run(main())
