"""Verify committed evidence without fetching models or writing to any service."""
import ast
from collections import Counter
import hashlib
import json
from pathlib import Path
import runpy

import pytest

ROOT = Path(__file__).resolve().parents[1]/"experiments/v23"


def read(path):
    return json.loads((ROOT/path).read_text(encoding="utf-8"))


def test_first_tool_evidence():
    r = runpy.run_path(str(ROOT/"audit.py"))["audit"]()
    assert r == read("results/summary.json")
    assert r["identical"]
    assert r["methods"]["raw"]["correct"] == [35]*3
    assert r["methods"]["korean"]["correct"] == [40]*3
    assert r["methods"]["routed"]["correct"] == [82]*3
    assert r["methods"]["routed"]["old"] == [4]*3
    assert r["fixed"] - r["regressed"] == 47


def test_fresh_predictions(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT))
    verifier = runpy.run_path(str(ROOT/"verify.py"))
    for row in (ROOT/"second.sha256").read_text().splitlines():
        digest, name = row.split()
        assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==digest
    items = verifier["labels"]()["fresh"]
    assert Counter(l for l,_ in items.values()) == dict(A=15,B=15,C=15)
    prior = {x.split("\t")[-1] for x in (ROOT/"cases.tsv").read_text(encoding="utf-8").splitlines()}
    assert len(prior | {q for l,q in items.values()})==165
    for i in range(3):
        rows = read(f"results/fresh-{i}.json")
        counts = verifier["verify_rows"](rows,items,True)
        assert counts["raw"]==17 and counts["korean"]==23
        assert counts["routed"]==counts["rule_mini"]==35
        with pytest.raises(ValueError):
            verifier["verify_rows"](rows[:-1],items,True)
        rows[0]["methods"]["raw"]="wrong"
        with pytest.raises(ValueError):
            verifier["verify_rows"](rows,items,True)


def test_notebook_matches_source():
    cells = read("FiveWhys_Routing_GPU.ipynb")["cells"]
    for cell in cells:
        src = "".join(cell["source"])
        if cell["cell_type"]=="code" and not src.startswith("%"):
            compile(src,"notebook","exec")
    assets = ast.literal_eval("".join(cells[4]["source"]).split(" = ",1)[1])
    assert set(assets)=={"fresh.tsv","cases.tsv","space/router.py","space/examples.tsv","space/frozen.json"}
    for name, data in assets.items():
        assert data==(ROOT/name).read_text(encoding="utf-8")


def test_paired_scores():
    f = runpy.run_path(str(ROOT/"feedback.py"))
    assert f["compare"]({(1,5):2,(3,4):2,(3,5):1,(4,4):5}) == read("results/paired-historical.json")
    assert f["matched"]([])["after"] is None
    row = dict(pair="local",before="5",after="1")
    assert f["matched"]([row])["decreased"]==1
    for invalid in ([row,row],[dict(row,pair=" ")],[dict(row,after="6")],[dict(row,name="extra")]):
        with pytest.raises(ValueError):
            f["matched"](invalid)


def test_gpu_result_checker_uses_every_row(monkeypatch):
    # Test fixture only. Exercise the verifier with stored CPU logits, not a GPU measurement.
    monkeypatch.syspath_prepend(str(ROOT))
    verifier = runpy.run_path(str(ROOT/"verify.py"))
    decide = runpy.run_path(str(ROOT/"audit.py"))["logic"]()
    names = ["cases.tsv","fresh.tsv","space/router.py","space/examples.tsv","space/frozen.json"]
    digests = {k:hashlib.sha256((ROOT/k).read_bytes()).hexdigest() for k in names}
    fixture = dict(metadata=dict(gpu="TEST",cuda="TEST",dtype="torch.float16",sha256=digests),runs=[])
    for split,items in verifier["labels"]().items():
        for rep in range(3):
            raw = (read(f"results/test-cpu-{rep}.json")["rows"][:90] if split=="test"
                   else read(f"results/fresh-{rep}.json"))
            for row in raw:
                methods = decide(items[row["line"]][1],row,0.2)
                methods["rule_mini"] = methods["mini"] if methods["rule"]=="-" else methods["rule"]
                row["methods"] = methods
            scores = verifier["verify_rows"](raw,items)
            fixture["runs"].append(dict(split=split,repeat=rep,correct=scores,seconds=1,rows=raw))
    assert len(verifier["gpu_report"](fixture)["runs"])==6
    fixture["runs"][0]["correct"]["raw"]+=1
    with pytest.raises(ValueError, match="summary"):
        verifier["gpu_report"](fixture)
    fixture["runs"].pop()
    with pytest.raises(ValueError, match="repetitions"):
        verifier["gpu_report"](fixture)


