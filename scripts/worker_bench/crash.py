"""Kill a worker after real inference and reconcile the expired job, queue and explicit retry."""

from contextlib import ExitStack, closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import argparse
import json
import os
from pathlib import Path
import signal
import sqlite3
import tempfile
import threading
import time
from unittest.mock import patch
from urllib.request import Request, urlopen

from measure import CASES, get, prepare, score, worker
from fivewhys.desk.local_model import URL


def submit(url, engine="local"):
    body = json.dumps(dict(question=CASES[0]["question"], engine=engine)).encode()
    with urlopen(
        Request(url + "/desk/jobs", body, {"Content-Type": "application/json"}),
        timeout=5,
    ) as response:
        assert response.status == 202
        return json.load(response)["id"]


def wait_terminal(url, jid):
    deadline = time.monotonic() + 225
    while time.monotonic() < deadline:
        info = get(url + "/desk/jobs/" + jid)
        if info["finished_at"] is not None:
            return info
        time.sleep(0.25)
    raise TimeoutError(jid)


def main(output, replacement=False):
    received, release = threading.Event(), threading.Event()
    ids = []

    class Forward(BaseHTTPRequestHandler):
        def do_POST(self):
            data = self.rfile.read(int(self.headers["Content-Length"]))
            with urlopen(
                Request(URL, data, {"Content-Type": "application/json"}), timeout=60
            ) as response:
                raw = response.read()
            ids.append(json.loads(raw)["id"])
            if len(ids) == 1:
                received.set()
                release.wait(30)
            try:
                self.send_response(200)
                self.end_headers()
                self.wfile.write(raw)
            except (ConnectionResetError, BrokenPipeError):
                pass

    with tempfile.TemporaryDirectory() as folder, ExitStack() as stack:
        tmp = Path(folder)
        db = tmp / "jobs.db"
        prepare(db)
        proxy = ThreadingHTTPServer(("127.0.0.1", 0), Forward)
        stack.callback(proxy.server_close)
        threading.Thread(target=proxy.serve_forever, daemon=True).start()
        stack.callback(proxy.shutdown)
        stack.enter_context(
            patch.dict(
                os.environ,
                FIVEWHYS_LOCAL_MODEL_URL=f"http://127.0.0.1:{proxy.server_port}",
            )
        )
        log = stack.enter_context((tmp / "worker.log").open("w"))
        first, process = stack.enter_context(worker(db, log))
        victim = submit(first)
        assert received.wait(45)
        if not replacement:
            survivor, _ = stack.enter_context(worker(db, log))
        queued = submit(first, "rules")
        os.killpg(process.pid, signal.SIGKILL)
        process.wait()
        release.set()
        if replacement:
            survivor, _ = stack.enter_context(worker(db, log))
        control = wait_terminal(survivor, queued)
        expired = wait_terminal(survivor, victim)
        assert expired["error"] == "WorkerExpired" and control["status"] == "completed"
        assert score(CASES[0], get(survivor + "/desk/jobs/" + queued + "/result"))[
            "passed"
        ]
        assert len(ids) == 1
        retry = submit(survivor)
        done = wait_terminal(survivor, retry)
        assert score(CASES[0], get(survivor + "/desk/jobs/" + retry + "/result"))[
            "passed"
        ]
        with closing(sqlite3.connect(db)) as cx:
            histories = {
                j: [
                    s
                    for (s,) in cx.execute(
                        "SELECT state FROM transitions WHERE id=? ORDER BY rowid", (j,)
                    )
                ]
                for j in (victim, queued, retry)
            }
            assert cx.execute("SELECT count(*) FROM desk_jobs").fetchone()[0] == 3
        assert histories == {
            victim: ["running", "failed"],
            queued: ["running", "completed"],
            retry: ["running", "completed"],
        }
        assert len(set(ids)) == 2 and len(ids) == 2
        output.write_text(
            json.dumps(
                dict(
                    victim=expired,
                    control=control,
                    manual_retry=done,
                    states=histories,
                    real_model_response_ids=ids,
                    seconds_until_failure=expired["finished_at"]
                    - expired["started_at"],
                ),
                ensure_ascii=False,
                indent=2,
            )
            + "\n"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--replacement", action="store_true")
    args = parser.parse_args()
    main(args.output, args.replacement)
