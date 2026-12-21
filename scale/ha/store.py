"""Copy an allowlist from a downloaded *synthetic* Actions artifact. Never include container logs."""
import sys, json, shutil,re
from pathlib import Path
src=Path(sys.argv[1])
dest=Path("ha/results")/sys.argv[2]
dest.mkdir(exist_ok=True,parents=True)
names="""events.jsonl availability.jsonl resources.jsonl events.txt transitions.txt node-changes.txt nodes.txt
before.txt build.txt final.txt v19-state.txt v20-state.txt v19.jsonl v20.jsonl v19-pacing.jsonl v20-pacing.jsonl cold-limit.jsonl limits.txt""".split()
for name in names:
 f=src/name
 if not f.is_file():continue
 s=f.read_text()
 if name.endswith('.jsonl'):
  for r in s.splitlines():json.loads(r)
 if name=='cold-limit.jsonl':
  # Synthetic answer SHA-256, validated again by verify.py.
  s=re.sub(r'"digest": "[a-f0-9]{64}"','',s)
 if name!='build.txt':
  assert not re.search(r'[a-f0-9]{64}',s),name
 assert not re.search(r'LAB_KEY=|[Ss]ecret: |eyJ[A-Za-z0-9_-]{16,}\.|password=|https?://[^ ]+\?sig=',s),name
 shutil.copyfile(f,dest/name)
print(dest,len(list(dest.iterdir())))
