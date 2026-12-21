"""Reproduce failure of the whole worker that hosted the elected broker, without relying on agent placement."""
from test import *
exec(Path('ha/faults.py').read_text().split("state('before')")[0])
spare();state('initial');topology()
batch('before',4)
begin=clock()
def feed():
 for i in range(330):
  if stop.wait(max(0,begin+2*i-clock())):break
  if sum(not f.done() for f in pending)>=18 or sum(f.done() and not f.result() for f in pending)>=5:
   aborted.append('outstanding/errors');stop.set();return
  pending.append(pool.submit(request,i,'background'))
background=threading.Thread(target=feed,daemon=True);background.start()
threading.Thread(target=monitor,daemon=True).start()
try:
 for rep in range(3):
  spare()
  assert not aborted
  old=wait(healthy)
  n=node(read('pod',old))
  assert n in ['proof-worker','proof-worker2','proof-worker3']
  # Ensure the old primary is holding at least one pending stream entry.
  x,p=claim()
  assert int(cli(old,'xpending','in','agents').splitlines()[0])>0
  ownerNode=node(read('pod',p))
  t=clock()
  event('leader-node-stop',rep=rep,node=n,old=old,job=x['id'])
  try:
   sp.check_call(['docker','stop','--timeout','1',n],timeout=35)
   # If the agent lives elsewhere, node loss alone does not guarantee a lost owner.
   if ownerNode!=n:
    event('extra-owner-loss',rep=rep,ownerNode=ownerNode,pod=p)
    k('delete','pod',p,'--force','--grace-period=0','--wait=false')
   def promoted():
    for q in pods('broker'):
     candidate=podname(q)
     if candidate!=old and node(q)!=n and 'role:master' in cli(candidate,'info','replication'):
      return candidate
   new=wait(promoted,55,.6)
   event('leader-new',rep=rep,master=new,elapsed=seconds(t),present=cli(new,'exists','j:'+x['id']))
   result(x)
   event('leader-reclaimed',rep=rep,elapsed=seconds(t),ownerNode=ownerNode)
   wait(lambda:not nodeUp(n),85,2)
   state('unavailable')
  finally:sp.check_call(['docker','start',n],timeout=60)
  wait(lambda:nodeUp(n),150)
  spare()
  topology()
  assert healthy()==new
  event('leader-recovered',rep=rep,elapsed=seconds(t))
  batch('restored'+str(rep),4)
  time.sleep(10)
finally:stop.set();background.join();pool.shutdown()
assert pending and all(f.result() for f in pending) and not aborted
state('final')
event('done',master=wait(healthy))
