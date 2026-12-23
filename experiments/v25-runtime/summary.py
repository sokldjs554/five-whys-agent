"""Check published records. The burst experiment starts with 12 ready jobs."""
import json
import math
import statistics
import sys
from pathlib import Path


def pct(values, p):
    return sorted(values)[math.ceil(p*len(values))-1]


def summarize(records, burst):
    sizes = {"burst": 12} if burst else {"cases": 30, "unseen": 12, "probe": 10}
    expected = {(k, n, r) for k, size in sizes.items() for n in range(1,size+1) for r in (1,2,3)}
    assert len(records) == 2*len(expected)
    for mode in ("base", "reuse"):
        group = [x for x in records if x["mode"] == mode]
        assert {(x["dataset"],x["item"],x["repeat"]) for x in group} == expected
        live = [x for x in group if not x["scope"]]
        assert len(live) == (36 if burst else 90)
        assert all(x["dispatch"]=="redis-streams" and x["calls"] + x["hit"] == 1
                   and x["tools"] > 0 and x["search"] > 0 for x in live)
        assert all(x["calls"] == x["hit"] == 0 for x in group if x["scope"])
        ms = [x["ms"] for x in live]
        print(mode, "n",len(ms),"calls",sum(x["calls"] for x in live),"hits",sum(x["hit"] for x in live),
              "tools",sum(x["tools"] for x in live),"mean",round(statistics.mean(ms),2),
              "p95",pct(ms,.95),"sum_s",round(sum(ms)/1000,3))
        if burst:
            end = []
            for rep in (1,2,3):
                batch = [x for x in live if x["repeat"] == rep]
                assert [x["item"] for x in batch] == list(range(1,13))
                finish = 0
                for record in batch:
                    finish += record["ms"]
                    end.append(finish)
                print("batch",rep,"service_s",round(finish/1000,3))
            print("serialized queued p95 ms",round(pct(end,.95),2))


if __name__ == "__main__":
    summarize([json.loads(x) for x in Path(sys.argv[1]).read_text().splitlines()], "--burst" in sys.argv)
