"""Drain all five application roles on one actual worker. No operations outside kind-proof."""
from test import *
exec(Path("ha/faults.py").read_text().split("state('before')")[0])
def quorum():
 for a in ['broker','sentinel']:
  if not full(a,3):return False
 p=healthy()
 return p and 'OK' in cli('sentinel-0','sentinel','ckquorum','fw')
def restored():
 return quorum() and len({node(x) for x in pods('broker')})==3
state('initial')
batch('before',4)
begin=clock()
threading.Thread(target=monitor,daemon=True).start()
def schedule():
 for i in range(180):
  if stop.wait(max(0,begin+3*i-clock())):break
  if sum(not f.done() for f in pending)>=12 or sum(f.done() and not f.result() for f in pending)>=5:
   aborted.append('outstanding/errors');stop.set();return
  pending.append(pool.submit(request,i,'background'))
background=threading.Thread(target=schedule,daemon=True);background.start()
try:
 for rep in range(3):
  spare()
  wait(restored)
  primaryNode=node(read('pod',primary()))
  candidates=[node(p) for p in pods('worker') if node(p)!=primaryNode]
  # A rolling restart rebalances preferred (not mandatory) anti-affinity.
  if not candidates:
   k('rollout','restart','deploy/worker')
   k('rollout','status','deploy/worker','--timeout=90s')
   candidates=[node(p) for p in pods('worker') if node(p)!=primaryNode]
  n=candidates[0]
  assert n in ['proof-worker','proof-worker2','proof-worker3'] and not aborted
  def local(app):return [p for p in pods(app) if p.get('spec',{}).get('nodeName')==n]
  old=podname(local('broker')[0])
  pvc='store-'+old
  uid=read('pvc',pvc)['metadata']['uid']
  t=clock()
  event('drain-start',rep=rep,node=n,primaryNode=primaryNode,broker=old)
  try:
   k('drain',n,'--ignore-daemonsets','--pod-selector=app in (worker,api,model,broker,sentinel)','--timeout=125s',timeout=135)
   wait(lambda:all(full(a,2) and not local(a) for a in ('model','worker','api')))
   assert not local('broker') and not local('sentinel')
   event('evacuated',rep=rep,elapsed=seconds(t))
   state('evacuated')
   batch('while-drained'+str(rep),6)
  finally:k('uncordon',n)
  wait(restored,180)
  assert read('pvc',pvc)['metadata']['uid']==uid
  assert 'master_link_status:up' in cli(old,'info','replication')
  assert 'aof_enabled:1' in cli(old,'info','persistence')
  event('pvc-restored',node=n,rep=rep,elapsed=seconds(t),broker=old,samePVC=True)
  state('restored')
  batch('after-drain'+str(rep),4)
finally:
 stop.set();background.join();pool.shutdown()
assert pending and all(f.result() for f in pending) and not aborted
poison()
assert call('stats')[1]==dict(active=0,dead=1)
event('done',master=wait(healthy))
