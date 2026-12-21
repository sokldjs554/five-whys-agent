"""Recovery contracts against a new, real Redis process for every test.

Run ``npm ci --prefix scale/ha`` and install pytest and redis first. A Redis
6.2+ executable is resolved from REDIS_SERVER, PATH, or redislite's bundled
server. No test connects to an externally managed Redis database.
"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from importlib import util
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
from threading import Event
import time
import types
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import uuid
from unittest.mock import Mock

import pytest

redis = pytest.importorskip("redis", reason="Redis recovery tests require the redis Python package")
ROOT = Path(__file__).resolve().parents[1]
CONSUMER = ROOT / "scale/ha/consumer.py"
GATEWAY = ROOT / "scale/ha/gateway.mjs"


def _port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _eventually(check, *, timeout=5, message="condition did not become true"):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = check()
        if value:
            return value
        time.sleep(.01)
    pytest.fail(message)


def _stop(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=4)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=4)


def _redis_binary():
    configured = os.environ.get("REDIS_SERVER")
    if configured:
        binary = shutil.which(configured)
        if not binary:
            pytest.fail(f"REDIS_SERVER is not an executable: {configured}")
        return binary
    binary = shutil.which("redis-server")
    if binary:
        return binary
    spec = util.find_spec("redislite")
    if spec and spec.origin:
        bundled = Path(spec.origin).parent / "bin/redis-server"
        if bundled.is_file() and os.access(bundled, os.X_OK):
            return str(bundled)
    pytest.skip("A real Redis 6.2+ server is required; install redis-server or set REDIS_SERVER")


class RedisProcess:
    def __init__(self, directory):
        self.binary = _redis_binary()
        self.directory = directory
        self.port = _port()
        self.password = uuid.uuid4().hex
        self.process = None
        self.log = (directory / "redis.log").open("a")
        self.db = redis.Redis(host="127.0.0.1", port=self.port, password=self.password,
                              decode_responses=True, socket_connect_timeout=.2, socket_timeout=.5)

    def start(self):
        self.process = subprocess.Popen([
            self.binary, "--bind", "127.0.0.1", "--port", str(self.port),
            "--requirepass", self.password, "--dir", str(self.directory),
            "--save", "", "--appendonly", "no", "--daemonize", "no",
            "--loglevel", "warning",
        ], stdout=self.log, stderr=subprocess.STDOUT)

        def ready():
            if self.process.poll() is not None:
                pytest.fail((self.directory / "redis.log").read_text())
            try:
                return self.db.ping()
            except redis.RedisError:
                return False

        _eventually(ready, message="isolated Redis server did not start")
        number = tuple(map(int, self.db.info("server")["redis_version"].split(".")[:2]))
        if number < (6, 2):
            pytest.skip("XAUTOCLAIM requires Redis 6.2 or newer")

    def stop(self, *, save=False):
        if self.process and self.process.poll() is None:
            if save:
                self.db.save()
            _stop(self.process)
        self.db.connection_pool.disconnect()

    def close(self):
        self.stop()
        self.db.close()
        self.log.close()


@pytest.fixture
def broker(tmp_path):
    directory = tmp_path / "redis"
    directory.mkdir()
    server = RedisProcess(directory)
    try:
        server.start()
        yield server
    finally:
        server.close()


class Gateway:
    def __init__(self, broker, port):
        self.broker = broker
        self.url = f"http://127.0.0.1:{port}"
        self.env = {**os.environ, "LAB_KEY": broker.password, "REDIS_HOST": "127.0.0.1",
                    "REDIS_PORT": str(broker.port), "PORT": str(port), "BIND": "127.0.0.1",
                    "CAP": "256", "RATE": "10000"}
        self.env.pop("REDIS_SENTINELS", None)

    def request(self, path, data=None, timeout=3):
        body = None if data is None else json.dumps(data).encode()
        request = Request(self.url + path, data=body,
                          headers={"Content-Type": "application/json", "X-Lab": self.broker.password})
        try:
            with urlopen(request, timeout=timeout) as response:
                return response.status, json.load(response)
        except HTTPError as response:
            return response.code, json.load(response)

    def submit(self, *, job=None, kind="infra", client="client", q=0):
        job = job or uuid.uuid4().hex
        code, response = self.request("/submit", {"id": job, "client": client, "q": q, "type": kind})
        return job, code, response

    def finish(self, job, mid, worker, result=None):
        result = result if result is not None else {"status": "ack", "echo": job}
        return self.request("/finish", {"id": job, "mid": mid, "worker": worker, "result": result})


@pytest.fixture
def gateway(broker, tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is required to run the real Redis gateway")
    if not (GATEWAY.parent / "node_modules/ioredis/package.json").is_file():
        pytest.skip("Install gateway dependencies with npm ci --prefix scale/ha")
    server = Gateway(broker, _port())
    with (tmp_path / "gateway.log").open("w") as log:
        process = subprocess.Popen([node, str(GATEWAY)], cwd=ROOT, env=server.env,
                                   stdout=log, stderr=subprocess.STDOUT)
        try:
            def ready():
                if process.poll() is not None:
                    pytest.fail((tmp_path / "gateway.log").read_text())
                try:
                    return server.request("/ready")[0] == 200
                except (OSError, URLError):
                    return False
            _eventually(ready, timeout=8, message="gateway did not become ready")
            yield server
        finally:
            _stop(process)


def _worker_environment(gateway, base):
    environment = {**gateway.env, "BASE": str(base), "LAB_API": gateway.url,
                   "LAB_MODEL": "http://127.0.0.1:1", "LEASE_MS": "40"}
    environment.pop("PORT", None)
    environment.pop("REDIS_SENTINELS", None)
    return environment


@pytest.fixture
def worker_factory(gateway, tmp_path, monkeypatch):
    workers = []
    monkeypatch.syspath_prepend(str(tmp_path))

    def make(name="worker-a"):
        for key, value in _worker_environment(gateway, tmp_path).items():
            if key in {"BASE", "LAB_API", "LAB_MODEL", "LAB_KEY", "REDIS_HOST", "REDIS_PORT", "LEASE_MS", "BIND"}:
                monkeypatch.setenv(key, value)
        monkeypatch.delenv("PORT", raising=False)
        monkeypatch.delenv("REDIS_SENTINELS", raising=False)
        backend, hosted = types.ModuleType("backend"), types.ModuleType("backend.hosted")
        hosted.run = Mock(side_effect=AssertionError("unexpected model execution"))

        def send(url, data, timeout=15, headers=None):
            request = Request(url, data=json.dumps(data).encode(),
                              headers={"Content-Type": "application/json", **(headers or {})})
            with urlopen(request, timeout=timeout) as response:
                return json.load(response)

        hosted.send = send
        backend.hosted = hosted
        monkeypatch.setitem(sys.modules, "backend", backend)
        monkeypatch.setitem(sys.modules, "backend.hosted", hosted)
        spec = util.spec_from_file_location("recovery_consumer_" + uuid.uuid4().hex, CONSUMER)
        worker = util.module_from_spec(spec)
        spec.loader.exec_module(worker)
        worker.name = name
        workers.append(worker)
        return worker

    yield make
    for worker in workers:
        worker.db.close()


def _read(db, worker):
    rows = db.xreadgroup("agents", worker.name, {"in": ">"}, count=1)
    assert len(rows) == 1 and len(rows[0][1]) == 1
    return rows[0][1][0]


def _begin(worker, mid, job):
    return worker.begin(keys=["j:" + job], args=[mid, worker.name, int(time.time() * 1000)])


def _reclaim(db, worker, mid):
    owner = db.xpending_range("in", "agents", mid, mid, 1)[0]["consumer"]
    db.xclaim("in", "agents", owner, 0, [mid], idle=100)
    response = db.xautoclaim("in", "agents", worker.name, 40, "0-0", count=10)
    return dict(response[1])[mid]


def _expire(db, job):
    assert db.pexpire("j:" + job, 1)
    _eventually(lambda: not db.exists("j:" + job), message="job metadata did not expire")


def _commit_script(db):
    # Execute the production Lua directly to cover expiry between API read and EVAL.
    match = re.search(r"const commit=`(.*?)`", GATEWAY.read_text(), re.S)
    assert match
    return db.register_script(match.group(1))


@contextmanager
def _worker_loop(gateway, directory, *, lease=40):
    backend = directory / "runner/backend"
    backend.mkdir(parents=True)
    (backend / "__init__.py").write_text("")
    (backend / "hosted.py").write_text('''import json
from urllib.request import Request, urlopen
def send(url, data, timeout=15, headers=None):
    request = Request(url, data=json.dumps(data).encode(), headers={'Content-Type':'application/json', **(headers or {})})
    with urlopen(request, timeout=timeout) as response:
        return json.load(response)
def run(*args, **kwargs):
    raise AssertionError('infra work must not invoke a model')
''')
    environment = _worker_environment(gateway, directory)
    environment["LEASE_MS"] = str(lease)
    log_path = directory / "worker-loop.log"
    with log_path.open("w") as log:
        process = subprocess.Popen([sys.executable, "-u", str(CONSUMER)], cwd=ROOT,
                                   env=environment, stdout=log, stderr=subprocess.STDOUT)
        try:
            def started():
                if process.poll() is not None:
                    pytest.fail(log_path.read_text())
                return any(client["cmd"] == "xreadgroup" for client in gateway.broker.db.client_list())
            _eventually(started, message="consumer loop did not start")
            yield process, log_path
        finally:
            _stop(process)


def test_normal_admission_links_stream_message(gateway, broker):
    job, code, response = gateway.submit()
    assert code == 202 and not response["duplicate"]
    entries = broker.db.xrange("in")
    assert len(entries) == 1
    mid, fields = entries[0]
    assert fields["job"] == job
    row = broker.db.hgetall("j:" + job)
    assert row["mid"] == mid and row["identity"] == "client:0:i"
    assert row["kind"] == "infra" and "value" not in row and "attempts" not in row


@pytest.mark.parametrize("legacy", [
    {"owner": "old-worker", "start": "1", "attempts": "8"},
    {"value": '{"status":"failed","reason":"old result"}', "commits": "8", "finished": "1"},
], ids=["unfinished-claim", "finished-without-identity"])
def test_admission_replaces_legacy_partial_hash(gateway, broker, worker_factory, legacy):
    job = uuid.uuid4().hex
    broker.db.hset("j:" + job, mapping=legacy)
    assert not broker.db.hexists("j:" + job, "identity")
    assert broker.db.ttl("j:" + job) == -1
    assert gateway.submit(job=job)[1] == 202
    row = broker.db.hgetall("j:" + job)
    assert row["identity"] == "client:0:i" and row["kind"] == "infra"
    assert all(field not in row for field in legacy)
    entries = broker.db.xrange("in")
    assert len(entries) == 1 and entries[0][0] == row["mid"]
    assert entries[0][1]["job"] == job
    assert 7198 <= broker.db.ttl("j:" + job) <= 7200
    worker = worker_factory("fresh-worker")
    mid, fields = _read(broker.db, worker)
    worker.consume(mid, fields)
    saved = broker.db.hgetall("j:" + job)
    assert saved["attempts"] == saved["commits"] == "1"
    assert saved["worker"] == worker.name
    assert json.loads(saved["value"]) == {"status": "ack", "echo": job}
    assert broker.db.xlen("dead") == 0
    assert broker.db.xlen("in") == broker.db.xpending("in", "agents")["pending"] == 0


def test_normal_worker_claim_preserves_message_identity(gateway, broker, worker_factory):
    job, code, _ = gateway.submit()
    assert code == 202
    worker = worker_factory()
    mid, fields = _read(broker.db, worker)
    assert _begin(worker, mid, job) == 1
    row = broker.db.hgetall("j:" + job)
    assert row["owner"] == worker.name and row["mid"] == mid and row["attempts"] == "1"
    assert fields["job"] == job and int(row["start"]) >= int(row["created"])


def test_concurrent_duplicate_admissions_create_one_message(gateway, broker):
    job = uuid.uuid4().hex
    with ThreadPoolExecutor(max_workers=8) as pool:
        responses = list(pool.map(lambda _: gateway.submit(job=job), range(8)))
    assert sorted(code for _, code, _ in responses) == [200] * 7 + [202]
    assert sum(not body["duplicate"] for _, _, body in responses) == 1
    assert broker.db.xlen("in") == 1
    assert broker.db.xrange("in")[0][1]["job"] == job
    row = broker.db.hgetall("j:" + job)
    assert row["mid"] == broker.db.xrange("in")[0][0]
    assert gateway.submit(job=job, q=1)[1] == 409
    assert broker.db.hgetall("j:" + job) == row


def test_normal_result_is_stored_once(gateway, broker, worker_factory):
    job, _, _ = gateway.submit()
    worker = worker_factory()
    mid, fields = _read(broker.db, worker)
    worker.consume(mid, fields)
    row = broker.db.hgetall("j:" + job)
    assert row["commits"] == "1" and row["worker"] == worker.name
    assert json.loads(row["value"]) == {"status": "ack", "echo": job}
    assert broker.db.xlen("in") == broker.db.xpending("in", "agents")["pending"] == 0
    assert broker.db.xlen("dead") == 0
    worker.h.run.assert_not_called()


def test_duplicate_result_does_not_rewrite_saved_value(gateway, broker, worker_factory):
    job, _, _ = gateway.submit()
    worker = worker_factory()
    mid, _ = _read(broker.db, worker)
    assert _begin(worker, mid, job) == 1
    assert gateway.finish(job, mid, worker.name) == (200, {"ok": 1})
    before = broker.db.hgetall("j:" + job)
    with ThreadPoolExecutor(max_workers=6) as pool:
        replies = list(pool.map(lambda _: gateway.finish(job, mid, worker.name), range(6)))
    assert replies == [(200, {"ok": 0})] * 6
    assert broker.db.hgetall("j:" + job) == before
    assert broker.db.xlen("dead") == 0


def test_reclaim_after_worker_process_stops(gateway, broker, worker_factory, tmp_path):
    job, _, _ = gateway.submit()
    marker = tmp_path / "claimed.json"
    script = """
