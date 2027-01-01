"""Check the selected GitHub Actions log lines using the Python standard library."""
from pathlib import Path
from datetime import datetime
import json

jobs=json.loads(Path(__file__).with_name('actions.json').read_text())
assert len(jobs)==5
for ident,logs in jobs.items():
    def match(word):
        return next(s for s in logs if word in s)
    def ts(word):
        return datetime.fromisoformat(match(word)[:26])
    if ident=='164537007552':
        assert 'local-path-provisioner' in match('NotFound')
        assert not any('elapsedMs' in s for s in logs)
        print(ident,'storage deployment missing before application creation')
        continue
    a,b=[json.loads(s.split(' ',1)[1]) for s in logs if 'elapsedMs' in s]
    assert a['boot']!=b['boot'] and a['citations']==b['citations']
    assert len(a['citations'])==3 and {'log:1913','change:2'}.issubset(a['citations'])
    for r in (a,b):
        assert r['source']=='11d0f807a9275caa420ffc8d9cf57b38a1eeb7eb'
        assert r['model']=='qwen2.5-0.5b-instruct' and r['calls']==1 and r['checked']==3
        assert r['status']=='answered' and r['dispatch']=='redis-streams'
    assert 'Running' in match('2/2') and 'Bound' in match('persistentvolumeclaim/fw-lab-assets')
    match('asset-cache verified')
    sec=(ts('"fw-lab" successfully rolled out')-ts('deployment.apps/fw-lab created')).total_seconds()
    assert sec>0
    print(ident,round(sec,2),a['elapsedMs'],b['elapsedMs'],match('readyAfterSeconds=').split('=')[-1],match('verifiedAfterSeconds=').split('=')[-1])
