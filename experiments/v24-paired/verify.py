"""Audit published V21/V24 counts, or aggregate an already validated private join."""
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIELDS = ("helpfulness", "accuracy", "relevance", "clarity", "next_steps")
KINDS = ("answered", "partial", "held")
SCALE = range(1, 6)


def aggregate(rows):
    """Accept normalized measurements only. Output contains no row-level records."""
    assert len(rows) == 20
    for row in rows:
        assert row["before"] in SCALE and len(row["scores"]) == len(FIELDS)
        assert all(x in SCALE for x in row["scores"])
        assert row["split"] in {"holdout", "improve"}
        for key in ("old", "new"):
            job = row[key]
            assert job["kind"] in KINDS and job["latency"] >= 0
            if job["calls"]:
                assert 0 <= job["queue"] <= job["latency"]

    def transitions(group):
        return [[sum(r["before"] == a and r["scores"][0] == b for r in group)
                 for b in SCALE] for a in SCALE]

    def phase(key):
        js = [r[key] for r in rows]
        models = [j for j in js if j["calls"]]
        shared = [r[key] for r in rows if r["old"]["calls"] and r["new"]["calls"]]
        ms = sorted(j["latency"] for j in js)
        return {
            "outcomes": {k: sum(j["kind"] == k for j in js) for k in KINDS},
            "cached": sum(j["cache"] for j in js),
            "calls": sum(j["calls"] for j in js),
            "jobs_with_model": len(models),
            "sum_ms": sum(ms),
            "p50_ms": ms[math.ceil(len(ms)*0.50)-1],
            "p95_ms": ms[math.ceil(len(ms)*0.95)-1],
            "over_30s": sum(t > 30000 for t in ms),
            "model_path_sum_ms": sum(j["latency"] for j in models),
            "paired_model_jobs": len(shared),
            "paired_total_ms": sum(j["latency"] for j in shared),
            "paired_queue_ms": sum(j["queue"] for j in shared),
            "paired_work_ms": sum(j["latency"]-j["queue"] for j in shared),
        }

    return {
        "transition": transitions(rows),
        "scores": {k: [sum(r["scores"][i] == n for r in rows) for n in SCALE]
                   for i, k in enumerate(FIELDS)},
        "split": {key: stats(transitions([r for r in rows if r["split"] == key]))
                  for key in ("improve", "holdout")},
        "summary_or_points_changed": sum(r["changed"] for r in rows),
        "v21": phase("old"), "v24": phase("new")
    }


def stats(matrix):
    entries = [(i, j, matrix[i-1][j-1]) for i in SCALE for j in SCALE]
    return {
        "n": sum(n for i, j, n in entries),
        "before": sum(i*n for i, j, n in entries),
        "after": sum(j*n for i, j, n in entries),
        "up": sum(n for i, j, n in entries if j > i),
        "same": sum(n for i, j, n in entries if j == i),
        "down": sum(n for i, j, n in entries if j < i)
    }


def audit(data):
    matrix = data["transition"]
    assert len(matrix) == 5 and all(len(row) == 5 for row in matrix)
    assert all(type(n) is int and n >= 0 for row in matrix for n in row)
    totals = stats(matrix)
    assert totals["n"] == 20
    assert totals == {k: sum(g[k] for g in data["split"].values()) for k in totals}
    assert [sum(col) for col in zip(*matrix)] == data["scores"]["helpfulness"]
    print("paired", totals)
    print("baseline", totals["before"]/20, "delta", (totals["after"]-totals["before"])/20)
    for k in FIELDS:
        counts = data["scores"][k]
        assert len(counts) == 5 and sum(counts) == 20
        print(k, sum(n*v for n, v in zip(counts, SCALE))/20)
    for key in ("v21", "v24"):
        d = data[key]
        assert sum(d["outcomes"].values()) == 20
        assert 0 <= d["p50_ms"] <= d["p95_ms"]
        assert d["paired_total_ms"] == d["paired_work_ms"] + d["paired_queue_ms"]
        assert d["paired_model_jobs"] <= d["jobs_with_model"] <= d["calls"]
        print(key, "mean s", d["sum_ms"]/20000, "p95 s", d["p95_ms"]/1000)
    assert data["v21"]["paired_model_jobs"] == data["v24"]["paired_model_jobs"]
    n = totals["up"] + totals["down"]
    tail = sum(math.comb(n, i) for i in range(min(totals["up"], totals["down"])+1))
    print("two-sided sign test, ties excluded", min(1, 2*tail/(2**n)))


if __name__ == "__main__":
    if sys.argv[1:] == ["--aggregate"]:
        print(json.dumps(aggregate(json.load(sys.stdin)), indent=2))
    else:
        audit(json.loads((HERE / "aggregates.json").read_text()))
