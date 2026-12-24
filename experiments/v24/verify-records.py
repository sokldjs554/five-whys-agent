"""Compare stored source timestamps with both tool results and final text, independently of the original rubric."""
import json
from pathlib import Path

def extract(folder):
    rows = []
    for rep in range(1,4):
        row = {}
        for group in ("base","trial"):
            stem = folder / f"rep-{rep}" / group
            raw = json.loads(stem.with_suffix('.raw').read_text())
            scored = json.loads(stem.with_suffix('.evaluated.json').read_text())
            assert len(raw)==len(scored)==12
            answers = []
            for index,(result, final) in enumerate(zip(raw,scored,strict=True),1):
                assert final["valid"]
                sources = result.get("sources",[])
                assert all(0<i<=len(sources) for point in result.get("points",[]) for i in point.get("refs",[]))
                stamp = final.get("stamp")
                if stamp:
                    log = next(s for s in sources if s["key"].startswith("log:"))
                    record = log['record']
                    assert stamp==record["ts"][:19].replace("T"," ")+" KST"
                    assert record['ts'].endswith('+09:00') and stamp in final['content']
                    assert record["message"]==log["raw"]
                    assert any(record==r for step in result["steps"] if step['tool']=='search_logs'
                               for r in step["data"]["output"])
                answers.append(dict(case=index,status=final['status'],partial=final['partial'],
                    calls=final['calls'],validated=final['tools'],pass_fixed=final['check'],
                    evidence=[x['key'] for x in sources],stamp=stamp))
            row[group]=answers
        rows.append(row)
    return rows

if __name__=="__main__":
    import sys
    root=Path(sys.argv[1])
    results=extract(root)
    for rep,r in enumerate(results,1):
        for k,a in r.items():
            print(rep,k, sum(t["pass_fixed"] for t in a), sum(t["calls"] for t in a),
                  sum(t["validated"] for t in a), [x["stamp"] for x in a[-2:]])
    (root/"comparison.json").write_text(json.dumps(results,indent=2)+"\n")
