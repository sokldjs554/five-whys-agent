"""Compare llama.cpp parallel slots while keeping two desk workers and fixed arrivals."""

import argparse
from collections import Counter
from contextlib import ExitStack, closing
import json
import os
import re
from pathlib import Path
import socket
import sqlite3
import subprocess
import tempfile
import time
from urllib.error import URLError

from measure import CASES, get, p95, prepare, stage, validate_freeze, worker


def concurrency(logs):
    active = set()
    peak = 0
    used = Counter()
    for line in logs.splitlines():
        event = re.search(
            r"slot (launch_slot_| +release): id\s+(\d+) \| task (\d+) \| (processing task|stop processing)",
            line,
        )
        if not event:
            continue
        slot = int(event[2])
        if event[4] == "processing task":
            assert slot not in active
            active.add(slot)
            used[slot] += 1
            peak = max(peak, len(active))
        else:
            active.remove(slot)
    assert not active
    return dict(peak_active=peak, requests_by_slot=dict(used))


def window(posts, by_id):
    jobs = [by_id[p["id"]] for p in posts if p["status"] == 202]
    counts = Counter(j["case"] for j in jobs)
    correct = Counter(j["case"] for j in jobs if j["quality"])
    return dict(
        submitted=len(posts),
        accepted=len(jobs),
        rejected=len(posts) - len(jobs),
        quality_by_case={c["id"]: [correct[c["id"]], counts[c["id"]]] for c in CASES},
        completion_p95=p95([j["total_s"] for j in jobs]) if jobs else None,
    )


def measure(args, slots, seconds):
    with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
        tmp = Path(directory)
        db = tmp / "jobs.db"
        prepare(db)
        log = stack.enter_context((tmp / "server.log").open("w"))
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        base = f"http://127.0.0.1:{port}"
        command = [
            str(args.server.resolve()),
            "-m",
            str(args.weights.resolve()),
            "-a",
            "qwen2.5-1.5b-instruct",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "-t",
            "3",
            "-tb",
            "3",
            "-np",
            str(slots),
            "-c",
            str(2048 * slots),
            "--slots",
        ]
        proc = subprocess.Popen(command, stdout=log, stderr=log)

        def stop():
            proc.terminate()
            proc.wait(20)

        stack.callback(stop)
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                raise RuntimeError((tmp / "server.log").read_text()[-2000:])
            try:
                config = get(base + "/slots")
                if len(config) == slots and all(s["n_ctx"] == 2048 for s in config):
                    break
            except (OSError, URLError):
                pass
            time.sleep(0.2)
        else:
            raise TimeoutError("slot configuration")
        os.environ["FIVEWHYS_LOCAL_MODEL_URL"] = base + "/v1/chat/completions"
        urls = [stack.enter_context(worker(db, log))[0] for _ in range(2)]
        result = stage(tmp, db, urls, "local", 4, 1, count=4 * seconds)
        jobs = result["jobs"]
        by_id = {j["id"]: j for j in jobs}
        with closing(sqlite3.connect(db)) as conn:
            assert set(by_id) == {
                r[0] for r in conn.execute("SELECT id FROM desk_jobs")
            }
        posts = result["posts"]
        assert len(jobs) == len(by_id) == sum(p["status"] == 202 for p in posts)
        assert all(p["status"] in (202, 429) for p in posts)
        assert all(
            j["same_id"] and len(j["states"]) == 2 and j["states"][0] == "running"
            for j in jobs
        )
        logs = (tmp / "server.log").read_text()
        http200 = sum(
            "request: POST /v1/chat/completions" in line and line.endswith(" 200")
            for line in logs.splitlines()
        )
        model_ids = [j["usage"]["request_id"] for j in jobs if j["usage"]]
        assert http200 == len(set(model_ids)) == len(model_ids)
        samples = []
        if args.soak:
            # Retain one complete scored trace per question from each ten-minute period,
            # plus any failures. Retrieval is after the load and queue drain.
            seen = set()
            for post in posts:
                if post["id"] not in by_id:
                    continue
                job = by_id[post["id"]]
                key = (post["i"] // 2400, job["case"])
                if key not in seen or not job["quality"]:
                    samples.append(
                        dict(
                            period=key[0] + 1,
                            case=key[1],
                            quality=job["quality"],
                            trace=get(urls[0] + "/desk/jobs/" + job["id"] + "/result"),
                        )
                    )
                    seen.add(key)
        return dict(
            slots=slots,
            seconds=seconds,
            threads=3,
            workers=2,
            per_slot_context=2048,
            server_responses=http200,
            observed=concurrency(logs),
            overall=window(posts, by_id),
            submission_minutes=[
                window(posts[i : i + 240], by_id) for i in range(0, len(posts), 240)
            ],
            result=result,
            quality_samples=samples,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", required=True, type=Path)
    parser.add_argument("--weights", required=True, type=Path)
    parser.add_argument(
        "--soak", action="store_true", help="Run 30 minutes at two slots"
    )
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    validate_freeze()
    settings = [(1800, (2,))] if args.soak else [(30, (1, 2, 4)), (300, (4, 2, 1))]
    for seconds, order in settings:
        for slots in order:
            dest = args.output / f"slots-{slots}-{seconds}s.json"
            if dest.exists():
                continue
            data = measure(args, slots, seconds)
            dest.write_text(
                json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n"
            )
            print(dest.name, data["overall"], flush=True)
