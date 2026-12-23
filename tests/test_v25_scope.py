"""Run the release delta on the pinned synthetic fixture, offline."""
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

from experiments.v25.grounding import problems, records

LAB = Path(__file__).resolve().parents[1] / "experiments" / "v25-runtime"
V25 = LAB.parent / "v25"


def test_plan_cache_scope():
    subprocess.run([sys.executable, "check.py"], cwd=LAB, check=True)


def test_release_guards_and_example(tmp_path):
    shutil.copytree(V25 / "v25", tmp_path / "v25")
    shutil.copy(LAB / "brief.mjs", tmp_path / "v25")
    shutil.copy(V25 / "preflight.mjs", tmp_path)
    subprocess.run([sys.executable, str(V25 / "index.py")], cwd=tmp_path, check=True)
    index = tmp_path / "v25" / "index25.mjs"
    assert hashlib.sha256(index.read_bytes()).hexdigest() == (V25 / "index.sha256").read_text().split()[0]
    example = json.loads((LAB / "example.json").read_text())
    assert not problems(example, records(index))
    subprocess.run(["patch", "-p1", "-i", str(LAB / "scope.patch")], cwd=tmp_path, check=True)
    subprocess.run(["node", "--input-type=module"], input=(LAB / "guards.mjs").read_bytes(),
                   cwd=tmp_path, check=True)
