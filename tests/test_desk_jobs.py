import asyncio
import sqlite3
import time

from fastapi.testclient import TestClient

from fivewhys.api import create_app
from fivewhys.desk.jobs import JobStore


async def fake_run(question, *, planner=None):
    return dict(question=question, status="answered", answer="합성 로그 1건", reason="",
                citations=[{"id":"log:1","source":"logs","text":"pool timeout"}],
                steps=[], model_calls=0, engine="rules")


def test_job_survives_restart(tmp_path):
    path = tmp_path / "jobs.db"
    with TestClient(create_app(desk_db=path, desk_runner=fake_run)) as client:
        accepted = client.post("/desk/jobs", json={"question":"주문 서비스 로그 조사"})
        assert accepted.status_code == 202
        job = accepted.json()["id"]
        for _ in range(100):
            state = client.get(f"/desk/jobs/{job}").json()
            if state["status"] == "completed":
                break
            time.sleep(.03)
        assert state["status"] == "completed"
        result = client.get(f"/desk/jobs/{job}/result").json()
        assert result["citations"][0]["id"] == "log:1"
    with TestClient(create_app(desk_db=path, desk_runner=fake_run)) as client:
        assert client.get(f"/desk/jobs/{job}/result").json() == result
        assert client.get("/desk/jobs/missing").status_code == 404
        assert client.post("/desk/jobs", json={"question":"     "}).status_code == 422


def test_only_one_worker_claims_and_expired_jobs_fail_closed(tmp_path):
    store = JobStore(tmp_path / "jobs.db")
    store.initialize()
    job = store.enqueue("주문 서비스 로그 조사", "rules")
    assert store.claim()["id"] == job
    assert store.claim() is None
    with sqlite3.connect(store.path) as db:
        db.execute("UPDATE desk_jobs SET expires_at=0")
    assert store.claim() is None
    assert store.read(job)["status"] == "failed"


def test_unavailable_and_failed_results(tmp_path):
    async def broken(*args, **kwargs):
        await asyncio.sleep(.2)
        raise ValueError("untrusted provider error")
    with TestClient(create_app(desk_db=tmp_path / "jobs.db", desk_runner=broken)) as client:
        job = client.post("/desk/jobs", json={"question":"주문 서비스 로그 조사"}).json()["id"]
        assert client.get(f"/desk/jobs/{job}/result").status_code == 409
        for _ in range(100):
            state = client.get(f"/desk/jobs/{job}").json()
            if state["status"] == "failed":
                break
            time.sleep(.03)
        assert state["status"] == "failed"
        assert state["error"] == "ValueError"
        assert client.get(f"/desk/jobs/{job}/result").json()["status"] == "withheld"


def test_followup_only_quotes_this_jobs_verified_evidence(tmp_path):
    path = tmp_path / "thread.db"
    with TestClient(create_app(desk_db=path, desk_runner=fake_run)) as client:
        job = client.post("/desk/jobs", json={"question":"주문 서비스 장애 조사"}).json()["id"]
        for _ in range(100):
            if client.get(f"/desk/jobs/{job}").json()["status"] == "completed":
                break
            time.sleep(.03)
        url = f"/desk/jobs/{job}/messages"
        assert client.post(url, json={"citation_id":"log:99"}).status_code == 404
        followup = client.post(url, json={"citation_id":"log:1"})
        assert followup.status_code == 201
        assert followup.json()["reply"]["text"] == "pool timeout"
    with TestClient(create_app(desk_db=path, desk_runner=fake_run)) as client:
        assert client.get(url).json() == [followup.json()]


def test_nul_question_rejected(tmp_path):
    path = tmp_path / "jobs.db"
    with TestClient(create_app(desk_db=path, desk_runner=fake_run)) as client:
        rejected = client.post("/desk/jobs", json={"question": "주문\x00장애"})
        assert rejected.status_code == 422
        with sqlite3.connect(path) as db:
            assert db.execute("SELECT COUNT(*) FROM desk_jobs").fetchone()[0] == 0

        accepted = client.post("/desk/jobs", json={"question": "주문\n장애"})
        assert accepted.status_code == 202
        job = client.get(f"/desk/jobs/{accepted.json()['id']}").json()
        assert job["question"] == "주문\n장애"


