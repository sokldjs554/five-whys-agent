"""Run from experiments/v22. Keep the research corpus outside the checkout."""
import csv
import hashlib
import json
import statistics
import sys
import time
import urllib.request
from pathlib import Path

from fivewhys.store.db import LogStore
from fivewhys.rag.vectorstore import VectorStore
from fivewhys.rag.embedder import HashingEmbedder
from fivewhys.rag.retriever import HybridRetriever
from fivewhys.rag.chunker import Chunk
from guard import FamilyGuard, numeric, key

REV = "dd61d0952749ee7963bde24220d1be5ede023033"
SETS = {"reference": ["BGL","Apache","Linux","Thunderbird"],
        "extra": ["HPC","Hadoop","OpenStack","Zookeeper"]}


def prepare(directory, names):
    checks = dict(reversed(line.split()) for line in Path("inputs.sha256").read_text().splitlines())
    train, test = {}, {}
    for name in names:
        path = directory / (name + ".csv")
        if not path.exists():
            url = f"https://raw.githubusercontent.com/logpai/loghub/{REV}/{name}/{name}_2k.log_structured.csv"
            with urllib.request.urlopen(url, timeout=45) as r:
                path.write_bytes(r.read())
        if hashlib.sha256(path.read_bytes()).hexdigest() != checks[path.name]:
            raise ValueError("Unexpected input checksum: "+name)
        with path.open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        assert len(rows) == 2000
        for i, row in enumerate(rows):
            t = row["Content"]
            if key(t):
                bucket = train if i < 1600 else test
                bucket.setdefault(key(t), ((name, row["EventId"]), t, row["LineId"]))
    return list(train.values()), [v for k,v in test.items() if k not in train]


def measure(train, test):
    emb = HashingEmbedder()
    engine = HybridRetriever(LogStore(), emb, VectorStore(emb.dim))
    engine.index_chunks([Chunk(doc=str(i),section="log",text=t) for i,(_,t,_) in enumerate(train)])
    guard = FamilyGuard((family,t) for family,t,_ in train)
    signatures = [numeric(t) for _,t,_ in train]
    families = {family for family,_,_ in train}
    output, latency, cost = [], [], []
    for family,t,line in test:
        start = time.perf_counter_ns()
        hits = [int(x.doc) for x in engine.search(t,k=5,candidates=20)]
        mid = time.perf_counter_ns()
        selected = guard.choose(t,hits)
        end = time.perf_counter_ns()
        latency.append((mid-start)/1e6)
        cost.append((end-mid)/1e6)
        sig = numeric(t)
        num = next((i for i in hits if signatures[i] == sig),None)
        def decision(i):
            if i is None:
                return "-"
            return "ok" if train[i][0] == family else "err"
        output.append([family[0],line,int(family in families),decision(hits[0] if hits else None),
                       decision(num),decision(selected)])
    return output, dict(retrieval_p50_ms=round(statistics.median(latency),4),
                        guard_p50_ms=round(statistics.median(cost),4))


def main(directory):
    directory.mkdir(parents=True,exist_ok=True)
    Path("results").mkdir(exist_ok=True)
    results = {}
    for panel,names in SETS.items():
        train,test = prepare(directory,names)
        runs = [measure(train,test) for _ in range(3)]
        rows = runs[0][0]
        assert all(r == rows for r,_ in runs)
        with open("results/"+panel+".csv","w",newline="") as f:
            w = csv.writer(f,lineterminator="\n")
            w.writerow(["dataset","line","known","nearest","numeric","family"])
            w.writerows(rows)
        counts = {}
        for group in ["all"]+names:
            items = [r for r in rows if group in ("all", r[0])]
            known = [r for r in items if r[2]]
            counts[group] = {"known":len(known), "unknown":len(items)-len(known)}
            for i,m in enumerate(["nearest","numeric","family"],3):
                counts[group][m] = dict(correct=sum(r[i]=="ok" for r in known),
                    wrong=sum(r[i]=="err" for r in known), abstained=sum(r[i]=="-" for r in known),
                    false_accept=sum(r[i]!="-" for r in items if not r[2]))
        results[panel] = dict(training=len(train),timings=[x[1] for x in runs],counts=counts)
        print(panel, counts["all"],flush=True)
    Path("results/loghub.json").write_text(json.dumps(results,indent=2)+"\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
