"""Recompute evidence counts from synthetic data. No access to live endpoints."""
from pathlib import Path
import json

def read(name):
    return [json.loads(line) for line in Path(__file__).with_name(name+'.jsonl').read_text().splitlines()]

old,new=read("before"),read("after")
assert len(old)==len(new)==22
for x,y in zip(old,new):
    for k in ("sample","expected","kind"):
        assert x[k]==y[k]
    assert y["expected"]==y["actual"]
print('22 probes', [sum(q["expected"]==q["actual"] for q in items) for items in [old,new]])
a,b=read("baseline"),read("candidate")
assert len(a)==len(b)==8
for previous,current in zip(a,b):
    assert previous["question"]==current["question"]
    result=current["result"]
    if result['modelCalls']:
        assert result["revision"].startswith("af7c8f0")
    print(current['question'],result["status"],[s['key'] for s in result['sources']])
print('Qwen calls', [sum(q['result']['modelCalls'] for q in items) for items in [a,b]])
checks=read("public")
assert len(checks)==2
for i,row in enumerate(checks):
    assert row["category_key"]=="dev" and row["runnerVersion"]=="V20.1"
    assert row["revision"].startswith("af7c8f0") and row["modelCalls"]==1
    assert row["partial"]==bool(i) and ("log:1913" in row["refs"])==bool(not i)
    print(row["sample"],row["duration"],row["partial"],row["refs"])
