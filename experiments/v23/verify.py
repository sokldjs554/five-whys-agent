"""Verify the saved CPU follow-up or a downloaded GPU notebook result without torch."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from math import isfinite
from audit import logic, ROOT


def labels():
    main = {i:(l,q) for i,(s,l,q) in enumerate((x.split("\t") for x in
            (ROOT/"cases.tsv").read_text(encoding="utf-8").splitlines()),1) if s=="test"}
    second = {i:tuple(x.split("\t")) for i,x in enumerate(
              (ROOT/"fresh.tsv").read_text(encoding="utf-8").splitlines(),1)}
    if len(main)!=90 or len(second)!=45:
        raise ValueError("incorrect split sizes")
    return {"test":main,"fresh":second}


def verify_rows(rows, items, readout=False):
    decide = logic()
    weight = json.loads((ROOT/"space/frozen.json").read_text())["weight"]
    if [r["line"] for r in rows]!=list(items):
        raise ValueError("missing, duplicated or reordered data")
    counts=Counter()
    for r in rows:
        label,q=items[r["line"]]
        for key in ["korean","logits","sim"]+(["readout"] if readout else []):
            if len(r[key])!=3 or not all(isfinite(v) for v in r[key]):
                raise ValueError("invalid score vector")
        m=decide(q,r,weight)
        m["rule_mini"]=m["mini"] if m["rule"]=="-" else m["rule"]
        if readout:
            m["probe"]="ABC"[max(range(3),key=r["readout"].__getitem__)]
            m["rule_probe"]=m["probe"] if m["rule"]=="-" else m["rule"]
        if r["methods"]!=m or label!=r["label"]:
            raise ValueError("decision or label mismatch")
        for name,x in m.items():
            counts[name]+=int(x==label)
    return dict(counts)


def gpu_report(report):
    meta=report["metadata"]
    if not meta["gpu"] or not meta["cuda"] or meta["dtype"]!="torch.float16":
        raise ValueError("GPU metadata missing")
    for path in ["cases.tsv","fresh.tsv","space/router.py","space/examples.tsv","space/frozen.json"]:
        if meta["sha256"][path]!=hashlib.sha256((ROOT/path).read_bytes()).hexdigest():
            raise ValueError("experiment inputs differ")
    splits=labels()
    order=[(k,n) for k in splits for n in (0,1,2)]
    if [(r["split"],r["repeat"]) for r in report["runs"]]!=order:
        raise ValueError("expected exactly three repetitions per split")
    result=[]
    for r in report["runs"]:
        scores=verify_rows(r["rows"],splits[r["split"]])
        if scores!=r["correct"] or not 0<r["seconds"]<float("inf"):
            raise ValueError("invalid summary")
        result.append(dict(split=r["split"],repeat=r["repeat"],correct=scores,seconds=r["seconds"]))
    return dict(gpu=meta["gpu"],runs=result)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--gpu",type=Path)
    opts=p.parse_args()
    if opts.gpu:
        print(json.dumps(gpu_report(json.loads(opts.gpu.read_text(encoding="utf-8"))),indent=2))
    else:
        for i in range(3):
            rows=json.loads((ROOT/f"results/fresh-{i}.json").read_text(encoding="utf-8"))
            print(i, verify_rows(rows,labels()["fresh"],True))
