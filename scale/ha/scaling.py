"""Repeat real probe failures, application scaling and CPU HPA in ephemeral Kind."""
from test import *
exec(Path("ha/faults.py").read_text().split("state('before')")[0])
spare()
state('initial')
for rep in range(3):
 p=pick('worker')
 def current():return read('pod',p)
 def restarts():return current()['status']['containerStatuses'][0]['restartCount']
 before=restarts()
 t=clock()
 k('exec',p,'--','touch','/tmp/fail-ready')
 wait(lambda:not ready(current()))
 assert restarts()==before
 event('unready',rep=rep,pod=p,elapsed=seconds(t))
 k('exec',p,'--','rm','-f','/tmp/fail-ready')
 wait(lambda:ready(current()))
 event('readmitted',rep=rep,pod=p,elapsed=seconds(t))
 t=clock()
 k('exec',p,'--','touch','/tmp/fail-live')
 wait(lambda:restarts()>before and ready(current()),150)
 event('live-restart',rep=rep,pod=p,elapsed=seconds(t),restarts=restarts())
for rep in range(3):
 for n in ([1,2,4] if rep!=1 else [4,2,1]):
  k('scale','deploy/worker','--replicas='+str(n))
  k('rollout','status','deploy/worker','--timeout=120s',timeout=135)
  wait(lambda:len(pods('worker'))==n and full('worker',n))
  # Deployment readiness excludes terminating pods. XREADGROUP does not.
  wait(lambda:len(read("pods","-l","app=worker")["items"])==n and full('worker',n))
  state(f'n{n}-{rep}')
  cli(wait(healthy),'del','rate')
  batch(f'cold-n{n}-{rep}',4)
  batch(f'scale-n{n}-{rep}',16)
for rep in range(3):
 spare()
 cli(wait(healthy),'del','rate')
 event('auto-start',rep=rep)
 autoscale()
 event('auto-complete',rep=rep)
state('final')
