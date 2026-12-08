"""Summarize a dedicated desk pilot from Uvicorn access logs and its job database."""
import argparse
from collections import Counter
from contextlib import closing
import json
import math
from pathlib import Path
import re
import sqlite3

# Uvicorn's default, uncoloured access format. Match only the submission route.
POST = re.compile(r' - "POST /desk/jobs(?:\?[^ "]+)? HTTP/[\d.]+" (\d{3})(?:\s|$)')


def percentile95(values):
    if not values:
        return None
    return round(sorted(values)[math.ceil(0.95 * len(values)) - 1] * 1000, 2)


def summarize(db, logs, start, end):
    if not (math.isfinite(start) and math.isfinite(end) and start < end):
        raise ValueError("Start and end must delimit a positive observation window.")
    paths = [path.resolve() for path in logs]
    if len(set(paths)) != len(paths):
        raise ValueError("Supply each worker log only once.")
    http = Counter()
    for path in paths:
        with path.open() as lines:
            for line in lines:
                match = POST.search(line)
                if match:
                    http[match[1]] += 1
    states = Counter()
    queue, completion = [], []
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        for state, created, started, finished in conn.execute(
            "SELECT status,created_at,started_at,finished_at FROM desk_jobs"
        ):
            stamps = [start, created, *(t for t in (started, finished) if t is not None), end]
            if stamps != sorted(stamps):
                raise ValueError("A job timestamp lies outside the window or is out of order.")
            states[state] += 1
            if started is not None:
                queue.append(started - created)
            if state in {"completed", "withheld"}:
                completion.append(finished - created)
    if http["202"] != states.total():
        raise ValueError("HTTP 202 count differs from stored jobs. Check database and log coverage.")
    attempts = http.total()
    return {
        "start_unix": start, "end_unix": end, "seconds": round(end - start, 3),
        "submitted_http": attempts, "http_status_counts": dict(sorted(http.items())),
        "accepted_fraction": http["202"] / attempts if attempts else None,
        "http_429_fraction": http["429"] / attempts if attempts else None,
        "job_status_counts": dict(sorted(states.items())),
        "result_jobs_per_second": round(len(completion) / (end - start), 4),
        "queue_wait_ms_p95": percentile95(queue), "started_jobs": len(queue),
        "completion_ms_p95": percentile95(completion), "result_jobs": len(completion),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--access-log", required=True, type=Path, nargs="+")
    parser.add_argument("--start", required=True, type=float, help="Observation start, Unix seconds")
    parser.add_argument("--end", required=True, type=float, help="Observation end, Unix seconds")
    args = parser.parse_args()
    try:
        print(json.dumps(summarize(args.db, args.access_log, args.start, args.end), indent=2))
    except (OSError, ValueError, sqlite3.Error) as exc:
        parser.exit(1, f"{exc}\n")
