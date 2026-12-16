"""Kill only child Redis processes created by this trial. No remote access."""
from pathlib import Path
import subprocess as sp,redis,time,tempfile,secrets,json,os,signal,shutil,hashlib
from redis.sentinel import Sentinel
clock=time.monotonic
def wait(fn,timeout=55):
 end=clock()+timeout
 while clock()<end:
  try:
   ok=fn()
   if ok:return ok
  except (redis.RedisError,IndexError,ValueError,OSError):pass
  time.sleep(.08)
 raise TimeoutError(fn)
def trial(mode,rep,root,procs):
 secret=secrets.token_hex(24);port=21260 if mode=='ha-disconnected' else 21240;ha=mode.startswith('ha')
 def run(file,*extra):
  p=sp.Popen([os.environ['REDIS_BINARY'],str(file),*extra],stdout=sp.DEVNULL,stderr=sp.DEVNULL)
  procs.append(p);return p
 def server(i,source=None):
  d=root/str(i);d.mkdir(exist_ok=True)
  if source:shutil.copy(source,d/'dump.rdb')
  f=d/'redis.conf';f.write_text(f"""bind 127.0.0.1
port {port+i}
dir {d}
save ""
requirepass {secret}
masterauth {secret}
appendonly {'no' if mode=='single' or source else 'yes'}
appendfsync everysec
repl-diskless-sync-delay 0
"""+(f'replicaof 127.0.0.1 {port}\n' if 0<i<3 else ''))
  p=run(f)
  cli=redis.Redis(port=port+i,password=secret,socket_timeout=.45,decode_responses=True)
  assert wait(lambda:cli.info()['process_id']==p.pid,6)
  return p,cli
 master,a=server(0);slaves=[];peers=[]
 if ha:
  slaves=[server(i) for i in (1,2)]
  for i in [5,6,7]:
   f=root/f's{i}.conf'
   f.write_text(f"""bind 127.0.0.1
port {port+i}
dir {root}
requirepass {secret}
sentinel monitor fw 127.0.0.1 {port} 2
sentinel auth-pass fw {secret}
sentinel down-after-milliseconds fw 3000
sentinel failover-timeout fw 15000
sentinel parallel-syncs fw 2
""")
   run(f,'--sentinel');peers.append(('127.0.0.1',port+i))
  sentinel=Sentinel(peers,sentinel_kwargs=dict(password=secret,decode_responses=True,socket_timeout=.55),password=secret,socket_timeout=.55,decode_responses=True)
  wait(lambda:all(s.sentinel_masters()['fw']['num-other-sentinels']>=2 and s.sentinel_masters()['fw']['num-slaves']==2 for s in sentinel.sentinels))
  wait(lambda:all(c.info()['master_link_status']=='up' for _,c in slaves))
  client=sentinel.master_for('fw')
  assert client.ping()
 a.xgroup_create('in','workers',id='0',mkstream=True)
 for i in range(50):a.xadd('in',dict(i=i))
 a.xreadgroup('workers','stopped',{'in':'>'},count=20)
 if ha:assert a.wait(2,2500)==2
 a.save()
 backup=root/'backup.rdb';shutil.move(root/'0/dump.rdb',backup)
 # Simulated replica lag. Pause replicas briefly, acknowledge ten writes on the primary alone.
 if mode in ('ha-lag','ha-disconnected'):
  for proc,_ in slaves:proc.send_signal(signal.SIGSTOP)
  time.sleep(.14)
  if mode=='ha-disconnected':
   assert a.execute_command('CLIENT','KILL','TYPE','replica')==2
   assert a.info()['connected_slaves']==0
 for i in range(50,60):a.xadd('in',dict(i=i))
 a.xreadgroup('workers','stopped',{'in':'>'},count=10)
 ack=a.wait(1,250) if ha else None
 began=clock();master.kill();master.wait()
 for proc,_ in slaves:proc.send_signal(signal.SIGCONT)
 if ha:
  wait(lambda:sentinel.discover_master('fw')[1]!=port)
  wait(lambda:client.role()[0]=='master')
  db=client
 else:_,db=server(0)
 recovery=round(clock()-began,3)
 if ha:
  _,prior=server(0)
  wait(lambda:prior.info()['role']=='slave' and prior.info()['master_link_status']=='up',80)
  wait(lambda:db.info()['connected_slaves']==2)
 rejoin=round(clock()-began,3)
 def snapshot(c):
  rows=c.xrange('in')
  return [len(rows),c.xpending('in','workers')['pending'] if rows else 0,hashlib.sha256(json.dumps(rows).encode()).hexdigest()]
 live=snapshot(db)
 before=snapshot(prior) if ha else live
 assert live==before
 _,copy=server(4,backup)
 restored=snapshot(copy)
 assert restored[:2]==[50,20]
 recovered=[];commits=0
 if live[0]:
  recovered=db.xautoclaim('in','workers','new',0,'0-0',count=100)[1]
  for mid,v in recovered:
   for i in range(2):commits+=bool(db.set('result:'+mid,v['i'],nx=True))
   db.xack('in','workers',mid)
  assert commits==live[1] and db.xpending('in','workers')['pending']==0
 print(json.dumps(dict(mode=mode,rep=rep,acknowledgedByPrimary=60,lastWaitReplicas=ack,availableSec=recovery,rejoinSec=rejoin,found=live[0],lost=60-live[0],expectedPending=30,pending=live[1],reclaimed=len(recovered),singleWrites=commits,restored=restored[0],restorePending=restored[1],replicaEqual=live==before if ha else None)),flush=True)
if __name__=='__main__':
 for repeat in range(3):
  for name in (('ha-disconnected',) if os.getenv('CUT_ONLY') else ('single','aof','ha-wait','ha-lag','ha-disconnected')):
   with tempfile.TemporaryDirectory() as d:
    ps=[]
    try:trial(name,repeat,Path(d),ps)
    finally:
     for p in ps:
      if p.poll() is None:p.kill()
     for p in ps:p.wait()