def test_kvm_records():
    data=(ROOT/"results/k3s-50739718845.txt").read_text().splitlines()
    assert len([s for s in data if s.startswith("fw") and " Ready " in s])==3
    assert len([s for s in data if s.startswith("pod/") and "1/1" in s and "Running" in s])==12
    record=json.loads("\n".join(data[data.index("{"):data.index("}")+1]))
    assert set(record["pods"].values())=={"fw0","fw1","fw2"}
    answer=record["probe"]
    assert answer["status"]=="answered" and answer["commits"]==answer["calls"]==1
    assert answer["tokens"]>0 and "change:2" in answer["refs"]


def test_prompt_challenge():
    for line in (ROOT/"challenge.sha256").read_text().splitlines():
        digest,name=line.split()
        assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==digest
    dev = [json.loads(line) for line in (ROOT/"results/prompts.jsonl").read_text().splitlines()]
    y = [r.split("\t")[0] for r in (ROOT/"space/examples.tsv").read_text().splitlines()]

    def choice(values):
        return "ABC"[max(range(3), key=values.__getitem__)]

    assert [sum(choice(v)==l for v,l in zip(d["rows"],y,strict=True)) for d in dev]==[16,17,12]
    cases = [line.split("\t") for line in (ROOT/"challenge.tsv").read_text(encoding="utf-8").splitlines()]
    assert Counter(l for l,_ in cases)==dict(A=15,B=15,C=15)
    decide = runpy.run_path(str(ROOT/"audit.py"))["logic"]()
    for i in range(3):
        rows = read(f"results/challenge-{i}.json")
        for n,((l,q),r) in enumerate(zip(cases,rows,strict=True),1):
            assert n==r["line"] and r["label"]==l
            expected=decide(q,r,0.2)
            expected["description"]=choice(r["description_logits"])
            expected["rule_mini"]=expected["mini"] if expected["rule"]=="-" else expected["rule"]
            assert expected==r["methods"]


def test_kvm_pause_resume():
    lines = (ROOT/"results/k3s-50742578446.txt").read_text().splitlines()
    start = json.loads("\n".join(lines[lines.index("{"):lines.index("}")+1]))
    probes = [start["probe"]]
    for rep in range(1,4):
        cycle = [s.split(" ",1)[1] for s in lines if s.startswith(f"cycle={rep} ")]
        assert len(cycle)==6 and cycle[0]=="node=fw2 pause" and cycle[1].startswith("state=Unknown ")
        during = json.loads(cycle[2].removeprefix("during="))
        assert any(during["worker"].startswith(pod+"-") and n=="fw0" for pod,n in start["pods"].items())
        after,seconds = cycle[5].removeprefix("after=").split(" verified_s=")
        assert 0<int(cycle[3].split("=")[1])<=int(cycle[4].split("=")[1])<=int(seconds)
        probes.extend((during,json.loads(after)))
    assert len(probes)==7
    for row in probes:
        assert row["calls"]==row["commits"]==row["attempts"]==1
        assert row["status"]=="answered" and row["tokens"]>0
        assert row["refs"]==start["probe"]["refs"]


def test_public_gpu_evidence_and_quota_checkpoint(tmp_path):
    # Replay the three recorded replies locally. CI never spends public GPU quota.
    check = runpy.run_path(str(ROOT/"smoke.py"))["check"]
    data = read("results/zerogpu.json")
    assert data["space"]=="ghqrh/five-whys-router"
    assert data["hardware"]["current"].startswith("zero-")
    assert [r["case"] for r in data["requests"]]==[1,2,3]
    assert [r["result"]["selected"] for r in data["requests"]]==["로그 조회","변경 이력","과거 보고서"]
    assert all(r["elapsed_ms"]>=r["result"]["model_pair_ms"]>0 for r in data["requests"])
    question_set = read("../v22/results/cpu.json")["questions"]
    err = (ROOT/"results/zerogpu-error.txt").read_text()
    assert "exceeded your ZeroGPU" in err

    class Replay:
        def submit(self, q, api_name):
            assert api_name==data["endpoint"]
            self.index=question_set.index(q)
            return self

        def result(self, timeout):
            if self.index==3:
                raise RuntimeError(err)
            return data["requests"][self.index]["result"]

    dest=tmp_path/"partial.jsonl"
    with dest.open("x",encoding="utf-8") as out, pytest.raises(RuntimeError,match="ZeroGPU"):
        check(Replay(),enumerate(question_set,1),True,out)
    saved = [json.loads(x) for x in dest.read_text(encoding="utf-8").splitlines()]
    assert [s["case"] for s in saved]==[1,2,3,4]
    assert [s["result"] for s in saved[:3]]==[r["result"] for r in data["requests"]]
    assert saved[3]["error"]=="quota" and "result" not in saved[3]
    with pytest.raises(ValueError,match="device"):
        check(Replay(),[(1,question_set[0])],False)
