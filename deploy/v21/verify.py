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

item=job("test")
a=Reservation(item)
assert a.start() and a.mid and not Reservation(item).start()
broker().xclaim(a.stream,"agents",a.owner,0,[a.mid],idle=245000)
b=Reservation(dict(item,lease=uuid.uuid4().hex))
assert b.start() and b.recovery and b.mid==a.mid
assert not a.end("answered") and b.end("answered")
assert broker().hget("j:"+b.key,"commits")=="1"
poison = Reservation(job("failed"))
assert poison.start() and poison.end("failed") and broker().xlen('dead')==1
print("Recovery, ownership, duplicate and DLQ checks passed",flush=True)
try:
    for i, line in enumerate((Path(__file__).resolve().parents[2]/"docs/desk/evidence-validation/candidate.jsonl").read_text().splitlines()):
        ref=json.loads(line)
        q=ref["question"]
        item=job(q)
        item["review"]= i==0
        h.process(item)
        assert len(saved)==i+1
        r=saved[-1]
        print(json.dumps([i,r["status"],r["reason"],r["modelCalls"],r["timings"].get("dispatch"),r.get("selfCheck"),r.get("validatedCalls"),[s['key'] for s in r["sources"]]],ensure_ascii=False),flush=True)
        assert r["timings"]["dispatch"]=="redis-streams"
        assert r["status"]==ref["result"]["status"]
        assert [s["key"] for s in r["sources"]]==[s["key"] for s in ref["result"]["sources"]]
        if r["status"]=="answered":
            assert r["graph"]=="langgraph+mcp-memory" and r["validatedCalls"]>=2
            assert r["modelCalls"]==1+int(i==0)
            if i==0:
                assert r["selfCheck"]["scope"]=="first_cited_draft_claim"
                assert 1<=r["selfCheck"]["score"]<=5 and r["evidenceMetrics"]["evidence_precision"]==1
        h.process(item)
        assert len(saved)==i+1
finally:
    h.shutdown()
