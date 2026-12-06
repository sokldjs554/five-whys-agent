"""Measure completed-result GETs with no simultaneous inquiry submissions."""

from contextlib import ExitStack
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from crash import submit, wait_terminal
from measure import HERE, prepare, worker, p95


def main(output):
    rows = []
    for n in (1, 2, 4):
        with tempfile.TemporaryDirectory() as folder, ExitStack() as stack:
            tmp = Path(folder)
            db = tmp / "jobs.db"
            prepare(db)
            log = stack.enter_context((tmp / "server.log").open("w"))
            urls = [stack.enter_context(worker(db, log))[0] for _ in range(n)]
            job_id = submit(urls[0], "rules")
            assert wait_terminal(urls[0], job_id)["status"] == "completed"
            endpoints = [url + "/desk/jobs/" + job_id + "/result" for url in urls]
            for repeat in range(3):
                for rate in (10, 30, 60):
                    data = tmp / "results.log"
                    data.unlink(missing_ok=True)
                    env = {
                        **os.environ,
                        "K6_NO_USAGE_REPORT": "true",
                        "URLS": json.dumps(endpoints),
                        "RATE": str(rate),
                        "JOB_ID": job_id,
                    }
                    subprocess.run(
                        [
                            "k6",
                            "run",
                            "--quiet",
                            "--log-format",
                            "raw",
                            "--console-output",
                            str(data),
                            str(HERE / "reads.js"),
                        ],
                        check=True,
                        env=env,
                        stdout=subprocess.DEVNULL,
                    )
                    requests = [
                        json.loads(line) for line in data.read_text().splitlines()
                    ]
                    assert {r["i"] for r in requests} == set(range(3 * rate))
                    rows.append(
                        dict(
                            workers=n,
                            repeat=repeat + 1,
                            rate=rate,
                            count=len(requests),
                            valid=sum(r["valid"] for r in requests),
                            p95_ms=p95([r["ms"] for r in requests]),
                            requests=requests,
                        )
                    )
    output.write_text(json.dumps(rows, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
