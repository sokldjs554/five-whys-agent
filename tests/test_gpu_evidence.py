"""Check recorded data and arithmetic in CPU CI. No model downloads or GPU needed."""
import json
from pathlib import Path
import runpy
from xml.etree import ElementTree

import pytest

LAB = Path(__file__).resolve().parents[1] / "experiments" / "v22"
REPORT = runpy.run_path(str(LAB / "gpu_report.py"))
RESULTS = LAB / "results"


def source():
    return json.loads((RESULTS / "colab-t4.json").read_text(encoding="utf-8"))


def test_published_results_match_measurements():
    rows = REPORT["summarize"](source())
    assert rows == json.loads((RESULTS / "colab-t4-summary.json").read_text())
    assert [r["ratio"] for r in rows] == [19.86, 56.73, 5.66, 10.64]
    assert rows[1]["cuda"]["correct"] == rows[1]["cpu"]["correct"] == [2, 2, 2]
    svg = REPORT["chart"](rows)
    ElementTree.fromstring(svg)
    assert svg == (RESULTS / "colab-t4.svg").read_text(encoding="utf-8")


def test_warmup_is_excluded_and_outlier_retained():
    data = source()
    runs = data["profiles"][1]["runs"]
    runs[0]["http_ms"] = 99999
    rows = REPORT["summarize"](data)
    assert rows[0]["cuda"]["http_ms"] == 40.703
    assert rows[1]["cpu"]["max_ms"] == 6182.508


@pytest.mark.parametrize("fault", ["missing", "duplicate", "score", "norm", "device", "revision"])
def test_reject_invalid_recording(fault):
    data = source()
    cpu, gpu, _, enc = data["profiles"]
    if fault == "missing":
        gpu["runs"].pop()
    elif fault == "duplicate":
        gpu["runs"][-1] = gpu["runs"][-2]
    elif fault == "score":
        gpu["runs"][-1]["correct"] = 4
    elif fault == "norm":
        enc["runs"][1]["norms"] = [0.0]
    elif fault == "device":
        data["gpu"] = None
    elif fault == "revision":
        cpu["revision"] = "unmatched"
    with pytest.raises(ValueError):
        REPORT["summarize"](data)
