"""22 synthetic review cases. Inputs and expectations are fixed across revisions."""
import asyncio
import json
from pathlib import Path
import runpy

import pytest

from fivewhys.desk.engine import investigate
from fivewhys.desk.evidence import log_observation

ROOT = Path(__file__).resolve().parents[1]
LAB = runpy.run_path(str(ROOT / "tests/test_desk_engine.py"))
CASES = [json.loads(line) for line in
         (ROOT / "docs/desk/evidence-validation/before.jsonl").read_text(encoding="utf8").splitlines()]


@pytest.mark.parametrize("case", CASES, ids=[f"{i+1}-{c['kind']}" for i,c in enumerate(CASES)])
def test_evidence(case):
    sample, expected = case["sample"], case["expected"]
    if case["kind"] == "local-mcp":
        r = asyncio.run(investigate(sample))
        assert r["reason"] not in {"timeout", "invalid_plan", "tool_error"}
        logs = [x["input"] for x in r["plan"] if x["tool"] == "search_logs"]
        if expected is None:
            assert not logs and r["status"] == "withheld" and not r["citations"]
        else:
            assert len(logs) == 1 and logs[0]["service"] == expected
    elif case["kind"] == "log":
        row = dict(LAB["LOG"], service="api-gateway", message=sample)
        assert bool(log_observation(row)) is expected
    else:
        assert case["kind"] == "fixture"
        doc = dict(LAB["DOC"], text="요약\n" + sample)
        result = LAB["run"](_result_hook=lambda tool, rows:
                            [doc] if tool == "search_past_incidents" else rows)
        if expected:
            assert result["status"] == "answered"
        else:
            assert result["status"] == "withheld" and not result["citations"]