from concurrent.futures import ThreadPoolExecutor
import json
import subprocess
import sys
from threading import Barrier, Event, Lock

import pytest

from fivewhys.desk.jobs import IdempotencyConflict


def _job_counts(path):
    with sqlite3.connect(path) as db:
        return (
            db.execute("SELECT COUNT(*) FROM desk_jobs").fetchone()[0],
            db.execute("SELECT COUNT(*) FROM desk_idempotency").fetchone()[0],
        )


def _wait_for_job(client, job_id, status="completed"):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        response = client.get(f"/desk/jobs/{job_id}")
        assert response.status_code == 200
        row = response.json()
        if row["status"] == status:
            return row
        time.sleep(.01)
    pytest.fail(f"Job did not reach {status}: {row}")


def test_idempotency_reuses_normalized_question_and_default_engine(tmp_path):
    path = tmp_path / "jobs.db"
    with TestClient(create_app(desk_db=path, desk_runner=fake_run)) as client:
        first = client.post("/desk/jobs", json={"question": "  주문 서비스 로그 조사  "},
                            headers={"idempotency-key": "one-request"})
        repeated = client.post("/desk/jobs", json={"question": "주문 서비스 로그 조사", "engine": "rules"},
                               headers={"Idempotency-Key": "one-request"})
        assert first.status_code == repeated.status_code == 202
        assert first.json()["id"] == repeated.json()["id"]
        assert first.json()["status_url"] == repeated.json()["status_url"]
        assert first.json()["result_url"] == repeated.json()["result_url"]
        assert _job_counts(path) == (1, 1)


@pytest.mark.parametrize("replacement", [
    {"question": "다른 주문 장애 조사", "engine": "rules"},
    {"question": "주문 서비스 로그 조사", "engine": "local"},
], ids=["changed-question", "changed-engine"])
def test_idempotency_conflict_returns_409(tmp_path, replacement):
    path = tmp_path / "jobs.db"
    original = {"question": "주문 서비스 로그 조사", "engine": "rules"}
    with TestClient(create_app(desk_db=path, desk_runner=fake_run)) as client:
        first = client.post("/desk/jobs", json=original, headers={"Idempotency-Key": "same-key"})
        conflicting = client.post("/desk/jobs", json=replacement, headers={"Idempotency-Key": "same-key"})
        assert first.status_code == 202
        assert conflicting.status_code == 409
        assert _job_counts(path) == (1, 1)
        row = client.get(first.json()["status_url"]).json()
        assert row["question"] == original["question"]
        assert row["engine"] == original["engine"]
        replay = client.post("/desk/jobs", json=original, headers={"Idempotency-Key": "same-key"})
        assert replay.status_code == 202 and replay.json()["id"] == first.json()["id"]


def test_different_keys_and_missing_keys_create_separate_jobs(tmp_path):
    path = tmp_path / "jobs.db"
    with TestClient(create_app(desk_db=path, desk_runner=fake_run)) as client:
        ids = []
        for key in ("first-operation", "second-operation", None, None):
            headers = {} if key is None else {"Idempotency-Key": key}
            response = client.post("/desk/jobs", json={"question": "주문 서비스 로그 조사"}, headers=headers)
            assert response.status_code == 202
            ids.append(response.json()["id"])
        assert len(set(ids)) == 4
        assert _job_counts(path) == (4, 2)


def test_idempotency_keys_keep_case_distinctions(tmp_path):
    store = JobStore(tmp_path / "jobs.db")
    store.initialize()
    first = store.enqueue("주문 서비스 로그 조사", "rules", idempotency_key="Request-A")
    second = store.enqueue("주문 서비스 로그 조사", "rules", idempotency_key="request-a")
    assert first != second
    assert store.enqueue("주문 서비스 로그 조사", "rules", idempotency_key="Request-A") == first
    assert _job_counts(store.path) == (2, 2)


