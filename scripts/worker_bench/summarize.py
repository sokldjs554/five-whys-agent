"""Reconcile each offered request and aggregate only like-for-like stages."""

from collections import Counter
import json
from pathlib import Path
import argparse

from measure import CASES, STAGES, COUNT, p95

EXPECTED = {c["id"]: c["expected_status"] for c in CASES}


def summarize(folder, pressure=False):
    repeats = (1,) if pressure else (1, 2, 3)
    settings = [(4, 1)] if pressure else STAGES
    count = 120 if pressure else COUNT
    accepted = set()
    model_ids = set()
    rows = []
    responses = Counter()
    for engine in ("rules", "local"):
        for workers in (1, 2, 4):
            runs = [
                json.loads((folder / f"{engine}-{workers}-{i}.json").read_text())
                for i in repeats
            ]
            for index, (rate, unit) in enumerate(settings):
                stages = [run["stages"][index] for run in runs]
                times = []
                jobs = []
                for stage in stages:
                    assert stage["rps"] == rate / unit
                    posts = stage["posts"]
                    assert [p["i"] for p in posts] == list(range(count))
                    ids = [p["id"] for p in posts if p["status"] == 202]
                    assert [j["id"] for j in stage["jobs"]] == ids
                    assert all(i not in accepted for i in ids) and len(set(ids)) == len(
                        ids
                    )
                    accepted.update(ids)
                    responses.update(p["status"] for p in posts)
                    jobs.extend(stage["jobs"])
                    times.append(
                        max(j["end"] for j in stage["jobs"]) - posts[0]["start"] / 1000
                    )
                for j in jobs:
                    assert (
                        j["same_id"]
                        and len(j["states"]) == 2
                        and j["states"][0] == "running"
                    )
                    assert j["states"][1] in ("completed", "withheld", "failed")
                    if j["usage"]:
                        rid = j["usage"]["request_id"]
                        assert rid not in model_ids
                        model_ids.add(rid)
                    expected_calls = int(
                        engine == "local" and EXPECTED[j["case"]] == "answered"
                    )
                    assert j["calls"] == expected_calls and bool(j["usage"]) == bool(
                        expected_calls
                    )
                events = sorted(
                    [(j["start"], 1) for j in jobs] + [(j["end"], -1) for j in jobs]
                )
                overlap = peak = 0
                for _, delta in events:
                    overlap += delta
                    peak = max(peak, overlap)
                assert peak <= workers
                complete = sum(j["states"][1] != "failed" for j in jobs)
                quality = sum(j["quality"] for j in jobs)
                rows.append(
                    dict(
                        engine=engine,
                        workers=workers,
                        rps=rate / unit,
                        accepted=len(jobs),
                        submitted=len(stages) * count,
                        http_429=sum(
                            p["status"] == 429 for s in stages for p in s["posts"]
                        ),
                        completed=complete,
                        quality_pass=quality,
                        answered=sum(j["states"][1] == "completed" for j in jobs),
                        withheld=sum(j["states"][1] == "withheld" for j in jobs),
                        peak_running=peak,
                        completed_per_min=60 * complete / sum(times),
                        quality_per_min=60 * quality / sum(times),
                        queue_p95=p95([j["queued_s"] for j in jobs]),
                        completion_p95=p95([j["total_s"] for j in jobs]),
                        planner_p95_ms=p95(
                            [j["usage"]["elapsed_ms"] for j in jobs if j["usage"]]
                        )
                        if engine == "local"
                        else None,
                        completion_p95_by_repeat=[s["completion_p95"] for s in stages],
                    )
                )
    return dict(
        http_status_counts=dict(responses),
        unique_accepted_ids=len(accepted),
        unique_model_responses=len(model_ids),
        rows=rows,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--pressure", action="store_true")
    args = parser.parse_args()
    folder = args.folder
    (folder / "summary.json").write_text(
        json.dumps(summarize(folder, args.pressure), indent=2) + "\n"
    )
