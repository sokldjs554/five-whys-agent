"""Real V16 Qwen and MCP. Loopback endpoints only. One shared llama-server and W single-consumer processes."""
import os,sys,json,signal,time,subprocess,multiprocessing as mp,urllib.request,contextlib
from pathlib import Path
root=Path(os.getenv("BASE","../base")).resolve()
sys.path[:0]=[str(root/'runner'),str(root/'runner/vendor/fivewhys-agent/src')]
os.environ.update(QWEN_HOME=str(Path(os.environ.get("QWEN_HOME","../../cold/runtime")).resolve()),QWEN_SIZE="0.5",FIVEWHYS_LOCAL_ENABLED="1",NO_PROXY="*",OPENBLAS_NUM_THREADS="1")
os.environ.pop("FIVEWHYS_WORKER_KEY",None)
from backend import hosted as h
h.SLOTS=int(os.environ['SLOTS'])
h.BASE="http://127.0.0.1:"+os.environ['PORT']+"/api/worker/"
w=int(os.environ['WORKERS'])
out=Path(os.environ['OUT']).resolve()
def event(kind,**kw):
 with (out/"engine.jsonl").open('a') as f:print(json.dumps(dict(t=time.time(),pid=os.getpid(),kind=kind,**kw)),file=f)
def work(num):
 h.server=None
 h.ensure_model=lambda:False
 signal.signal(signal.SIGTERM,signal.SIG_DFL)
 orig=h.send
 def send(url,data,**kw):
  if url.endswith('chat/completions') and (out/'delay').exists():
   try:(out/'delay').unlink()
   except FileNotFoundError:pass
   else:event('delay');time.sleep(3)
  return orig(url,data,**kw)
 h.send=send
 event("worker-ready",num=num)
 while True:
  try:
   if os.getenv('SIGNAL'):
    try:
     with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as ch:
      ch.settimeout(1.5);ch.connect(os.environ["SIGNAL"]);ch.sendall(b'BLPOP work 1\r\n')
      ret=ch.recv(256)
      if ret.startswith(b"*2"):event("redis-dequeue")
    except OSError:time.sleep(.05)
   job=h.queue("claim",dict(boot="lab",slots=min(w,2))).get('job')
   if job:
    event('take',job=job['id'],num=num)
    if (out/'interrupt').exists():
     try:(out/'interrupt').unlink()
     except FileNotFoundError:pass
     else:
      event('terminate-after-claim',job=job['id']);os._exit(17)
    h.process(job)
   elif not os.getenv('SIGNAL'):time.sleep(.05 if not (out/'idle').exists() else .22)
  except Exception as e:event('worker-error',error=str(e)[:110]);time.sleep(.3)
redis=None
if os.getenv("REDIS_BINARY"):
 import socket
 path=str(out/"queue.sock")
 os.environ["SIGNAL"]=path
 redis=subprocess.Popen([os.environ["REDIS_BINARY"],"--port","0","--unixsocket",path,"--unixsocketperm","700","--save","","--appendonly","no","--dir",str(out)])
 for i in range(100):
  if Path(path).exists():break
  time.sleep(.05)
 else:raise RuntimeError("Redis unavailable")
if os.getenv("NO_PREFIX"):h.PREFIX_DIR=out/"absent"
node=subprocess.Popen(['node','queue.mjs'])
children={};quit=False
def stop(*_):
 global quit
 quit=True
signal.signal(signal.SIGTERM,stop)
try:
 start=time.perf_counter()
 h.ensure_model()
 event('initialized',seconds=time.perf_counter()-start,slots=h.SLOTS,workers=w,prefix=h.prefix_enabled)
 while not quit:
  if node.poll()!=None:raise RuntimeError('queue died')
  for i in range(w):
   if i not in children or not children[i].is_alive():
    if i in children:event('restart',num=i)
    p=mp.get_context('fork').Process(target=work,args=(i,));p.start();children[i]=p
  (out/'ready').touch(exist_ok=True)
  time.sleep(.15)
finally:
 for p in children.values():p.terminate();p.join(3)
 node.terminate();node.wait();h.shutdown()
 if redis:redis.terminate();redis.wait()