@pytest.mark.parametrize("status", ["queued", "running", "completed", "withheld", "failed"])
def test_idempotency_reuses_jobs_without_resetting_lifecycle(tmp_path, status):
    store = JobStore(tmp_path / "jobs.db")
    store.initialize()
    job = store.enqueue("주문 서비스 로그 조사", "rules", idempotency_key="retained-key")
    if status != "queued":
        assert store.claim()["id"] == job
    if status == "failed":
        store.finish(job, error="UpstreamUnavailable")
    elif status in {"completed", "withheld"}:
        result = asyncio.run(fake_run("주문 서비스 로그 조사"))
        if status == "withheld":
            result["status"] = "withheld"
        store.finish(job, result=result)
    with sqlite3.connect(store.path) as db:
        before = db.execute("SELECT * FROM desk_jobs WHERE id=?", (job,)).fetchone()
    assert store.read(job)["status"] == status
    assert store.enqueue("주문 서비스 로그 조사", "rules", idempotency_key="retained-key") == job
    with sqlite3.connect(store.path) as db:
        assert db.execute("SELECT * FROM desk_jobs WHERE id=?", (job,)).fetchone() == before
    assert _job_counts(store.path) == (1, 1)


def test_idempotency_survives_new_store_instance(tmp_path):
    path = tmp_path / "jobs.db"
    first_store = JobStore(path)
    first_store.initialize()
    original = first_store.enqueue("주문 서비스 로그 조사", "rules", idempotency_key="persistent-key")

    restarted_store = JobStore(path)
    restarted_store.initialize()
    assert restarted_store.enqueue("주문 서비스 로그 조사", "rules", idempotency_key="persistent-key") == original
    with pytest.raises(IdempotencyConflict):
        restarted_store.enqueue("다른 주문 장애 조사", "rules", idempotency_key="persistent-key")
    assert _job_counts(path) == (1, 1)


def test_idempotency_survives_app_restart_without_rerunning(tmp_path):
    path = tmp_path / "jobs.db"
    calls = []

    async def runner(question, *, planner=None):
        calls.append(question)
        return await fake_run(question, planner=planner)

    payload = {"question": "주문 서비스 로그 조사"}
    headers = {"Idempotency-Key": "restart-key"}
    with TestClient(create_app(desk_db=path, desk_runner=runner)) as client:
        first = client.post("/desk/jobs", json=payload, headers=headers)
        job_id = first.json()["id"]
        _wait_for_job(client, job_id)
        saved_result = client.get(first.json()["result_url"]).json()
    with TestClient(create_app(desk_db=path, desk_runner=runner)) as client:
        replay = client.post("/desk/jobs", json=payload, headers=headers)
        assert replay.status_code == 202
        assert replay.json()["id"] == job_id
        assert replay.json()["status"] == "completed"
        assert client.get(replay.json()["result_url"]).json() == saved_result
        assert _job_counts(path) == (1, 1)
    assert calls == [payload["question"]]


def test_concurrent_idempotent_enqueues_create_and_claim_one_job(tmp_path):
    path = tmp_path / "jobs.db"
    JobStore(path).initialize()
    start = Barrier(12)

    def enqueue(_):
        store = JobStore(path)
        start.wait(timeout=5)
        return store.enqueue("주문 서비스 로그 조사", "rules", idempotency_key="concurrent-key")

    with ThreadPoolExecutor(max_workers=12) as pool:
        ids = list(pool.map(enqueue, range(12)))
    assert len(set(ids)) == 1
    assert _job_counts(path) == (1, 1)
    claim_start = Barrier(12)

    def claim(_):
        claim_start.wait(timeout=5)
        return JobStore(path).claim()

    with ThreadPoolExecutor(max_workers=12) as pool:
        claimed = [row for row in pool.map(claim, range(12)) if row is not None]
    assert len(claimed) == 1 and claimed[0]["id"] == ids[0]


def test_concurrent_conflicting_payloads_leave_one_winner(tmp_path):
    path = tmp_path / "jobs.db"
    JobStore(path).initialize()
    start = Barrier(8)

    def enqueue(index):
        question = f"주문 서비스 조사 {index}"
        engine = "rules" if index % 2 == 0 else "local"
        start.wait(timeout=5)
        try:
            job_id = JobStore(path).enqueue(question, engine, idempotency_key="contested-key")
        except IdempotencyConflict:
            return None
        return job_id, question, engine

    with ThreadPoolExecutor(max_workers=8) as pool:
        winners = [row for row in pool.map(enqueue, range(8)) if row is not None]
    assert len(winners) == 1
    job_id, question, engine = winners[0]
    stored = JobStore(path).read(job_id)
    assert (stored["question"], stored["engine"]) == (question, engine)
    assert _job_counts(path) == (1, 1)


