"""Compare independent, loopback-only desk processes sharing one durable job store."""

import argparse
from contextlib import ExitStack, closing, contextmanager
import json
import math
import os
from pathlib import Path
import platform
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent))
from desk_eval import DATA, read, score, validate_freeze
from fivewhys.desk.jobs import JobStore

CASES = read(DATA / "development.json")[:3]
# (arrival rate, time unit in seconds). Each stage offers eight scheduled requests.
STAGES = [(1, 2), (1, 1), (4, 1)]
COUNT = 8


def get(url):
    with urlopen(url, timeout=5) as response:
        return json.load(response)


@contextmanager
def worker(db, log):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        url = f"http://127.0.0.1:{listener.getsockname()[1]}"
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "fivewhys.api:app",
                "--fd",
                str(listener.fileno()),
                "--no-access-log",
            ],
            cwd=ROOT,
            env={**os.environ, "DESK_DB": str(db), "DESK_REDIS_URL": ""},
            stdout=log,
            stderr=log,
            pass_fds=[listener.fileno()],
            start_new_session=True,
        )
    try:
        for _ in range(150):
            if proc.poll() is not None:
                raise RuntimeError("worker exited during startup")
            try:
                if get(url + "/desk/config")["mode"] == "live":
                    break
            except OSError:
                pass
            time.sleep(0.1)
        else:
            raise TimeoutError("worker startup")
        yield url, proc
    finally:
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()


def prepare(db):
    JobStore(db).initialize()
    with closing(sqlite3.connect(db)) as cx:
        cx.executescript("""
        CREATE TABLE transitions(id TEXT, state TEXT, ts REAL);
        CREATE TRIGGER transition AFTER UPDATE OF status ON desk_jobs
        BEGIN
          INSERT INTO transitions VALUES(NEW.id, NEW.status, COALESCE(NEW.finished_at, NEW.started_at));
        END;
        """)


def p95(values):
    return sorted(values)[math.ceil(len(values) * 0.95) - 1]


def stage(tmp, db, urls, engine, rate, unit, count=COUNT):
    cfg = dict(
        rate=rate,
        unit=f"{unit}s",
        duration=f"{count * unit / rate + 0.25}s",
        count=count,
        urls=urls,
        engine=engine,
        questions=[c["question"] for c in CASES],
    )
    config = tmp / "stage.json"
    config.write_text(json.dumps(cfg))
    logfile = tmp / "arrivals.log"
    logfile.unlink(missing_ok=True)
    subprocess.run(
        [
            "k6",
            "run",
            "--quiet",
            "--log-format",
            "raw",
            "--console-output",
            str(logfile),
            str(HERE / "arrivals.js"),
        ],
        env={**os.environ, "CONFIG": str(config), "K6_NO_USAGE_REPORT": "true"},
        check=True,
        stdout=subprocess.DEVNULL,
    )
    submitted = sorted(
        [json.loads(line) for line in logfile.read_text().splitlines()],
        key=lambda r: r["i"],
    )
    if [r["i"] for r in submitted] != list(range(count)):
        raise RuntimeError("incomplete arrival schedule")
    jobs = []
    with closing(sqlite3.connect(db)) as cx:
        cx.row_factory = sqlite3.Row
        for post in submitted:
            if post["status"] != 202:
                continue
            jid = post["id"]
            deadline = time.monotonic() + 220
            while True:
                row = cx.execute(
                    "SELECT * FROM desk_jobs WHERE id=?", (jid,)
                ).fetchone()
                if row and row["finished_at"] is not None:
                    break
                if time.monotonic() > deadline:
                    raise TimeoutError(jid)
                time.sleep(0.08)
            start = time.perf_counter()
            result = get(urls[0] + "/desk/jobs/" + jid + "/result")
            read_ms = 1000 * (time.perf_counter() - start)
            states = [
                s[0]
                for s in cx.execute(
                    "SELECT state FROM transitions WHERE id=? ORDER BY rowid", (jid,)
                )
            ]
            case = CASES[post["i"] % len(CASES)]
            checked = score(case, result)
            jobs.append(
                dict(
                    id=jid,
                    case=case["id"],
                    states=states,
                    reason=result["reason"],
                    quality=checked["passed"],
                    same_id=result["id"] == jid,
                    read_ms=read_ms,
                    start=row["started_at"],
                    end=row["finished_at"],
                    queued_s=row["started_at"] - row["created_at"],
                    total_s=row["finished_at"] - post["start"] / 1000,
                    calls=result["model_calls"],
                    usage=result.get("model_usage"),
                )
            )
    elapsed = max(j["end"] for j in jobs) - submitted[0]["start"] / 1000
    return dict(
        rps=rate / unit,
        posts=submitted,
        jobs=jobs,
        completed_per_min=60 * len(jobs) / elapsed,
        quality_per_min=60 * sum(j["quality"] for j in jobs) / elapsed,
        queue_p95=p95([j["queued_s"] for j in jobs]),
        completion_p95=p95([j["total_s"] for j in jobs]),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--pressure",
        action="store_true",
        help="Submit 120 requests in 30 seconds per engine and worker count",
    )
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    validate_freeze()
    orders = ((1, 2, 4),) if args.pressure else ((1, 2, 4), (2, 4, 1), (4, 1, 2))
    for repeat, order in enumerate(orders, 1):
        for engine in ("rules", "local"):
            for workers in order:
                dest = args.output / f"{engine}-{workers}-{repeat}.json"
                if dest.exists():
                    continue
                with tempfile.TemporaryDirectory() as folder, ExitStack() as stack:
                    tmp = Path(folder)
                    db = tmp / "jobs.db"
                    prepare(db)
                    log = stack.enter_context((tmp / "server.log").open("w"))
                    urls = [
                        stack.enter_context(worker(db, log))[0] for _ in range(workers)
                    ]
                    conditions = [(4, 1, 120)] if args.pressure else STAGES
                    stages = [
                        stage(tmp, db, urls, engine, *setting) for setting in conditions
                    ]
                    ids = [
                        p["id"]
                        for s in stages
                        for p in s["posts"]
                        if p["status"] == 202
                    ]
                    with closing(sqlite3.connect(db)) as cx:
                        stored = {r[0] for r in cx.execute("SELECT id FROM desk_jobs")}
                    if len(set(ids)) != len(ids) or set(ids) != stored:
                        raise RuntimeError("accepted IDs differ from database")
                    record = dict(
                        workers=workers,
                        engine=engine,
                        repeat=repeat,
                        stages=stages,
                        db_ids_verified=len(stored),
                        python=platform.python_version(),
                        cpu_quota=Path("/sys/fs/cgroup/cpu.max").read_text().strip(),
                        memory_limit=Path("/sys/fs/cgroup/memory.max")
                        .read_text()
                        .strip(),
                    )
                    dest.write_text(
                        json.dumps(record, ensure_ascii=False, indent=1) + "\n"
                    )
                    print(dest.name, flush=True)


if __name__ == "__main__":
    main()
