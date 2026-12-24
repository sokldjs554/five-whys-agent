"""Build a read-only log index from the worker's seeded scenario, with no answer labels."""
import json
from pathlib import Path
from fivewhys.scenarios.catalog import get_scenario
from fivewhys.pipeline import build_store

bundle = get_scenario("db_pool_exhaustion", 42)
store, _ = build_store(bundle)
start, end = bundle.incident
rows = [[r.id, r.ts.isoformat(), r.service, r.level, r.component, r.message]
        for r in bundle.logs if start <= r.ts < end and r.level in {"WARN","ERROR","FATAL"}]
assert rows and len(set(x[0] for x in rows)) == len(rows)
deploys = [[d.id,d.ts.isoformat(),d.service,d.kind,d.description] for d in bundle.deploys]
data = dict(revision="11d0f807a9275caa420ffc8d9cf57b38a1eeb7eb", scenario=bundle.name,
            start=start.isoformat(), end=end.isoformat(), rows=rows, deploys=deploys)
import fivewhys
source = Path(fivewhys.__file__).parent / 'data' / 'postmortems'
old = source / '2025-11-14-db-connection-pool.md'
text = old.read_text()
section = '재발 방지 대책'
actions = text.split('## '+section+'\n',1)[1].split('\n## ',1)[0].strip()
data['history'] = dict(doc=old.stem,section=section,text=actions)
Path("v25/index25.mjs").write_text("export const logIndex25 = "+json.dumps(data,ensure_ascii=False,indent=None)+";\n")
