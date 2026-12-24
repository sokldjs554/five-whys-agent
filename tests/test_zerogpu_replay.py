"""Run the actual graph and memory MCP server with public three-token decisions."""

import json
import runpy
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "deploy" / "verify-zerogpu.py"
RECORDS = ROOT / "experiments" / "v25-runtime" / "zerogpu"


def test_offline_cli():
    # -O ensures validation does not depend on Python assert statements.
    run = subprocess.run(
        [
            sys.executable,
            "-O",
            str(SCRIPT),
            "--offline",
            str(RECORDS),
            "gateway",
            "pool",
            "sql",
        ],
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    assert [line.split()[0] for line in run.stdout.splitlines()] == [
        "gateway",
        "pool",
        "sql",
    ]


@pytest.mark.parametrize(
    "path,value,field",
    [
        (("points", 0, "refs"), [999], "points"),
        (("points", 0, "refs"), [True], "points"),
        (("points", 0, "text"), "캐시 장애로 확정했습니다.", "points"),
        (("summary",), "추천 서비스 장애입니다.", "summary"),
        (("sources", 0, "raw"), "unrelated deployment", "sources"),
        (("sources", 2, "link"), "https://example.invalid", "sources"),
        (("steps", 0, "data", "model_usage", "choice"), "L99", "planner grammar"),
        (("steps", 1, "data", "input"), {"service": "foreign"}, "steps"),
        (("steps", 2, "data", "output"), [], "steps"),
        (("validatedCalls",), 4, "validatedCalls"),
        (("evidenceMetrics", "evidence_precision"), 0.01, "evidenceMetrics"),
    ],
)
def test_reject_inconsistent_record(monkeypatch, path, value, field):
    verifier = runpy.run_path(str(SCRIPT))
    monkeypatch.syspath_prepend(str(ROOT / "src"))
    monkeypatch.syspath_prepend(str(ROOT / "deploy" / "v21"))
    from backend import agent

    monkeypatch.setattr(agent, "REVISION", verifier["space_config"]()["REV"])
    row = json.loads((RECORDS / "gateway.json").read_text(encoding="utf-8"))
    obj = row["result"]
    for name in path[:-1]:
        obj = obj[name]
    obj[path[-1]] = value
    with pytest.raises(ValueError, match=field):
        verifier["validate"](row, "gateway")
