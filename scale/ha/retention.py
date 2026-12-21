"""Isolate consumer metadata from expiring job data. Synthetic Redis keys only, not app TPS."""
import time,os,subprocess,json,tempfile,secrets,redis
from pathlib import Path
from durability import wait
def exercise(path,rep):
 server=path/'redis.conf'
 token=secrets.token_hex(25)
 server.write_text(f'bind 127.0.0.1\nrequirepass {token}\nport 21288\ndir {path}\nsave ""\nappendonly no\nmaxmemory 48mb\nmaxmemory-policy noeviction\n')
 child=subprocess.Popen([os.environ["REDIS_BINARY"],str(server)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 try:
  db=redis.Redis(host='127.0.0.1',port=21288,password=token,decode_responses=True,socket_timeout=1)
  wait(db.ping,3)
  assert db.info()['process_id']==child.pid
  db.xgroup_create('in','agents','0',mkstream=True)
  def sample(stage):
   x=db.info()
   print(json.dumps(dict(rep=rep,stage=stage,consumers=len(db.xinfo_consumers('in','agents')),
     streamEntries=db.xlen('in'),pending=db.xpending('in','agents')['pending'],
     jobs=len(list(db.scan_iter(match='j:*'))),used=x['used_memory'],dataset=x['used_memory_dataset'],rss=x['used_memory_rss'])),flush=True)
  sample('empty')
  for i in range(1000):
   mid=db.xadd('in',{'id':i})
   db.xreadgroup('agents',f'ended-{i}',{'in':'>'},count=1)
   with db.pipeline() as q:
    q.hset(f'j:{i}','value','a'*3072).expire(f'j:{i}',20).xack('in','agents',mid).xdel('in',mid).execute()
  db.xadd('in',{'id':'pending'})
  db.xreadgroup('agents','busy',{'in':'>'},count=1)
  sample('retained')
  time.sleep(22)
  assert not list(db.scan_iter(match='j:*'))
  sample('expired')
  assert db.execute_command('XGROUP','CREATECONSUMER','in','agents','recent')
  prune=db.register_script(Path(__file__).with_name('prune.lua').read_text())
  deleted=sum(prune(keys=['in'],args=['agents',10000,100]) for _ in range(11))
  assert deleted==1000
  assert {r['name'] for r in db.xinfo_consumers('in','agents')}=={'busy','recent'}
  sample('pruned')
  stream=db.xautoclaim('in','agents','recent',0,'0-0',count=1)[1]
  assert len(stream)==1 and stream[0][1]['id']=='pending'
  assert db.xack('in','agents',stream[0][0])==1
  sample('reclaimed')
 finally:
  if child.poll() is None:child.terminate()
  child.wait()
if __name__=='__main__':
 for rep in range(3):
  with tempfile.TemporaryDirectory() as root:exercise(Path(root),rep)
