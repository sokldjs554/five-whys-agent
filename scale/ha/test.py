from urllib.request import Request,urlopen
from urllib.error import HTTPError
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json,os,uuid,time,subprocess as sp,threading,statistics,sys
assert sp.check_output(['kubectl','config','current-context']).strip()==b'kind-proof'
start=time.monotonic()
clock=time.monotonic
def event(name,**d):
 x=dict(event=name,t=round(clock()-start,3),**d)
 with open('proof/events.jsonl','a') as f:print(json.dumps(x),file=f)
 if name!='request':print(x)
def k(*args,timeout=100):
 return sp.check_output(['kubectl','-n','fw-proof',*args],text=True,timeout=timeout).strip()
def read(*args):return json.loads(k('get',*args,'-o','json'))
def pods(app):return [p for p in read('pods','-l','app='+app)['items'] if not p['metadata'].get('deletionTimestamp')]
def ready(p):return any(x['type']=='Ready' and x['status']=='True' for x in p['status'].get('conditions',[]))
def wait(f,secs=140,step=1):
 end=clock()+secs
 while clock()<end:
  try:
   x=f()
   if x:return x
  except (OSError,sp.CalledProcessError,KeyError,IndexError):pass
  time.sleep(step)
 raise TimeoutError(f)
def cli(name,*args):
 return k('exec',name,'--','sh','-c','export REDISCLI_AUTH="$LAB_KEY"; exec redis-cli --raw -p '+('26379' if name.startswith('sentinel') else '6379')+' "$@"','sh',*map(str,args),timeout=8)
def broker_address(p):
 return read('svc','target-'+p.split('-')[-1])['spec']['clusterIP']
def primary():
 ip=cli('sentinel-0','sentinel','get-master-addr-by-name','fw').splitlines()[0]
 return next((p['metadata']['name'] for p in pods('broker') if broker_address(p['metadata']['name'])==ip),None)
def healthy():
 p=primary()
 return p if p and 'connected_slaves:2' in cli(p,'info','replication') else None
def call(path,b=None):
 req=Request('http://127.0.0.1:19090/'+path,data=json.dumps(b).encode() if b else None,headers={'x-lab':os.environ['LAB_KEY']})
 try:
  with urlopen(req,timeout=7) as r:return r.status,json.load(r)
 except HTTPError as e:return e.code,{}
 except OSError:return 0,{}
def job(i,kind='model'):
 return dict(id=uuid.uuid4().hex,client=uuid.uuid4().hex,type=kind,q=i%2)
def request(i,tag,kind='model',j=None,admitted=False):
 j=j or job(i,kind);t=clock();codes=[];x={}
 while clock()-t<100:
  s,x=call('result',dict(id=j['id'],wait=2500)) if admitted else call('submit',j)
  codes.append(s)
  if not admitted:
   if s in [200,202]:admitted=True;continue
   if s==429:break
  elif s==200:break
  if s!=202:time.sleep(.35)
 refs=x.get('refs') or [];body=' '.join(a['text'] for a in x.get('points',[]))
 ok=x.get('commits')==1 and (x.get('echo')==j['id'] if kind=='infra' else x.get('status')=='answered' and x.get('calls')==1 and x.get('tokens',0)>0 and (('504' in body and 'change:2' in refs and any(r.startswith('log:') for r in refs)) if not j['q'] else '공통점' in body and '차이점' in body and {r.split(':')[1] for r in refs}=={'2025-11-14-db-connection-pool','2025-01-17-cache-stampede'}))
 event('request',tag=tag,kind=kind,id=j['id'],q=j['q'],ok=ok,admitted=admitted,codes=codes,wall=round(clock()-t,3),**{k:v for k,v in x.items() if k in ('commits','attempts','worker','queue','tokens','status','refs','model','calls')})
 return ok
def batch(tag,n=6):
 t=clock()
 with ThreadPoolExecutor(4) as ex:out=list(ex.map(lambda i:request(i,tag),range(n)))
 event('batch',tag=tag,done=sum(out),n=n,tps=round(sum(out)/(clock()-t),3))
 assert all(out)
if __name__=='__main__':
 event('healthy',master=wait(healthy),quorum=cli('sentinel-0','sentinel','ckquorum','fw'))
 batch('before')
 if Path('ha/faults.py').is_file():exec(Path('ha/faults.py').read_text())
