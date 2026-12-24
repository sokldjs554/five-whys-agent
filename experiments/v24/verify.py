"""Isolated smoke check. Requires a disposable Redis Unix socket and local Qwen weights."""
import os
import socket
import uuid
import json
from pathlib import Path

assert os.environ['STREAM_URL'].startswith('unix:///tmp/')
os.environ.pop("FIVEWHYS_WORKER_KEY",None)
os.environ['NO_PROXY']='*'
with socket.socket() as sock:
    sock.bind(('127.0.0.1',0))
    os.environ['LOCAL_QWEN_PORT']=str(sock.getsockname()[1])
from backend import hosted as h
from backend.dispatch import Reservation, broker
h.BASE = "http://127.0.0.1:1/"
saved = []
def save(path, payload):
    assert path in ('complete','progress')
    if path == 'complete':
        saved.append(payload['result'])
    return {"ok":True}
h.queue=save

def job(q):
    return dict(id=uuid.uuid4().hex,lease=uuid.uuid4().hex,service='전체 서비스',period='전체 기간',question=q)

from time import perf_counter
import sys
run=sys.argv[1]
plans=json.loads(Path(run+'.plans').read_text())
try:
 for i,p in enumerate(plans):
    if p.get('hold'):
        saved.append(p['hold'])
    else:
        h.process(job(p['query']))
    assert len(saved)==i+1
    r=saved[-1]
    print(run,i+1,r['status'],r.get('modelCalls'),r.get('reason'),r.get('validatedCalls'),flush=True)
    Path(run+'.raw').write_text(json.dumps(saved,ensure_ascii=False))
finally:
 h.shutdown()
