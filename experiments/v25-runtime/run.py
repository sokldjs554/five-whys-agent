"""Time real hosted.process calls. Localhost and Unix socket only."""
import json
import os
from pathlib import Path
import socket
import sys
from time import perf_counter
import uuid

assert os.environ["STREAM_URL"].startswith("unix:///tmp/")
os.environ.pop("FIVEWHYS_WORKER_KEY", None)
os.environ["NO_PROXY"] = "*"
with socket.socket() as sock:
    sock.bind(("127.0.0.1", 0))
    os.environ["LOCAL_QWEN_PORT"] = str(sock.getsockname()[1])

from backend import hosted as h

mode, data, rep = sys.argv[1:]
plans = json.loads(Path(f"{data}-v25.plans").read_text())
assert (mode == "reuse") == hasattr(h, "menu_cache")
saved, records = [], []
http_calls = 0
real_send = h.send


def send(url, *args, **kwargs):
    global http_calls
    assert url.startswith(h.MODEL_ORIGIN + "/")
    if url.endswith("/chat/completions"):
        http_calls += 1
    return real_send(url, *args, **kwargs)


def save(path, payload):
    assert path in ("progress", "complete")
    if path == "complete":
        saved.append(payload["result"])
    return {"ok": True}


h.send, h.queue = send, save
try:
    for i, p in enumerate(plans, 1):
        before = http_calls
        started = perf_counter()
        if p.get("hold"):
            saved.append(p["hold"])
        else:
            h.process(dict(id=uuid.uuid4().hex, lease=uuid.uuid4().hex,
                           service="전체 서비스", period="전체 기간", question=p["query"]))
        ms = round((perf_counter()-started)*1000, 3)
        assert len(saved) == i
        row = saved[-1]
        assert row["status"] != "failed", (i, row.get("reason"))
        assert row["modelCalls"] == http_calls-before
        t = row.get("timings", {})
        hit = bool(t.get("planHit"))
        if hit:
            assert row["modelCalls"] == 0 and row["validatedCalls"] and t["searchMs"] > 0
            assert row["steps"][0]["data"]["model_usage"]["replayed"]
        records.append(dict(mode=mode, dataset=data, repeat=int(rep), item=i, ms=ms,
                            scope=bool(p.get("hold")), calls=http_calls-before, hit=hit,
                            search=t.get("searchMs"), infer=t.get("inferenceMs"),
                            tools=row.get("validatedCalls", 0), dispatch=t.get("dispatch")))
finally:
    h.shutdown()
Path(f"{data}-v25.raw").write_text(json.dumps(saved, ensure_ascii=False))
with Path("trials.jsonl").open("a") as out:
    for record in records:
        print(json.dumps(record), file=out)
print(mode, data, rep, http_calls, sum(r["hit"] for r in records), flush=True)
