#!/bin/bash
# Only the loopback harness can positively observe its child processes exiting.
set -eu
cd "$(dirname "$0")"
export RUNPY="${RUNPY:-$PWD/../runner-env/bin/python}" QWEN_HOME="${QWEN_HOME:-$PWD/../base/runner/runtime}" BASE="${BASE:-$PWD/../base}"
export PORT=19740
tmp=$(mktemp -d "$PWD/../wide-XXXXXXXX")
cp engine.py queue.mjs load.py config.json "$tmp/"
cd "$tmp"
python3 - <<'PY'
from pathlib import Path
def change(path,a,b):
 p=Path(path)
 s=p.read_text()
 assert s.count(a)==1,a
 p.write_text(s.replace(a,b))
change('engine.py','dict(boot="lab",slots=', 'dict(boot="lab",consumer=os.getpid(),slots=')
change('engine.py',"    if i in children:event('restart',num=i)", """    if i in children:
     pid=children[i].pid
     event('restart',num=i)
     try:
      result=h.send(h.BASE.split('/api/')[0]+'/fallen',{'consumer':pid},timeout=1)
      event('release',**result)
     except Exception as error:event('fallback',error=type(error).__name__)""")
change('queue.mjs','function reset(){','const owners=new Map();\nfunction reset(){\n owners.clear();')
change('queue.mjs',' if(u==="/lose")',""" if(u==="/fallen"){
   const {consumer}=JSON.parse(body), lease=owners.get(consumer);
   if(!lease)return ret({changed:0});
   owners.delete(consumer);
   const {id,token}=lease;
   const {changes}=db.prepare("UPDATE jobs SET status='queued',claimed=NULL,lease=NULL,progress=NULL WHERE id=? AND lease=? AND status='running' AND attempts<2").run(id,token);
   if(!changes)return ret({changed:0});
   // Ensure the obsolete lease cannot commit even before another consumer claims the job.
   const stale=await worker.fetch(new Request("http://localhost/api/worker/complete",{
     method:'POST',headers:{"Content-Type":"application/json","X-Worker-Key":"loopback"},
     body:JSON.stringify({id,lease:token,result:{status:"failed",reason:"obsolete"}})
   }),env,{waitUntil(){}});
   return ret({changed:changes,job:id,staleStatus:stale.status});
 }
 if(u==="/lose")""")
change('queue.mjs'," if(u.endsWith('/claim')&&out.job)claims", """ if(u.endsWith('/claim')&&out.job)owners.set(JSON.parse(body).consumer,{id:out.job.id,token:out.job.lease});
 if(u.endsWith('/claim')&&out.job)claims""")
change('load.py',"  job=ans.json()['id']","""  job=ans.json()['id']
  if tag.startswith('retry-'):
   repeat=u.client.post('/api/investigate',json=b,headers=headers,timeout=15,name='exact retry')
   ok=repeat.status_code==200 and repeat.json().get('duplicate') and repeat.json().get('id')==job
   diff=u.client.post('/api/investigate',json={**b,'question':q+' 변경'},headers=headers,timeout=15,name='conflict')
   append('retry.jsonl',dict(case=tag,job=job,retried=repeat.status_code,same=ok,conflict=diff.status_code))
   assert ok and diff.status_code==400""")
change('load.py',' audit=ctl("rows")',""" audit=ctl("rows")
 if inject=='lose':
  for _ in range(100):
   if audit['reack']:break
   gevent.sleep(.1)
   audit=ctl('rows')""")
change('load.py'," elif mode=='cold':",""" elif mode=='fenced':
  for i in range(3):
   run("crash-"+str(i),5,inject='interrupt')
   run("normal-"+str(i),2)
  for i in range(3):
   run("retry-"+str(i),5,inject='lose')
 elif mode=='cold':""")
PY
taskset -c 0-3 ../tools/bin/python load.py C fenced ../runs/fenced