def test_idempotency_is_shared_across_processes(tmp_path):
    path = tmp_path / "jobs.db"
    JobStore(path).initialize()
    gate = tmp_path / "start"
    script = """
from pathlib import Path
import sys
import time
from fivewhys.desk.jobs import JobStore
database, ready, gate = map(Path, sys.argv[1:])
store = JobStore(database)
ready.write_text('ready')
deadline = time.monotonic() + 10
while not gate.exists():
    if time.monotonic() > deadline:
        raise TimeoutError('start gate was not released')
    time.sleep(.01)
print(store.enqueue('주문 서비스 로그 조사', 'rules', idempotency_key='process-key'))
"""
    ready = [tmp_path / f"ready-{index}" for index in range(4)]
    processes = []
    try:
        for marker in ready:
            processes.append(subprocess.Popen(
                [sys.executable, "-c", script, str(path), str(marker), str(gate)],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            ))
        deadline = time.monotonic() + 10
        while not all(marker.exists() for marker in ready) and time.monotonic() < deadline:
            time.sleep(.01)
        assert all(marker.exists() for marker in ready), "workers did not reach the start gate"
        gate.write_text("start")
        ids = []
        for process in processes:
            stdout, stderr = process.communicate(timeout=10)
            assert process.returncode == 0, stderr
            ids.append(stdout.strip())
        assert all(ids) and len(set(ids)) == 1
        assert _job_counts(path) == (1, 1)
    finally:
        for process in processes:
            if process.poll() is None:
                process.terminate()
                try:
                    process.communicate(timeout=3)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.communicate(timeout=3)


def test_concurrent_http_replays_run_investigation_once(tmp_path):
    path = tmp_path / "jobs.db"
    entered, release = Event(), Event()
    calls = []
    lock = Lock()

    async def runner(question, *, planner=None):
        with lock:
            calls.append(question)
        entered.set()
        await asyncio.to_thread(release.wait, 5)
        return await fake_run(question, planner=planner)

    payload = {"question": "주문 서비스 로그 조사"}
    headers = {"Idempotency-Key": "button-repeat"}
    try:
        with TestClient(create_app(desk_db=path, desk_runner=runner)) as client:
            start = Barrier(12)

            def submit(_):
                start.wait(timeout=5)
                return client.post("/desk/jobs", json=payload, headers=headers)

            with ThreadPoolExecutor(max_workers=12) as pool:
                responses = list(pool.map(submit, range(12)))
            assert all(response.status_code == 202 for response in responses)
            ids = {response.json()["id"] for response in responses}
            assert len(ids) == 1 and _job_counts(path) == (1, 1)
            assert entered.wait(timeout=2)
            job_id = ids.pop()
            running = client.post("/desk/jobs", json=payload, headers=headers)
            assert running.json()["id"] == job_id
            assert running.json()["status"] == "running"
            assert calls == [payload["question"]]
            release.set()
            _wait_for_job(client, job_id)
            completed = client.post("/desk/jobs", json=payload, headers=headers)
            assert completed.status_code == 202
            assert completed.json()["id"] == job_id
            assert completed.json()["status"] == "completed"
        assert calls == [payload["question"]]
    finally:
        release.set()


def test_existing_idempotency_key_precedes_queue_capacity_checks(tmp_path):
    store = JobStore(tmp_path / "jobs.db")
    store.initialize()
    original = store.enqueue("주문 서비스 로그 조사", "rules", idempotency_key="already-queued")
    for index in range(31):
        store.enqueue(f"대기 작업 {index}", "rules")
    assert store.enqueue("주문 서비스 로그 조사", "rules", idempotency_key="already-queued") == original
    with pytest.raises(IdempotencyConflict):
        store.enqueue("다른 주문 장애 조사", "rules", idempotency_key="already-queued")
    with pytest.raises(OverflowError):
        store.enqueue("새 주문 장애 조사", "rules", idempotency_key="retry-when-free")
    with pytest.raises(OverflowError):
        store.enqueue("키 없는 요청", "rules")
    assert _job_counts(store.path) == (32, 1)
    released = store.claim()
    store.finish(released["id"], error="ReleasedForRetry")
    accepted = store.enqueue("새 주문 장애 조사", "rules", idempotency_key="retry-when-free")
    assert accepted != original
    assert _job_counts(store.path) == (33, 2)


