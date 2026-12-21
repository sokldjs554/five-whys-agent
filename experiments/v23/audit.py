"""Recompute experiment decisions in plain Python with the frozen router functions."""
import ast
from collections import Counter
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def logic():
    # Load only pure ranking code in CI so it never imports torch or downloads models.
    source = ast.parse((ROOT/"space/router.py").read_text(encoding="utf-8"))
    scope = {"LABELS":"ABC"}
    pure = [n for n in source.body if isinstance(n,ast.FunctionDef)
            and n.name in ("rank","evidence_kind","decide")]
    exec(compile(ast.Module(body=pure,type_ignores=[]), "router.py", "exec"), scope)
    return scope["decide"]


def audit():
    for line in (ROOT/"frozen.sha256").read_text().splitlines():
        digest, path = line.split()
        assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==digest
    cases=[s.split("\t") for s in (ROOT/"cases.tsv").read_text(encoding="utf-8").splitlines()]
    assert len(set(q for _,_,q in cases))==len(cases)==120
    assert Counter((s,l) for s,l,_ in cases)=={(s,l):n for s,n in [("dev",10),("test",30)] for l in "ABC"}
    bank = (ROOT/"space/examples.tsv").read_text(encoding="utf-8").splitlines()
    assert bank == [l+"\t"+q for s,l,q in cases if s=="dev"]
    test = {i:(l,q) for i,(s,l,q) in enumerate(cases,1) if s=="test"}
    original = json.loads((ROOT/"../v22/results/cpu.json").read_text(encoding="utf-8"))
    old = {f"old{i}":(l,q) for i,(l,q) in enumerate(zip(original["expected"],original["questions"]),1)}
    assert not set(q for _,q in old.values()).intersection(q for _,_,q in cases)
    decide = logic()
    weight = json.loads((ROOT/"space/frozen.json").read_text())["weight"]
    runs = []
    for rep in range(3):
        raw=json.loads((ROOT/f"results/test-cpu-{rep}.json").read_text(encoding="utf-8"))
        assert raw["device"]=="cpu" and [r["line"] for r in raw["rows"]]==[*test,*old]
        answers={}
        for r in raw["rows"]:
            line = r["line"]
            label,q=(test|old)[line]
            assert label==r["label"]
            for key in ["sim","logits","korean"]:
                assert len(r[key])==3 and all(math.isfinite(t) for t in r[key])
            answers[line]=decide(q,r,weight)
        runs.append(answers)
    methods=list(runs[0][31])
    report={}
    for name in methods:
        cm = {l:{x:0 for x in "ABC-"} for l in "ABC"}
        for i,(label,q) in test.items():
            x=runs[0][i][name]
            cm[label][x if x in "ABC" and len(x)==1 else "-"]+=1
        def counts(group):
            return [sum(run[i][name]==label for i,(label,_) in group.items()) for run in runs]
        report[name]=dict(correct=counts(test),old=counts(old),matrix_first=cm)
    final=runs[0]
    errors=[i for i,(l,q) in test.items() if final[i]["routed"]!=l]
    changes=Counter((final[i]["raw"]==l,final[i]["routed"]==l) for i,(l,q) in test.items())
    explicit=[i for i in test if final[i]["rule"]!="-"]
    return dict(methods=report,identical=runs[0]==runs[1]==runs[2],errors=errors,
                fixed=changes[False,True],regressed=changes[True,False],explicit=len(explicit),
                rule_mini=sum((final[i]["rule"] if i in explicit else final[i]["mini"])==l
                              for i,(l,q) in test.items()))


if __name__=="__main__":
    print(json.dumps(audit(),indent=2))
