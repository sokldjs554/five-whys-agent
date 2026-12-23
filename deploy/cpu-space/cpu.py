"""Stateless replica. Only public scenario selectors cross the network."""
import json
import os
from pathlib import Path
import threading
import time
import uuid

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse

os.environ.pop("FIVEWHYS_WORKER_KEY",None)
os.environ["NO_PROXY"]="*"
from backend import hosted as runner
from backend import dispatch

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
menu = json.loads(Path(__file__).with_name("menu.json").read_text())
lock = threading.Lock()
boot = uuid.uuid4().hex[:12]
recent = []
started = time.monotonic()
results = {}
real_send = runner.send
def local_only(url,*args,**kwargs):
    if not url.startswith(runner.MODEL_ORIGIN+"/"):
        raise RuntimeError("No external calls")
    return real_send(url,*args,**kwargs)
runner.send = local_only

def deliver(path, body):
    if path=="complete":
        results[body["id"]] = body["result"]
    elif path!="progress":
        raise ValueError(path)
    return {"ok":True}
runner.queue = deliver

@app.get("/")
@app.get("/health")
def health():
    ready = bool(runner.server and runner.server.poll() is None and runner.cold.get("engineMs"))
    return JSONResponse({"ready":ready,"boot":boot,"age":round(time.monotonic()-started),
                         "source":os.environ["RENDER_GIT_COMMIT"],"model":runner.MODEL,
                         "protocol":"fw-menu-v1","routes":list(menu)},
                         headers={"Cache-Control":"no-store"})

@app.post("/investigate/{code}")
def investigate(code:str):
    if code not in menu:
        raise HTTPException(404)
    if not lock.acquire(blocking=False):
        raise HTTPException(429,headers={"Retry-After":"3"})
    key=uuid.uuid4().hex
    try:
        now=time.monotonic()
        recent[:]=[x for x in recent if x>now-60]
        if len(recent)>=25:
            raise HTTPException(429,headers={"Retry-After":"15"})
        recent.append(now)
        runner.process(dict(id=key,lease=uuid.uuid4().hex,question=menu[code],
                            service='전체 서비스',period='전체 기간'))
        r=results.pop(key,None)
        if not r or r["status"]=="failed":
            raise HTTPException(503)
        return JSONResponse({"boot":boot,"route":code,"result":r}, headers={"Cache-Control":"no-store"})
    finally:
        results.pop(key,None)
        lock.release()

if __name__ == '__main__':
    import uvicorn
    threading.Thread(target=runner.prepare_engine,daemon=True).start()
    uvicorn.run(app,host=os.environ.get("BIND","127.0.0.1"),port=int(os.environ.get("PORT",7860)),access_log=False)
