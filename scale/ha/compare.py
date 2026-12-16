"""Run V19 Streams and V20 Sentinel on the same CPU set and same pre-generated schedule."""
import asyncio,os,sys,time,subprocess,signal,json,tempfile,shutil
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import bench as b
import redis
mode=sys.argv[2]
cfg=sys.argv[3]
assert mode in ['model','infra','constant','check']
assert cfg in ['single','ha']
P=b.P
ports=[P+1,P+5,P+6]
sent=[P+7,P+8,P+9]
s=int(mode!='infra')*2
def server(i,d):
 p=ports[i]
 location=d/str(p);location.mkdir(exist_ok=True)
 opts=['bind 127.0.0.1','port '+str(p),'requirepass '+b.key,'masterauth '+b.key,'dir '+str(location),'repl-diskless-sync-delay 0','maxmemory 144mb','maxmemory-policy noeviction','save ""','appendonly yes','appendfsync everysec']
 if i:opts.append('replicaof 127.0.0.1 '+str(ports[0]))
 f=location/'redis.conf';f.write_text('\n'.join(opts)+'\n')
 return b.spawn(os.environ['REDIS_BINARY'],str(f))
async def start(d):
 b.env.update(LAB_MODEL='http://127.0.0.1:'+str(P+2),SLOTS=str(s),WORKERS='2')
 if s:
  model=b.model(P+2,2,True)
  await b.ready('http://127.0.0.1:'+str(P+2)+'/health',model)
 procs=[server(i,d) for i in range(3)]
 for _ in range(100):
  try:
   if b.db.info()['connected_slaves']==2:break
  except redis.ConnectionError:pass
  await asyncio.sleep(.2)
 assert b.db.info()['process_id']==procs[0].pid
 for p in sent:
  f=d/str(p)
  f.write_text(f"""bind 127.0.0.1
port {p}
dir {d}
requirepass {b.key}
sentinel monitor fw 127.0.0.1 {P+1} 2
sentinel auth-pass fw {b.key}
sentinel down-after-milliseconds fw 3000
sentinel failover-timeout fw 15000
sentinel parallel-syncs fw 2
""")
  b.spawn(os.environ['REDIS_BINARY'],str(f),'--sentinel')
 b.env['REDIS_SENTINELS']=','.join('127.0.0.1:'+str(p) for p in sent)
 api=b.spawn('node','ha/gateway.mjs')
 await b.ready(b.origin+'/ready',api)
 workers=[b.spawn(sys.executable,'-u','ha/consumer.py',PORT='') for i in range(2)]
 await asyncio.sleep(2)
 assert all(x.poll() is None for x in workers)
async def main(d):
 b.classic=False
 try:
  if cfg=='ha':await start(d)
  else:await b.start(('stream',2,s,1,True))
  async with b.aiohttp.ClientSession(connector=b.aiohttp.TCPConnector(limit=1100,keepalive_timeout=1),headers={'X-Lab':b.key},timeout=b.aiohttp.ClientTimeout(total=119)) as session:
   b.session=session
   setup=(cfg,2,s,1,True)
   await b.case(setup,'warm',2,kind='model' if s else 'infra')
   if mode=='constant':
    for r in range(3):await b.case(setup,'steady',76,r,1.25)
   else:
    for n in ([10] if mode=='check' else [10,50,100,500,1000]):
     for r in range(1 if mode=='check' else 3):await b.case(setup,'spike',n,r,kind='model' if s else 'infra')
 finally:b.clean()
if __name__=='__main__':
 with tempfile.TemporaryDirectory() as p:asyncio.run(main(Path(p)))