import json, os, runpy, sys, threading, types
from pathlib import Path
backend = types.ModuleType('backend')
hosted = types.ModuleType('backend.hosted')
hosted.send = lambda *a, **kw: None
backend.hosted = hosted
sys.modules.update({'backend': backend, 'backend.hosted': hosted})
worker = runpy.run_path(sys.argv[1], run_name='recovery_claim')
name, db = worker['name'], worker['db']
mid, fields = db.xreadgroup('agents', name, {'in': '>'}, count=1)[0][1][0]
attempt = worker['begin'](keys=['j:'+fields['job']], args=[mid, name, 1])
marker = Path(sys.argv[2])
temporary = marker.with_suffix('.tmp')
temporary.write_text(json.dumps({'mid':mid, 'worker':name, 'attempt':attempt}))
temporary.replace(marker)
threading.Event().wait(30)
"""
    with (tmp_path / "stopped-worker.log").open("w") as log:
        process = subprocess.Popen([sys.executable, "-c", script, str(CONSUMER), str(marker)],
                                   env=_worker_environment(gateway, tmp_path), stdout=log, stderr=subprocess.STDOUT)
        try:
            _eventually(marker.exists, message="worker did not reach its claimed state")
            previous = json.loads(marker.read_text())
            assert previous["attempt"] == 1
            _stop(process)
            worker = worker_factory("replacement")
            fields = _reclaim(broker.db, worker, previous["mid"])
            worker.consume(previous["mid"], fields)
            row = broker.db.hgetall("j:" + job)
            assert row["attempts"] == "2" and row["worker"] == "replacement"
            assert row["commits"] == "1" and json.loads(row["value"])["status"] == "ack"
        finally:
            _stop(process)


@pytest.mark.parametrize("new_worker_begun", [False, True], ids=["after-claim", "after-begin"])
def test_previous_worker_cannot_commit_after_reassignment(gateway, broker, worker_factory, new_worker_begun):
    job, _, _ = gateway.submit()
    old, new = worker_factory("old"), worker_factory("new")
    mid, _ = _read(broker.db, old)
    assert _begin(old, mid, job) == 1
    _reclaim(broker.db, new, mid)
    if new_worker_begun:
        assert _begin(new, mid, job) == 2
    before = broker.db.hgetall("j:" + job)
    assert gateway.finish(job, mid, old.name)[0] == 409
    assert broker.db.hgetall("j:" + job) == before and broker.db.xlen("dead") == 0
    assert _begin(old, mid, job) == 0
    assert broker.db.xpending("in", "agents")["pending"] == 1
    if not new_worker_begun:
        assert _begin(new, mid, job) == 2
    assert gateway.finish(job, mid, new.name) == (200, {"ok": 1})


def test_expired_job_is_not_executed_or_recreated(gateway, broker, worker_factory):
    job, _, _ = gateway.submit(kind="model")
    old, replacement = worker_factory("old"), worker_factory("replacement")
    mid, _ = _read(broker.db, old)
    assert _begin(old, mid, job) == 1
    _expire(broker.db, job)
    fields = _reclaim(broker.db, replacement, mid)
    replacement.consume(mid, fields)
    replacement.h.run.assert_not_called()
    assert not broker.db.exists("j:" + job)
    assert broker.db.xlen("dead") == 0


def test_expired_pending_message_is_acknowledged_and_deleted(gateway, broker, worker_factory):
    job, _, _ = gateway.submit()
    worker = worker_factory()
    mid, _ = _read(broker.db, worker)
    assert broker.db.xpending("in", "agents")["pending"] == 1
    _expire(broker.db, job)
    assert _begin(worker, mid, job) == 0
    assert broker.db.xpending("in", "agents")["pending"] == 0
    assert broker.db.xrange("in", mid, mid) == []
    assert not broker.db.exists("j:" + job)


def test_reused_job_id_is_protected_from_old_message(gateway, broker, worker_factory):
    job, _, _ = gateway.submit(kind="model")
    old, new = worker_factory("old"), worker_factory("new")
    old_mid, old_fields = _read(broker.db, old)
    assert _begin(old, old_mid, job) == 1
    _expire(broker.db, job)
    assert gateway.submit(job=job, client="new_client")[1] == 202
    before = broker.db.hgetall("j:" + job)
    new_mid = before["mid"]
    assert new_mid != old_mid
    old.consume(old_mid, old_fields)
    old.h.run.assert_not_called()
    assert broker.db.hgetall("j:" + job) == before
    assert broker.db.xrange("in", old_mid, old_mid) == []
    assert broker.db.xrange("in", new_mid, new_mid)
    mid, fields = _read(broker.db, new)
    assert mid == new_mid
    new.consume(mid, fields)
    row = broker.db.hgetall("j:" + job)
    assert row["attempts"] == "1" and row["commits"] == "1" and row["worker"] == "new"


def test_old_message_result_cannot_change_reused_job(gateway, broker, worker_factory):
    job, _, _ = gateway.submit()
    old = worker_factory("old")
    old_mid, _ = _read(broker.db, old)
    assert _begin(old, old_mid, job) == 1
    _expire(broker.db, job)
    assert gateway.submit(job=job, client="new_client")[1] == 202
    before = broker.db.hgetall("j:" + job)
    assert gateway.finish(job, old_mid, old.name, {"status": "failed", "reason": "old failure"})[0] == 409
    assert broker.db.hgetall("j:" + job) == before
    assert broker.db.xlen("dead") == 0
    assert broker.db.xrange("in", before["mid"], before["mid"])


def test_retry_exhaustion_moves_job_to_dlq(gateway, broker, worker_factory):
    job, _, _ = gateway.submit(kind="poison")
    first, second = worker_factory("first"), worker_factory("second")
    mid, fields = _read(broker.db, first)
    first.consume(mid, fields)
    assert broker.db.hget("j:" + job, "attempts") == "1"
    assert not broker.db.hexists("j:" + job, "value") and broker.db.xlen("dead") == 0
    fields = _reclaim(broker.db, second, mid)
    second.consume(mid, fields)
    row = broker.db.hgetall("j:" + job)
    assert row["attempts"] == "2" and row["commits"] == "1"
    assert json.loads(row["value"])["status"] == "failed"
    dead = broker.db.xrange("dead")
    assert len(dead) == 1 and dead[0][1] == {"job": job, "error": "ValueError"}
    assert broker.db.xlen("in") == broker.db.xpending("in", "agents")["pending"] == 0


def test_repeated_failure_does_not_duplicate_dlq(gateway, broker, worker_factory):
    job, _, _ = gateway.submit()
    worker = worker_factory()
    mid, _ = _read(broker.db, worker)
    assert _begin(worker, mid, job) == 1
    failure = {"status": "failed", "reason": "upstream unavailable"}
    assert gateway.finish(job, mid, worker.name, failure) == (200, {"ok": 1})
    before, dead = broker.db.hgetall("j:" + job), broker.db.xrange("dead")
    assert gateway.finish(job, mid, worker.name, failure) == (200, {"ok": 0})
    assert gateway.finish(job, mid, worker.name, {"status": "failed", "reason": "different"}) == (200, {"ok": 0})
    assert broker.db.hgetall("j:" + job) == before
    assert broker.db.xrange("dead") == dead and len(dead) == 1


def test_job_ttl_is_preserved_by_begin_commit_and_replay(gateway, broker, worker_factory):
    job, _, _ = gateway.submit()
    assert 7198 <= broker.db.ttl("j:" + job) <= 7200
    broker.db.pexpire("j:" + job, 40000)
    before = broker.db.pttl("j:" + job)
    worker = worker_factory()
    mid, fields = _read(broker.db, worker)
    worker.consume(mid, fields)
    assert 0 < broker.db.pttl("j:" + job) <= before
    before = broker.db.pttl("j:" + job)
    assert gateway.submit(job=job)[1] == 200
    assert gateway.finish(job, mid, worker.name) == (200, {"ok": 0})
    assert 0 < broker.db.pttl("j:" + job) <= before


def test_worker_loop_and_gateway_recover_after_redis_restart(gateway, broker, tmp_path):
    with _worker_loop(gateway, tmp_path) as (process, _):
        broker.stop(save=True)
        _eventually(lambda: gateway.request("/ready")[0] == 503, message="gateway did not observe Redis outage")
        assert process.poll() is None
        broker.start()
        _eventually(lambda: gateway.request("/ready")[0] == 200, message="gateway did not reconnect")
        job, code, _ = gateway.submit()
        assert code == 202
        # redis-py may still be in its bounded reconnect backoff.
        _eventually(lambda: broker.db.hexists("j:" + job, "value"), timeout=15,
                    message="worker did not resume after Redis restart")
        row = broker.db.hgetall("j:" + job)
        assert row["commits"] == row["attempts"] == "1"
        assert json.loads(row["value"]) == {"status": "ack", "echo": job}
        assert broker.db.xpending("in", "agents")["pending"] == 0
        assert process.poll() is None


def test_deleted_pending_entry_is_cleaned_without_touching_live_neighbors(gateway, broker, worker_factory, tmp_path):
    healthy, stopped = worker_factory("healthy"), worker_factory("stopped")
    neighbors = {}
    # Put the missing payload beyond XAUTOCLAIM's first count*10 scan window.
    for index in range(12):
        job, code, _ = gateway.submit(client=f"neighbor_{index}")
        assert code == 202
        mid, _ = _read(broker.db, healthy)
        assert _begin(healthy, mid, job) == 1
        neighbors[mid] = (job, broker.db.hgetall("j:" + job), broker.db.xrange("in", mid, mid))
    job, _, _ = gateway.submit(client="missing_payload")
    missing_mid, _ = _read(broker.db, stopped)
    assert _begin(stopped, missing_mid, job) == 1
    missing_hash = broker.db.hgetall("j:" + job)
    broker.db.xclaim("in", "agents", stopped.name, 0, [missing_mid], idle=20000)
    assert broker.db.xdel("in", missing_mid) == 1
    last_job, _, _ = gateway.submit(client="last_neighbor")
    last_mid, _ = _read(broker.db, healthy)
    assert _begin(healthy, last_mid, last_job) == 1
    neighbors[last_mid] = (last_job, broker.db.hgetall("j:" + last_job), broker.db.xrange("in", last_mid, last_mid))
    with _worker_loop(gateway, tmp_path, lease=10000) as (process, log_path):
        _eventually(lambda: not broker.db.xpending_range("in", "agents", missing_mid, missing_mid, 1),
                    message="deleted stream entry remained pending")
        assert broker.db.hgetall("j:" + job) == missing_hash
        assert broker.db.xpending("in", "agents")["pending"] == len(neighbors)
        for mid, (neighbor, before, entry) in neighbors.items():
            assert broker.db.hgetall("j:" + neighbor) == before
            assert broker.db.xrange("in", mid, mid) == entry
            assert broker.db.xpending_range("in", "agents", mid, mid, 1)[0]["consumer"] == healthy.name
        new_job, code, _ = gateway.submit(client="after_cleanup")
        assert code == 202
        _eventually(lambda: broker.db.hexists("j:" + new_job, "value"), message="worker stalled after pending cleanup")
        assert broker.db.hget("j:" + new_job, "commits") == "1"
        assert "TypeError" not in log_path.read_text() and process.poll() is None


def test_lua_commit_rechecks_expiry_after_api_snapshot(gateway, broker, worker_factory):
    job, _, _ = gateway.submit()
    worker = worker_factory()
    mid, _ = _read(broker.db, worker)
    assert _begin(worker, mid, job) == 1
    snapshot = broker.db.hgetall("j:" + job)
    assert snapshot["mid"] == mid
    _expire(broker.db, job)
    result = _commit_script(broker.db)(args=[job, mid, worker.name, '{"status":"failed"}', 1, "dead", "late"])
    assert result == -2
    assert not broker.db.exists("j:" + job) and broker.db.xlen("dead") == 0


def test_lua_commit_rechecks_generation_after_api_snapshot(gateway, broker, worker_factory):
    job, _, _ = gateway.submit()
    worker = worker_factory()
    old_mid, _ = _read(broker.db, worker)
    assert _begin(worker, old_mid, job) == 1
    _expire(broker.db, job)
    assert gateway.submit(job=job)[1] == 202
    before = broker.db.hgetall("j:" + job)
    result = _commit_script(broker.db)(args=[job, old_mid, worker.name, '{"status":"failed"}', 1, "dead", "late"])
    assert result == -1
    assert broker.db.hgetall("j:" + job) == before and broker.db.xlen("dead") == 0


def test_cached_admission_keeps_result_without_stream_entry(gateway, broker):
    cached = {"status": "answered", "reason": "verified", "modelCalls": 1}
    broker.db.set("cache:v18:client:0:m", json.dumps(cached), ex=900)
    job, code, response = gateway.submit(kind="cache")
    assert code == 202 and response["cached"] == 1
    row = broker.db.hgetall("j:" + job)
    assert row["cached"] == row["commits"] == "1" and json.loads(row["value"]) == cached
    assert "mid" not in row and broker.db.xlen("in") == 0
    assert 7198 <= broker.db.ttl("j:" + job) <= 7200


def test_result_cache_ttl_is_not_refreshed_by_duplicate_commit(gateway, broker, worker_factory):
    job, _, _ = gateway.submit()
    worker = worker_factory()
    mid, _ = _read(broker.db, worker)
    assert _begin(worker, mid, job) == 1
    value = {"status": "answered", "reason": "verified", "echo": job}
    assert gateway.finish(job, mid, worker.name, value) == (200, {"ok": 1})
    key = "cache:v18:client:0:i"
    assert json.loads(broker.db.get(key)) == value
    assert 898 <= broker.db.ttl(key) <= 900
    broker.db.pexpire(key, 30000)
    before = broker.db.pttl(key)
    assert gateway.finish(job, mid, worker.name, value) == (200, {"ok": 0})
    assert 0 < broker.db.pttl(key) <= before


@pytest.mark.parametrize("change", [
    {"mid": "not-a-stream-id"}, {"worker": ""}, {"result": None}, {"result": []},
], ids=["invalid-message-id", "empty-worker", "null-result", "array-result"])
def test_invalid_finish_body_is_rejected_without_mutation(gateway, broker, worker_factory, change):
    job, _, _ = gateway.submit()
    worker = worker_factory()
    mid, _ = _read(broker.db, worker)
    assert _begin(worker, mid, job) == 1
    before = broker.db.hgetall("j:" + job)
    body = {"id": job, "mid": mid, "worker": worker.name, "result": {"status": "ack"}, **change}
    assert gateway.request("/finish", body)[0] == 400
    assert broker.db.hgetall("j:" + job) == before
    assert broker.db.xlen("in") == broker.db.xpending("in", "agents")["pending"] == 1


def _legacy_admission(db, *, job=None, created=None, kind="infra", reordered=False):
    """Create the old admission schema directly, before mid was stored in hashes."""
    job = job or uuid.uuid4().hex
    created = str(created if created is not None else int(time.time() * 1000) - 1000)
    row = {"identity": "client:0:" + ("i" if kind == "infra" else "m"),
           "created": created, "kind": kind, "cached": "0"}
    fields = {"job": job, "q": "주문 서비스 장애 조사", "kind": kind, "created": created}
    if reordered:
        fields = {name: fields[name] for name in ("created", "q", "kind", "job")}
    with db.pipeline(transaction=True) as pipeline:
        pipeline.hset("j:" + job, mapping=row)
        pipeline.expire("j:" + job, 7200)
        pipeline.xadd("in", fields)
        _, _, mid = pipeline.execute()
    assert not db.hexists("j:" + job, "mid")
    return job, mid, fields


@pytest.mark.parametrize("reordered", [False, True], ids=["original-fields", "reordered-fields"])
def test_legacy_queued_job_reaches_result_without_resubmission(gateway, broker, worker_factory, reordered):
    job, expected_mid, _ = _legacy_admission(broker.db, reordered=reordered)
    original = broker.db.hgetall("j:" + job)
    assert gateway.request("/result", {"id": job})[0] == 202
    duplicate = gateway.submit(job=job)
    assert duplicate[1] == 200 and duplicate[2]["duplicate"]
    assert broker.db.xlen("in") == 1
    broker.db.pexpire("j:" + job, 40000)
    remaining = broker.db.pttl("j:" + job)
    worker = worker_factory("upgraded-worker")
    mid, fields = _read(broker.db, worker)
    assert mid == expected_mid
    worker.consume(mid, fields)
    code, result = gateway.request("/result", {"id": job})
    assert code == 200 and result["status"] == "ack" and result["echo"] == job
    row = broker.db.hgetall("j:" + job)
    assert row["mid"] == mid and row["owner"] == row["worker"] == worker.name
    assert row["attempts"] == row["commits"] == "1"
    assert all(row[name] == value for name, value in original.items())
    assert 0 < broker.db.pttl("j:" + job) <= remaining
    assert broker.db.xlen("in") == broker.db.xpending("in", "agents")["pending"] == 0
    before = broker.db.hgetall("j:" + job)
    assert gateway.submit(job=job)[1] == 200
    assert gateway.finish(job, mid, worker.name) == (200, {"ok": 0})
    assert broker.db.hgetall("j:" + job) == before
    worker.h.run.assert_not_called()


def test_legacy_pending_job_is_reclaimed_with_attempt_history(gateway, broker, worker_factory):
    job, expected_mid, _ = _legacy_admission(broker.db)
    old, new = worker_factory("legacy-worker"), worker_factory("upgraded-worker")
    mid, _ = _read(broker.db, old)
    assert mid == expected_mid
    # The old worker's successful begin did not have a mid field to populate.
    broker.db.hset("j:" + job, mapping={"owner": old.name, "start": "1", "attempts": "1"})
    broker.db.pexpire("j:" + job, 40000)
    remaining = broker.db.pttl("j:" + job)
    fields = _reclaim(broker.db, new, mid)
    pending = broker.db.xpending_range("in", "agents", mid, mid, 1)
    before = broker.db.hgetall("j:" + job)
    assert _begin(old, mid, job) == 0
    assert broker.db.hgetall("j:" + job) == before
    remaining_pending = broker.db.xpending_range("in", "agents", mid, mid, 1)
    stable_fields = ("message_id", "consumer", "times_delivered")
    assert [tuple(row[key] for key in stable_fields) for row in remaining_pending] == [
        tuple(row[key] for key in stable_fields) for row in pending]
    new.consume(mid, fields)
    code, result = gateway.request("/result", {"id": job})
    assert code == 200 and result["attempts"] == 2 and result["commits"] == 1
    row = broker.db.hgetall("j:" + job)
    assert row["mid"] == mid and row["worker"] == new.name
    assert 0 < broker.db.pttl("j:" + job) <= remaining
    assert gateway.finish(job, mid, old.name)[0] == 409
    assert broker.db.hgetall("j:" + job) == row
    assert broker.db.xpending("in", "agents")["pending"] == 0


@pytest.mark.parametrize("field,replacement", [
    ("job", None), ("job", "f" * 32),
    ("created", None), ("created", "1"),
    ("kind", None), ("kind", "model"),
    ("q", None), ("q", ""),
], ids=["missing-job", "other-job", "missing-created", "old-created",
        "missing-kind", "other-kind", "missing-question", "empty-question"])
def test_legacy_message_requires_matching_stored_fields(gateway, broker, worker_factory, field, replacement):
    job, original_mid, fields = _legacy_admission(broker.db)
    assert broker.db.xdel("in", original_mid) == 1
    fields = dict(fields)
    if replacement is None:
        fields.pop(field)
    else:
        fields[field] = replacement
    expected_mid = broker.db.xadd("in", fields)
    worker = worker_factory()
    mid, _ = _read(broker.db, worker)
    assert mid == expected_mid
    before = broker.db.hgetall("j:" + job)
    remaining = broker.db.pttl("j:" + job)
    assert _begin(worker, mid, job) == 0
    assert broker.db.hgetall("j:" + job) == before
    assert 0 < broker.db.pttl("j:" + job) <= remaining
    assert not broker.db.hexists("j:" + job, "mid")
    if field == "job" and replacement is not None:
        # A misaddressed message may belong to another live job; preserve it.
        assert broker.db.xrange("in", mid, mid)
        assert broker.db.xpending("in", "agents")["pending"] == 1
    else:
        assert broker.db.xrange("in", mid, mid) == []
        assert broker.db.xpending("in", "agents")["pending"] == 0
    if field == "job" and replacement is None:
        dead = broker.db.xrange("dead")
        assert len(dead) == 1
        assert dead[0][1]["error"] == "missing_job"
        assert dead[0][1]["mid"] == mid
        assert "job" not in json.loads(dead[0][1]["raw"])


@pytest.mark.parametrize("state", ["expired", "completed", "missing-identity",
                                    "missing-created", "missing-kind", "empty-identity"])
def test_legacy_incomplete_or_completed_job_is_not_adopted(gateway, broker, worker_factory, state):
    job, expected_mid, _ = _legacy_admission(broker.db)
    worker = worker_factory()
    mid, _ = _read(broker.db, worker)
    assert mid == expected_mid
    if state == "expired":
        _expire(broker.db, job)
    elif state == "completed":
        broker.db.hset("j:" + job, mapping={"value": '{"status":"ack"}', "commits": "1"})
    elif state == "empty-identity":
        broker.db.hset("j:" + job, "identity", "")
    else:
        broker.db.hdel("j:" + job, state.removeprefix("missing-"))
    before = broker.db.hgetall("j:" + job)
    assert _begin(worker, mid, job) == 0
    assert broker.db.hgetall("j:" + job) == before
    assert not broker.db.hexists("j:" + job, "mid")
    assert broker.db.xlen("in") == broker.db.xpending("in", "agents")["pending"] == 0


@pytest.mark.parametrize("stored", ["0-1", ""], ids=["different-message", "empty-existing-field"])
def test_existing_mid_is_never_rebound_by_legacy_path(gateway, broker, worker_factory, stored):
    job, expected_mid, _ = _legacy_admission(broker.db)
    broker.db.hset("j:" + job, "mid", stored)
    worker = worker_factory()
    mid, _ = _read(broker.db, worker)
    assert mid == expected_mid
    before = broker.db.hgetall("j:" + job)
    assert _begin(worker, mid, job) == 0
    assert broker.db.hgetall("j:" + job) == before
    assert broker.db.hget("j:" + job, "mid") == stored
    assert broker.db.xlen("in") == broker.db.xpending("in", "agents")["pending"] == 0


def test_old_message_cannot_bind_newer_legacy_registration(gateway, broker, worker_factory):
    created = int(time.time() * 1000) - 2000
    job, old_mid, _ = _legacy_admission(broker.db, created=created)
    worker = worker_factory()
    mid, old_fields = _read(broker.db, worker)
    assert mid == old_mid
    _expire(broker.db, job)
    _, new_mid, _ = _legacy_admission(broker.db, job=job, created=created + 1000)
    before = broker.db.hgetall("j:" + job)
    worker.consume(old_mid, old_fields)
    assert broker.db.hgetall("j:" + job) == before
    assert broker.db.xrange("in", old_mid, old_mid) == []
    assert broker.db.xrange("in", new_mid, new_mid)
    mid, new_fields = _read(broker.db, worker)
    assert mid == new_mid
    worker.consume(mid, new_fields)
    row = broker.db.hgetall("j:" + job)
    assert row["mid"] == new_mid and row["created"] == str(created + 1000)
    assert row["attempts"] == row["commits"] == "1"
    assert gateway.request("/result", {"id": job})[0] == 200


def test_fabricated_payload_cannot_adopt_another_jobs_real_message(gateway, broker, worker_factory):
    target, unused_mid, _ = _legacy_admission(broker.db, kind="model")
    assert broker.db.xdel("in", unused_mid) == 1
    actual, actual_mid, _ = _legacy_admission(broker.db)
    worker = worker_factory()
    mid, fields = _read(broker.db, worker)
    assert mid == actual_mid and fields["job"] == actual
    target_before = broker.db.hgetall("j:" + target)
    actual_before = broker.db.hgetall("j:" + actual)
    entry_before = broker.db.xrange("in", mid, mid)
    worker.consume(mid, {**fields, "job": target, "kind": "model", "created": target_before["created"]})
    worker.h.run.assert_not_called()
    assert broker.db.hgetall("j:" + target) == target_before
    assert broker.db.hgetall("j:" + actual) == actual_before
    assert broker.db.xrange("in", mid, mid) == entry_before
    assert broker.db.xpending_range("in", "agents", mid, mid, 1)[0]["consumer"] == worker.name
    worker.consume(mid, fields)
    assert gateway.request("/result", {"id": actual})[0] == 200
    assert broker.db.hgetall("j:" + target) == target_before


def test_ambiguous_legacy_stream_fields_are_not_adopted(gateway, broker, worker_factory):
    job, unused_mid, fields = _legacy_admission(broker.db)
    assert broker.db.xdel("in", unused_mid) == 1
    mid = broker.db.execute_command("XADD", "in", "*", "job", job, "q", fields["q"],
                                   "kind", "infra", "created", "1", "created", fields["created"])
    worker = worker_factory()
    delivered_mid, _ = _read(broker.db, worker)
    assert delivered_mid == mid
    before = broker.db.hgetall("j:" + job)
    assert _begin(worker, mid, job) == 0
    assert broker.db.hgetall("j:" + job) == before
    assert broker.db.xrange("in", mid, mid) == []
    assert broker.db.xpending("in", "agents")["pending"] == 0
    assert broker.db.xlen("dead") == 1


def _duplicate_legacy_message(db, *, field="created", keep_valid=False):
    job, original_mid, fields = _legacy_admission(db)
    assert db.xdel("in", original_mid) == 1
    conflicting = {"job": uuid.uuid4().hex, "q": "다른 질문", "kind": "model", "created": "1"}
    raw = []
    for name, value in fields.items():
        if name == field:
            raw.extend((name, conflicting[name]))
        raw.extend((name, value))
    mid = db.execute_command("XADD", "in", "*", *raw)
    valid_mid = db.xadd("in", fields) if keep_valid else None
    return job, mid, raw, valid_mid


@pytest.mark.parametrize("field", ["job", "q", "kind", "created"])
def test_duplicate_fields_are_quarantined_once_without_changing_job(
        gateway, broker, worker_factory, field):
    job, bad_mid, raw, good_mid = _duplicate_legacy_message(broker.db, field=field, keep_valid=True)
    worker = worker_factory()
    mid, fields = _read(broker.db, worker)
    assert mid == bad_mid
    broker.db.pexpire("j:" + job, 40000)
    before = broker.db.hgetall("j:" + job)
    remaining = broker.db.pttl("j:" + job)
    good_entry = broker.db.xrange("in", good_mid, good_mid)
    worker.consume(mid, fields)
    worker.h.run.assert_not_called()
    assert broker.db.hgetall("j:" + job) == before
    assert 0 < broker.db.pttl("j:" + job) <= remaining
    assert broker.db.xrange("in", bad_mid, bad_mid) == []
    assert broker.db.xpending("in", "agents")["pending"] == 0
    assert broker.db.xrange("in", good_mid, good_mid) == good_entry
    dead = broker.db.xrange("dead")
    assert len(dead) == 1
    record = dead[0][1]
    assert record["source"] == "in" and record["mid"] == bad_mid
    assert record["error"] == "duplicate_field" and record["field"] == field
    assert "job" not in record  # Duplicate job fields cannot be attributed safely.
    assert json.loads(record["raw"]) == raw
    for index in range(3):
        assert _begin(worker, bad_mid, job) == 0
        reclaimed = broker.db.xautoclaim("in", "agents", "replacement-" + str(index), 0, "0-0", count=10)
        assert reclaimed[1] == []
        assert broker.db.xrange("dead") == dead
    assert broker.db.hgetall("j:" + job) == before
    mid, fields = _read(broker.db, worker)
    assert mid == good_mid
    worker.consume(mid, fields)
    code, result = gateway.request("/result", {"id": job})
    assert code == 200 and result["attempts"] == result["commits"] == 1
    assert broker.db.hget("j:" + job, "mid") == good_mid
    assert broker.db.xrange("dead") == dead


def test_only_current_owner_can_quarantine_duplicate_fields(gateway, broker, worker_factory):
    job, bad_mid, _, _ = _duplicate_legacy_message(broker.db)
    old, new = worker_factory("old-worker"), worker_factory("new-worker")
    mid, _ = _read(broker.db, old)
    assert mid == bad_mid
    fields = _reclaim(broker.db, new, mid)
    before = broker.db.hgetall("j:" + job)
    source = broker.db.xrange("in", mid, mid)
    pending = broker.db.xpending_range("in", "agents", mid, mid, 1)[0]
    assert _begin(old, mid, job) == 0
    assert broker.db.hgetall("j:" + job) == before
    assert broker.db.xrange("in", mid, mid) == source
    assert broker.db.xlen("dead") == 0
    current = broker.db.xpending_range("in", "agents", mid, mid, 1)[0]
    assert (current["consumer"], current["times_delivered"]) == (new.name, pending["times_delivered"])
    new.consume(mid, fields)
    assert broker.db.hgetall("j:" + job) == before
    assert broker.db.xpending("in", "agents")["pending"] == broker.db.xlen("in") == 0
    assert broker.db.xlen("dead") == 1
    assert _begin(old, mid, job) == 0
    assert broker.db.xlen("dead") == 1


def test_failed_dlq_write_retains_source_until_quarantine_succeeds(gateway, broker, worker_factory):
    job, bad_mid, raw, _ = _duplicate_legacy_message(broker.db)
    worker = worker_factory()
    mid, fields = _read(broker.db, worker)
    assert mid == bad_mid
    before = broker.db.hgetall("j:" + job)
    source = broker.db.xrange("in", mid, mid)
    broker.db.set("dead", "unavailable-stream")
    with pytest.raises(redis.ResponseError, match="WRONGTYPE"):
        worker.consume(mid, fields)
    assert broker.db.hgetall("j:" + job) == before
    assert broker.db.xrange("in", mid, mid) == source
    assert broker.db.xpending("in", "agents")["pending"] == 1
    assert broker.db.xpending_range("in", "agents", mid, mid, 1)[0]["consumer"] == worker.name
    worker.h.run.assert_not_called()
    assert broker.db.get("dead") == "unavailable-stream"
    broker.db.delete("dead")
    worker.consume(mid, fields)
    assert broker.db.hgetall("j:" + job) == before
    assert broker.db.xpending("in", "agents")["pending"] == broker.db.xlen("in") == 0
    dead = broker.db.xrange("dead")
    assert len(dead) == 1 and json.loads(dead[0][1]["raw"]) == raw
    worker.consume(mid, fields)
    assert broker.db.xrange("dead") == dead


def test_duplicate_message_is_removed_by_running_worker_loop(gateway, broker, tmp_path):
    job, bad_mid, _, good_mid = _duplicate_legacy_message(broker.db, keep_valid=True)
    with _worker_loop(gateway, tmp_path / "loop"):
        def completed():
            code, result = gateway.request("/result", {"id": job})
            return result if code == 200 else None
        result = _eventually(completed, message="malformed message prevented valid work from finishing")
        assert result["attempts"] == result["commits"] == 1
        assert broker.db.hget("j:" + job, "mid") == good_mid
        assert broker.db.xrange("in", bad_mid, bad_mid) == []
        assert broker.db.xlen("dead") == 1
        assert broker.db.xpending("in", "agents")["pending"] == broker.db.xlen("in") == 0


def test_running_legacy_worker_recovers_with_one_result_commit(gateway, broker, worker_factory):
    job, expected_mid, _ = _legacy_admission(broker.db, kind="model")
    old, new = worker_factory("legacy-running"), worker_factory("upgraded-worker")
    # Exact begin Lua from the pre-mid worker (upstream 95457195).
    old.begin = broker.db.register_script("""
