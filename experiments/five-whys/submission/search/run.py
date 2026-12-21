"""Each invocation creates one isolated, pre-warmed Qwen + MCP stack and one synthetic SQLite worker."""
import os, sys, json, time, hashlib, subprocess, traceback
from pathlib import Path
from contextlib import contextmanager
os.umask(0o077)
here=Path(__file__).resolve().parent
base=Path(os.environ.get("BASE",here.parent.parent/'base')).resolve()
level=int(sys.argv[1])
assert level in range(6)
os.environ.update(QWEN_HOME=str(Path(os.environ.get('QWEN_HOME',base/'runner/runtime')).resolve()),LOCAL_QWEN_PORT=os.getenv("MODEL_PORT","19844"),QWEN_SIZE="0.5",FIVEWHYS_LOCAL_ENABLED='1',NO_PROXY='*',PYTHONDONTWRITEBYTECODE='1',EXPERIMENT=str(level),OPENBLAS_NUM_THREADS='1')
os.environ.pop('DESK_EMBEDDING_URL',None)
if level==4:os.environ['DESK_EMBEDDING_URL']='http://127.0.0.1:19842/embeddings'
sys.path[:0]=[str(base/'runner'),str(base/'runner/vendor/fivewhys-agent/src')]
from backend import hosted as h
if 0<level<5:
 from refine import install,stats
 install(level)
plan=here/'plan.json'
assert hashlib.sha256(plan.read_bytes()).hexdigest()=='a9076623b59e4c69ae7ba3bce4dd46696ead6d7c8a203ff80d75af9c84fea6bc'
cases=json.loads(plan.read_text())['cases']
if os.environ.get("EXTRA"):
 more=here/'extra.json'
 assert hashlib.sha256(more.read_bytes()).hexdigest()=='b73f6803decd37a88fbfb735e0cbb92e73781c568fe2b21c1d2f291df3ecdcf4'
 cases=json.loads(more.read_text())
elif os.environ.get("PRIVATE"):cases+=json.load(open(os.environ["PRIVATE"]))
if os.getenv('DEV_ONLY'):cases=[c for c in cases if c['split']=='dev']
child=subprocess.Popen(['node',str(here/'bench.mjs')],cwd=base,stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
def rpc(x):
 child.stdin.write(json.dumps(x)+'\n');child.stdin.flush()
 return json.loads(child.stdout.readline())
def execute(c,rep):
 if 0<level<5:stats.clear()
 rpc(dict(init=True))
 entry=dict(case=c['id'],rep=rep,level=level,split=c['split'],expected=c['expected'])
 start=time.perf_counter()
 r=rpc(dict(question=c['q'],refresh=True))
 if 'job' in r:
  j=r['job'];entry['query']=j['question'];timings={}
  try:result=h.run(j,lambda *_:None,timings)
  except Exception as exc:
   traceback.print_exc();result=dict(status='failed',reason=type(exc).__name__,modelCalls=int('inferenceMs' in timings),steps=[],sources=[],timings=timings)
  entry['raw']=result
  r=rpc(dict(id=j['id'],lease=j['lease'],result=result))
 if 0<level<5:entry["rank"]=dict(stats)
 entry.update(ms=round((time.perf_counter()-start)*1000,3),out=r['out'])
 return entry
try:
 with open(sys.argv[2],'x') as out:
  warm=execute(dict(id='warm',split='warm',expected='G',q='주문 504 원인?'),0)
  print('warm',warm['out']['status'],warm['ms'],flush=True)
  assert warm['out']['modelCalls']==1
  for i in range(1,2 if os.getenv('DEV_ONLY') else 4):
   for c in cases:
    entry=execute(c,i)
    print(json.dumps(entry,ensure_ascii=False),file=out,flush=True)
   print('pass',i,len(cases),flush=True)
finally:
 child.stdin.close();child.wait();h.shutdown()
