# syntax=docker/dockerfile:1
FROM python:3.12-slim-trixie
ENV RENDER_GIT_COMMIT=11d0f807a9275caa420ffc8d9cf57b38a1eeb7eb \
    PYTHONPATH=/app/deploy/v21:/app/src QWEN_SIZE=0.5 OPENBLAS_NUM_THREADS=1 \
    QWEN_HOME=/app/runtime BIND=0.0.0.0 PORT=7860 HOME=/home/agent \
    STREAM_URL=unix:///tmp/local.sock PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends bash curl libgomp1 redis-server ca-certificates && \
    useradd --uid 1000 --create-home agent && mkdir /app && chown agent /app
WORKDIR /app
RUN curl -fsSL --retry 3 "https://codeload.github.com/sokldjs554/five-whys-agent/tar.gz/$RENDER_GIT_COMMIT" -o /tmp/fw.tgz && \
    tar xzf /tmp/fw.tgz --strip-components=1 && bash deploy/v21/build.sh && \
    chmod -R a+rX /app && chown -R agent /app/runtime/prefix
COPY <<'END' /app/cpu.py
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
END
COPY <<'END' /app/menu.json
{
  "gateway": "주문 서비스 게이트웨이 504 장애 원인 조사 · 배포 이력과 로그",
  "pool": "주문 서비스 HikariPool 장애 원인 조사 · 배포 이력과 로그",
  "sql": "주문 서비스 customer_ref slow query 장애 원인 조사 · 배포 이력과 로그",
  "demo0": "주문 서비스 게이트웨이 장애 원인 조사 · 주문 서비스에서 504 오류가 발생한 이유가 뭐야?",
  "demo1": "주문 서비스  장애 원인 조사 · 최근 배포가 주문 서비스 장애에 영향을 미쳤어?",
  "demo2": "주문 서비스  장애 원인 조사 · 이전에도 주문 서비스에 비슷한 장애가 있었어?",
  "demo3": "커넥션 풀 고갈 보고서와 캐시 스탬피드 보고서의 근본 원인을 비교해 줘."
}
END
USER 1000
EXPOSE 7860
CMD ["bash","-ec","redis-server --port 0 --dir /tmp --unixsocket /tmp/local.sock --unixsocketperm 700 --save '' --appendonly no --daemonize yes --pidfile /tmp/redis.pid && exec python cpu.py"]