local p=redis.call('XPENDING','in','agents',ARGV[1],ARGV[1],1)
if #p==0 or p[1][2]~=ARGV[2] then return 0 end
redis.call('HSET',KEYS[1],'owner',ARGV[2],'start',ARGV[3])
return redis.call('HINCRBY',KEYS[1],'attempts',1)
""")
    response = {"status": "held", "reason": "insufficient_evidence", "modelCalls": 1}
    running, release = Event(), Event()

    def already_running(*args):
        running.set()
        assert release.wait(5), "test did not release the in-flight legacy backend"
        return dict(response)

    old.h.run = Mock(side_effect=already_running)
    new.h.run = Mock(return_value=dict(response))
    mid, fields = _read(broker.db, old)
    assert mid == expected_mid
    broker.db.pexpire("j:" + job, 40000)
    remaining = broker.db.pttl("j:" + job)
    # The already-running legacy worker can execute but cannot commit without mid.
    with ThreadPoolExecutor(max_workers=1) as pool:
        in_flight = pool.submit(old.consume, mid, fields)
        try:
            assert running.wait(3), "legacy backend never started"
            row = broker.db.hgetall("j:" + job)
            assert row["attempts"] == "1" and row["owner"] == old.name and "mid" not in row
            assert gateway.request("/result", {"id": job})[0] == 202
        finally:
            release.set()
        with pytest.raises(HTTPError) as rejected:
            in_flight.result(timeout=5)
    assert rejected.value.code == 409
    old.h.run.assert_called_once()
    before = broker.db.hgetall("j:" + job)
    assert before["attempts"] == "1" and before["owner"] == old.name
    assert "mid" not in before and "value" not in before and "commits" not in before
    assert gateway.request("/result", {"id": job})[0] == 202
    assert broker.db.xrange("in", mid, mid)
    fields = _reclaim(broker.db, new, mid)
    new.consume(mid, fields)
    new.h.run.assert_called_once()
    assert new.h.run.call_args.args[0] == old.h.run.call_args.args[0]
    code, result = gateway.request("/result", {"id": job})
    assert code == 200 and result["attempts"] == 2 and result["commits"] == 1
    row = broker.db.hgetall("j:" + job)
    assert row["mid"] == mid and row["owner"] == row["worker"] == new.name
    assert 0 < broker.db.pttl("j:" + job) <= remaining
    assert broker.db.xpending("in", "agents")["pending"] == broker.db.xlen("in") == 0
    assert broker.db.xlen("dead") == 0
    assert gateway.finish(job, mid, old.name, response)[0] == 409
    assert gateway.finish(job, mid, new.name, response) == (200, {"ok": 0})
    assert broker.db.hgetall("j:" + job) == row
    # Two isolated backend calls demonstrate repeatable execution, not exactly-once inference.
    assert old.h.run.call_count + new.h.run.call_count == 2

# Missing-job and duplicate-job checks must inspect the original Stream payload
# before any job-hash lookup (redis-py collapses duplicate fields into a dict).
def test_missing_job_field_is_quarantined_once(gateway, broker, worker_factory):
    raw = ["q", "주문 상태 조회", "kind", "infra", "created", "12345"]
    bad_mid = broker.db.execute_command("XADD", "in", "*", *raw)
    job, code, _ = gateway.submit(client="untouched_job")
    assert code == 202
    before = broker.db.hgetall("j:" + job)
    worker = worker_factory("missing-job-worker")
    mid, fields = _read(broker.db, worker)
    assert mid == bad_mid and "job" not in fields
    worker.consume(mid, fields)  # Must not raise KeyError or start the model.
    worker.h.run.assert_not_called()
    assert broker.db.hgetall("j:" + job) == before
    assert broker.db.xrange("in", bad_mid, bad_mid) == []
    assert broker.db.xpending("in", "agents")["pending"] == 0
    dead = broker.db.xrange("dead")
    assert len(dead) == 1
    assert dead[0][1]["error"] == "missing_job"
    assert dead[0][1]["field"] == "job"
    assert dead[0][1]["mid"] == bad_mid
    assert json.loads(dead[0][1]["raw"]) == raw
    worker.consume(mid, fields)
    assert broker.db.xrange("dead") == dead
    assert broker.db.xautoclaim("in", "agents", "reclaimer", 0, "0-0", count=10)[1] == []


@pytest.mark.parametrize("valid_last", [False, True], ids=["valid-id-first", "valid-id-last"])
def test_duplicate_job_field_order_independent(gateway, broker, worker_factory, valid_last):
    job, original_mid, fields = _legacy_admission(broker.db)
    assert broker.db.xdel("in", original_mid) == 1
    other = uuid.uuid4().hex
    ordered = (other, job) if valid_last else (job, other)
    raw = ["job", ordered[0], "job", ordered[1], "q", fields["q"],
           "kind", fields["kind"], "created", fields["created"]]
    bad_mid = broker.db.execute_command("XADD", "in", "*", *raw)
    worker = worker_factory("duplicate-job-worker")
    mid, parsed = _read(broker.db, worker)
    assert mid == bad_mid and parsed["job"] == ordered[1]
    broker.db.pexpire("j:" + job, 40000)
    remaining = broker.db.pttl("j:" + job)
    before = broker.db.hgetall("j:" + job)
    worker.consume(mid, parsed)
    worker.h.run.assert_not_called()
    assert broker.db.hgetall("j:" + job) == before
    assert 0 < broker.db.pttl("j:" + job) <= remaining
    assert not broker.db.exists("j:" + other)
    assert broker.db.xrange("in", bad_mid, bad_mid) == []
    assert broker.db.xpending("in", "agents")["pending"] == 0
    dead = broker.db.xrange("dead")
    assert len(dead) == 1
    assert dead[0][1]["error"] == "duplicate_field"
    assert dead[0][1]["field"] == "job"
    assert dead[0][1]["mid"] == bad_mid
    assert json.loads(dead[0][1]["raw"]) == raw
    worker.consume(mid, parsed)
    assert broker.db.xrange("dead") == dead


def test_normal_job_completes_after_malformed_messages(gateway, broker, tmp_path):
    missing_mid = broker.db.execute_command(
        "XADD", "in", "*", "q", "missing job", "kind", "infra", "created", "123"
    )
    job, code, _ = gateway.submit(client="healthy_after_corruption")
    assert code == 202
    original = broker.db.hgetall("j:" + job)
    with _worker_loop(gateway, tmp_path / "recover-malformed"):
        def completed():
            code, result = gateway.request("/result", {"id": job})
            return result if code == 200 else None
        result = _eventually(completed, timeout=8, message="bad entry blocked valid work")
    assert result["status"] == "ack" and result["echo"] == job
    assert result["attempts"] == result["commits"] == 1
    assert broker.db.hget("j:" + job, "identity") == original["identity"]
    assert broker.db.xrange("in", missing_mid, missing_mid) == []
    assert broker.db.xpending("in", "agents")["pending"] == 0
    dead = broker.db.xrange("dead")
    assert len(dead) == 1 and dead[0][1]["error"] == "missing_job"
