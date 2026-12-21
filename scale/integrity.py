"""Queue policy and stale-writer assertions, synthetic isolated Redis, no model."""
import sys,asyncio,os,uuid,json
os.environ['LAB_PORT']='19644'
assert len(sys.argv)==2
sys.argv.append('integrity')
import bench as lab
async def run():
 try:
  await lab.start(('same',1,0,1,True))
  lab.kill(lab.workers[0])
  lab.classic=False
  async with lab.aiohttp.ClientSession(headers={'X-Lab':lab.key}) as s:
   lab.session=s
   results={}
   def job(user=''):
    return dict(id=uuid.uuid4().hex,type='infra',q=0,client=user or uuid.uuid4().hex)
   async def issue(j):
    async with s.post(lab.origin+'/submit',json=j) as r:
     return r.status,(await r.json()).get('cause'),r.headers.get('Retry-After')
   first=job()
   codes=sorted(x[0] for x in await asyncio.gather(*(issue(first) for _ in range(20))))
   assert codes==[200]*19+[202]
   results['issuedOnce']=dict(queued=codes.count(202),replays=codes.count(200))
   assert (await issue(dict(first,q=1)))[0]==409
   assert (await issue(dict(first,client='alien')))[0]==409
   db=lab.db
   mid,row=db.xreadgroup('agents','old',{'in':'>'},count=1)[0][1][0]
   assert row['job']==first['id']
   assert len(db.xclaim('in','agents','new',0,[mid]))==1
   async def finish(worker):
    return await lab.post('/finish',dict(id=first['id'],mid=mid,worker=worker,result=dict(status='ack',echo=worker)))
   a=await finish('old');b=await finish('new');c=await finish('old')
   assert a[0]==409 and b[1]['ok']==1 and c[1]['ok']==0
   x=(await lab.post('/result',dict(id=first['id'])))[1]
   assert x['commits']==1 and x['echo']=='new'
   results['transferredLease']=[a[0],b[1]['ok'],c[1]['ok'],x['commits']]
   await lab.clear()
   for i in range(6):assert (await issue(job('sameuser')))[0]==202
   results['user']=await issue(job('sameuser'))
   for i in range(6):assert (await issue(job()))[0]==202
   results['queue']=await issue(job())
   assert results['user']==(429,'rate','60') and results['queue']==(429,'queue','2')
   assert db.xlen('in')==12
   lab.worker()
   async def drain():
    for _ in range(100):
     if not db.xlen('in'):return
     await asyncio.sleep(.1)
    raise TimeoutError()
   await drain()
   for i in range(13):
    assert (await issue(job()))[0]==202
    if i==9:await drain()
   await drain()
   results['global']=await issue(job())
   assert results['global']==(429,'rate','60')
   writes=[db.hget(k,'commits') for k in db.scan_iter('j:*')]
   assert writes==['1']*25
   results['uniqueCommits']=len(writes)
   print(json.dumps(results,indent=2))
 finally:lab.clean()
asyncio.run(run())
