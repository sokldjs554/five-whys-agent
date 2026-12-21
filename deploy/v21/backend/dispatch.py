"""Single-slot execution behind the durable Sites lease. No text in Redis or SQLite."""
import asyncio
import hashlib
import json
import os
import re
import tempfile
import time
from functools import lru_cache
from pathlib import Path
import redis
from fivewhys.desk.routes import Desk, Inquiry

HA = Path(__file__).resolve().parents[3] / 'scale/ha'
# Load the tested Lua verbatim. Never import the load generator or start its HTTP API.
def section(file, left, right):
    text = (HA / file).read_text()
    return text.split(left, 1)[1].split(right, 1)[0]

ADMIT = section('gateway.mjs', 'const admit=`', '`')
BEGIN = section('consumer.py', 'begin=db.register_script("""', '""")')
COMMIT = section('gateway.mjs', 'const commit=`', '`')
tmp = tempfile.TemporaryDirectory()
desk = Desk(Path(tmp.name) / 'admission.db')
desk.store.initialize()
desk.wake = asyncio.Event()  # process() consumes each admission synchronously


@lru_cache(maxsize=1)
def broker():
    return redis.Redis.from_url(os.environ["STREAM_URL"], decode_responses=True,
        socket_timeout=1.5, socket_connect_timeout=1, retry_on_timeout=False)


def now():
    return int(time.time() * 1000)


class Reservation:
    def __init__(self, job):
        self.key = hashlib.sha256(job["id"].encode()).hexdigest()[:32]
        self.owner = hashlib.sha256(job["lease"].encode()).hexdigest()[:32]
        self.identity = hashlib.sha256(json.dumps([job[k] for k in ('question','service','period')]).encode()).hexdigest()
        self.stream = 'in:' + self.key
        self.mid = None
        self.local = None
        self.recovery = False
        self.state = 'd1-only'

    def lua(self, script, keys, *args):
        # Independent streams prevent taking a message for another D1 lease.
        return broker().eval(script.replace("'in'", "'" + self.stream + "'"), len(keys), *keys, *args)

    def start(self):
        # Each D1 recovery issues a fresh lease. The FastAPI handler rejects duplicate
        # deliveries within the same lease and never persists the user's question.
        with desk.store.connect() as conn:
            conn.execute("DELETE FROM desk_idempotency WHERE job_id IN (SELECT id FROM desk_jobs WHERE created_at<?)", (time.time()-1800,))
            conn.execute("DELETE FROM desk_jobs WHERE created_at<?", (time.time()-1800,))
        entry = asyncio.run(desk.submit(Inquiry(question=self.identity, engine='local'), idempotency_key=self.owner))
        if entry['status'] != 'queued':
            return False
        row = desk.store.claim()
        if row is None or row['id'] != entry['id']:
            raise RuntimeError('local claim mismatch')
        self.local = row['id']
        try:
            r = broker()
            flag = self.lua(ADMIT, [], self.key,self.identity,self.key,"model",now(),12,25,"",0,"-")[0]
            if flag < 0:
                raise ValueError('payload conflict')
            if not flag:
                # The D1 quota was already enforced. Keep the durable job retryable.
                raise RuntimeError('stream capacity')
            r.expire(self.stream,7200)
            try:
                r.xgroup_create(self.stream, "agents", "0-0")
            except redis.ResponseError as exc:
                if 'BUSYGROUP' not in str(exc):
                    raise
            fresh = r.xreadgroup("agents", self.owner, {self.stream: ">"}, count=1)
            msgs = fresh[0][1] if fresh else r.xautoclaim(self.stream,"agents",self.owner,180000,"0-0",count=1)[1]
            if not msgs:
                raise RuntimeError('active lease')
            mid, item = msgs[0]
            attempt = self.lua(BEGIN,['j:'+self.key],mid,self.owner,now())
            if not attempt or attempt>2 or item.get("job") != self.key:
                raise RuntimeError('stale stream message')
            self.recovery = not fresh
            self.mid = mid
            self.state = "redis-streams"
        except (redis.ConnectionError,redis.TimeoutError):
            # Free Redis is volatile. D1 remains authoritative during an outage.
            self.state = 'd1-fallback'
        return True

    def end(self, status):
        if self.local:
            desk.store.finish(self.local, {"status":status}, "failed" if status=="failed" else None)
        if self.mid:
            mode = 'dead' if status == "failed" else 'done'
            ok = self.lua(COMMIT,[],self.key,self.mid,self.owner,status,now(),mode,'worker_failed')
            if mode=='dead':
                broker().xtrim("dead",maxlen=64,approximate=False)
            return ok == 1
        return True