def test_mapping_insert_failure_rolls_back_job_creation(tmp_path):
    store = JobStore(tmp_path / "jobs.db")
    store.initialize()
    existing = store.enqueue("기존 주문 장애 조사", "rules")
    with sqlite3.connect(store.path) as db:
        db.execute("""CREATE TRIGGER reject_key BEFORE INSERT ON desk_idempotency
                      WHEN NEW.idempotency_key = 'forced-write-failure'
                      BEGIN SELECT RAISE(ABORT, 'injected key write failure'); END""")
    with pytest.raises(sqlite3.IntegrityError, match="injected key write failure"):
        store.enqueue("새 주문 장애 조사", "rules", idempotency_key="forced-write-failure")
    assert _job_counts(store.path) == (1, 0)
    assert store.read(existing)["question"] == "기존 주문 장애 조사"
    with sqlite3.connect(store.path) as db:
        db.execute("DROP TRIGGER reject_key")
    accepted = store.enqueue("새 주문 장애 조사", "rules", idempotency_key="forced-write-failure")
    assert accepted != existing
    assert _job_counts(store.path) == (2, 1)


def test_initialize_preserves_legacy_jobs_results_and_messages(tmp_path):
    path = tmp_path / "legacy.db"
    result = asyncio.run(fake_run("기존 주문 장애 조사"))
    message = {"question": "기존 인용 확인", "reply": result["citations"][0], "model_calls": 0}
    with sqlite3.connect(path) as db:
        db.execute("""CREATE TABLE desk_jobs (
            id TEXT PRIMARY KEY, question TEXT NOT NULL, engine TEXT NOT NULL,
            status TEXT NOT NULL, created_at REAL NOT NULL, started_at REAL,
            finished_at REAL, expires_at REAL, error TEXT, result TEXT)""")
        db.execute("""CREATE TABLE desk_messages (
            job_id TEXT NOT NULL, citation_id TEXT NOT NULL, body TEXT NOT NULL,
            PRIMARY KEY(job_id, citation_id))""")
        db.execute("INSERT INTO desk_jobs VALUES (?,?,?,?,?,?,?,?,?,?)", (
            "legacy-job", "기존 주문 장애 조사", "rules", "completed", 10., 11., 12., 200., None,
            json.dumps(result, ensure_ascii=False),
        ))
        db.execute("INSERT INTO desk_messages VALUES (?,?,?)", (
            "legacy-job", "log:1", json.dumps(message, ensure_ascii=False),
        ))
        jobs_before = db.execute("SELECT * FROM desk_jobs").fetchall()
        messages_before = db.execute("SELECT * FROM desk_messages").fetchall()
        columns_before = db.execute("PRAGMA table_info(desk_jobs)").fetchall()
    store = JobStore(path)
    store.initialize()
    store.initialize()
    assert store.read("legacy-job")["status"] == "completed"
    assert store.result("legacy-job") == result
    assert store.messages("legacy-job") == [message]
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT * FROM desk_jobs").fetchall() == jobs_before
        assert db.execute("SELECT * FROM desk_messages").fetchall() == messages_before
        assert db.execute("PRAGMA table_info(desk_jobs)").fetchall() == columns_before
    created = store.enqueue("기존 주문 장애 조사", "rules", idempotency_key="new-key-after-upgrade")
    assert created != "legacy-job"
    store.initialize()
    assert store.enqueue("기존 주문 장애 조사", "rules", idempotency_key="new-key-after-upgrade") == created
    assert store.result("legacy-job") == result
    assert store.messages("legacy-job") == [message]
    assert _job_counts(path) == (2, 1)


@pytest.mark.parametrize("key", ["", "x" * 257], ids=["empty", "too-long"])
def test_invalid_idempotency_header_does_not_create_job(tmp_path, key):
    path = tmp_path / "jobs.db"
    with TestClient(create_app(desk_db=path, desk_runner=fake_run)) as client:
        response = client.post("/desk/jobs", json={"question": "주문 서비스 로그 조사"},
                               headers={"Idempotency-Key": key})
        assert response.status_code == 422
        assert _job_counts(path) == (0, 0)
