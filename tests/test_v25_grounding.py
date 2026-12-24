"""Replay a saved synthetic Qwen tool response through the actual V25 renderer."""
import copy
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from experiments.v25.grounding import problems, records

PACK = Path(__file__).resolve().parents[1] / "experiments" / "v25"


@pytest.fixture(scope="module")
def replay(tmp_path_factory):
    folder = tmp_path_factory.mktemp("v25")
    for path in ["v24", "v25"]:
        shutil.copytree(PACK / path, folder / path)
    for path in ["preflight.mjs", "worker-example.json", "evaluate.mjs"]:
        shutil.copy(PACK / path, folder)
    subprocess.run([sys.executable, str(PACK / "index.py")], cwd=folder, check=True)
    index = folder / "v25/index25.mjs"
    assert hashlib.sha256(index.read_bytes()).hexdigest() == (PACK / "index.sha256").read_text().split()[0]
    render = """
    import fs from 'node:fs';
    import {preflight} from './preflight.mjs';
    import {plan25,finish25} from './v25/insight.mjs';
    const question='주문 장애 504 원인을 5 Whys로 분석하고 시간순 타임라인도 보여 줘.';
    const plan=plan25(question,preflight(question));
    const raw=JSON.parse(fs.readFileSync('worker-example.json'));
    console.log(JSON.stringify(finish25(plan,raw)));
    """
    result = subprocess.check_output(["node", "--input-type=module", "-e", render], cwd=folder)
    return folder, json.loads(result), records(index)


def test_saved_worker_response(replay):
    _, answer, originals = replay
    assert problems(answer, originals) == []
    # Reordering the bibliography is allowed if the inline references move too.
    reordered = copy.deepcopy(answer)
    reordered["sources"].reverse()
    for p in reordered["points"]:
        p["refs"] = [len(reordered["sources"]) + 1 - n for n in p["refs"]]
    assert problems(reordered, originals) == []


def corrupt(answer, case):
    changed = copy.deepcopy(answer)
    points = changed["points"]
    if case == "swap":
        points[0]["refs"] = points[5]["refs"]
    elif case == "missing":
        points[1]["refs"] = points[1]["refs"][:1]
    elif case == "repeat":
        points[2] = points[0]
    elif case == "certainty":
        points[3]["text"] = points[3]["text"].replace("가설", "확정")
    elif case == "warning":
        points[7]["refs"] = points[8]["refs"]
    elif case == "clock":
        points[9]["text"] = "14:04:31" + points[9]["text"][8:]
    elif case == "body":
        changed["sources"][0]["raw"] = "unrelated log line"
    else:
        raise ValueError(case)
    return changed


CASES = {
    "swap": "why 1 references",
    "missing": "why 2 references",
    "repeat": "why 3 order",
    "certainty": "why 4 uncertainty",
    "warning": "log:1749 references",
    "clock": "log:1838 time",
    "body": "original log:1913",
}


@pytest.mark.parametrize("case", CASES)
def test_wrong_claim_is_flagged(replay, case):
    _, answer, originals = replay
    assert CASES[case] in problems(corrupt(answer, case), originals)


def test_frozen_rubric_blind_spots(replay, tmp_path):
    # Feed final answers directly into a temporary copy of the frozen scorer.
    # No change to the historical rubric or to the application's renderer.
    source, answer, _ = replay
    folder = tmp_path / "scorer"
    shutil.copytree(source, folder)
    script = folder / "evaluate.mjs"
    assert hashlib.sha256(script.read_bytes()).hexdigest() in (PACK / "fixed.sha256").read_text()
    (folder / "v25/insight.mjs").write_text(
        "export const plan25=()=>({}), finish25=(_,result)=>result;"
    )
    tests = [["why" if k not in ("clock", "warning") else "timeline", k] for k in CASES]
    (folder / "audit.json").write_text(json.dumps(tests))
    (folder / "audit-v25.raw").write_text(json.dumps([corrupt(answer, k) for k in CASES]))
    subprocess.run(["node", "evaluate.mjs", "v25", "score", "audit"], cwd=folder, check=True)
    scores = json.loads((folder / "audit-v25.scores.json").read_text())
    assert len(scores) == len(CASES)
    assert all(row["pass"] for row in scores)
