"""Fresh isolated BM25 stores. The service and clock are supplied by incident metadata."""
import json,random
from datetime import datetime, timedelta, timezone
from fivewhys.store.db import LogStore
from fivewhys.models import DeployEvent,LogRecord
from ranking import rank_events,Scope
for service,at,symptom in [('catalog','2026-01-02T00:00:00+09:00','stale index'),('billing','2026-10-04T18:02:00+00:00','deadline exceeded'),('tracking','2025-08-15T23:59:00-04:00','lost connection')]:
 for seed in range(3):
    other='audit'
    start=datetime.fromisoformat(at)
    window=Scope(service,start-timedelta(minutes=40),start,start+timedelta(minutes=8))
    db=LogStore(':memory:')
    rng=random.Random(seed)
    changes=[DeployEvent(start+timedelta(minutes=n),s,k,str(n)) for s,k,n in [(other,'deploy',-1),(service,'deploy',-90),(service,'deploy',+1),(service,'config',-2),(service,'deploy',-3)]]
    rng.shuffle(changes)
    db.add_deploys(changes)
    logs=[LogRecord((start+timedelta(minutes=n)).astimezone(timezone.utc),s,l,'handler',msg) for s,n,l,msg in [
       (other,4,'ERROR',symptom),(service,-1,'ERROR',symptom),(service,8,'FATAL',symptom),
       (service,2,'INFO',symptom),(service,3,'ERROR','unrelated fault'),(service,5,'ERROR',symptom+' for client')]]
    rng.shuffle(logs)
    db.add_logs(logs)
    rows=db.search_logs(symptom)
    def matches(row):
        return row['service']==window.service and row['level'] in ('ERROR','FATAL') and symptom in row['message']
    filtered=rank_events(rows,window,changes=False,matches=matches)
    deploy=rank_events(db.list_deploys(),window,changes=True,matches=None)
    assert len(deploy)==len(filtered)==1 and deploy[0]['description']=='-3' and filtered[0]['message'].endswith('for client')
    assert not rank_events([r for r in rows if r!=filtered[0]],window,changes=False,matches=matches)
    assert not rank_events([r for r in db.list_deploys() if r!=deploy[0]],window,changes=True,matches=None)
    print(json.dumps(dict(seed=seed,scope=service,start=at,deploy=deploy,observed=filtered,withoutLog=[],withoutDeployment=[])))
