import os,secrets,subprocess,sys,time,json
from pathlib import Path
from urllib.request import urlopen,Request
from urllib.error import HTTPError
here=Path(__file__).resolve().parent
base=Path(os.environ['BASE']).resolve()
home=Path(os.environ['QWEN_HOME']).resolve()
api='http://127.0.0.1:19950'
model='http://127.0.0.1:19951'
key=secrets.token_hex(32)
env=dict(os.environ,NO_PROXY='*',PYTHONDONTWRITEBYTECODE='1',QWEN_SIZE='0.5',FIVEWHYS_LOCAL_ENABLED='1',OPENBLAS_NUM_THREADS='1')
env.pop('FIVEWHYS_WORKER_KEY',None)
procs=[]
def launch(cmd,port,**kw):
    child=subprocess.Popen(cmd,env=dict(env,PORT=str(port),**kw),stdout=subprocess.DEVNULL)
    procs.append(child)
    return child
def ready(url):
    for _ in range(120):
        try:
            with urlopen(url,timeout=2) as res:
                if res.status==200:return True
        except OSError:pass
        time.sleep(.25)
    raise TimeoutError(url)
def request(path,body=None):
    req=Request(api+'/api/'+path,data=json.dumps(body).encode() if body else None,headers={'X-Worker-Key':key,'Content-Type':'application/json'})
    with urlopen(req,timeout=5) as r:return json.load(r)
def investigate():
    run=request('investigate',dict(question='주문 504 원인?',service='주문 서비스',period='전체 기간',refresh=True,engine='local'))
    for _ in range(150):
        result=request('run/'+run['id'])
        if result['status'] in ('held','failed','answered'):break
        time.sleep(.25)
    assert result['status']=='answered' and result['modelCalls']==1 and any('504' in x['raw'] for x in result['sources'])
    print(json.dumps(dict(status=result['status'],calls=result['modelCalls'],release=result['release'],sources=len(result['sources']))),flush=True)
try:
    launch([home/'llama-b7757/llama-server','-m',home/'weights.gguf','--host','127.0.0.1','--port','19951','-a','qwen2.5-0.5b-instruct','-t','1','-c','3072','-np','2','--no-webui','--no-repack','--no-warmup'],19951)
    launch(['node',here/'api.mjs'],19950,FIVEWHYS_WORKER_KEY=key,SCHEMA=str(base/'drizzle'))
    ready(model+'/health');ready(api+'/health')
    try:urlopen(api+'/api/worker/claim')
    except HTTPError as e:assert e.code==403
    else:raise AssertionError('missing auth')
    for i in range(2):
        worker=launch([sys.executable,here/'worker.py'],19952,FIVEWHYS_WORKER_KEY=key,LAB_API=api,LAB_MODEL=model,PYTHONPATH=str(base/'runner')+':'+str(base/'runner/vendor/fivewhys-agent/src'))
        ready('http://127.0.0.1:19952/ready')
        investigate()
        worker.terminate();worker.wait(8)
finally:
    for p in procs:
        if p.poll() is None:p.terminate();p.wait(10)
