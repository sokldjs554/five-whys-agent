"""Reproducible release manifest. Refresh explicitly in source control, never in the build."""
import hashlib
from pathlib import Path
import sys

root = Path(__file__).resolve().parents[2]
paths = set()
for pattern in (
    "src/**/*.py", "src/fivewhys/data/postmortems/*.md", "pyproject.toml",
    "README.md", "desk-demo/runs.json", "scale/ha/consumer.py", "scale/ha/gateway.mjs",
    "deploy/v20.1/backend/*.py", "deploy/v20.1/render-build.sh",
    "deploy/v21/backend/*.py", "deploy/v21/build.sh", "deploy/v21/manifest.py",
):
    found = set(root.glob(pattern))
    if not found or any(p.is_symlink() or not p.is_file() for p in found):
        raise SystemExit(f"Invalid release inputs for {pattern}")
    paths.update(found)
manifest = root / "deploy/v21/SHA256SUMS"
rows = "".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(root)}\n" for p in sorted(paths))
if sys.argv[1:] == ["--refresh"]:
    manifest.write_text(rows)
elif sys.argv[1:] or manifest.read_text() != rows:
    raise SystemExit("Release input mismatch. Review the source changes, refresh the manifest and rerun CI.")
print("Verified release inputs",len(paths))
