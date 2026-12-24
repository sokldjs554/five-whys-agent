"""Recompute per-repeat results from the published per-item scores."""
import json
from pathlib import Path

root = Path(__file__).resolve().parent
for name in ("cases", "unseen", "probe"):
    items = json.loads((root / f"{name}.json").read_text())
    for version in ("v24", "v25"):
        for folder in (["initial", "."] if version == "v25" and name == "unseen" else ["."]):
            for n in range(1, 4):
                file = root / folder / f"{name}-{version}-{n}.json"
                rows = json.loads(file.read_text())
                assert [(r["case"], r["kind"]) for r in rows] == [
                    (i, item[0]) for i, item in enumerate(items, 1)
                ]
                missed = [r["case"] for r in rows if not r["pass"]]
                print(file.relative_to(root), f"{len(rows)-len(missed)}/{len(rows)}",
                      "calls", sum(r["calls"] for r in rows),
                      "unused", sum(r["unused"] for r in rows), "failed", missed)
