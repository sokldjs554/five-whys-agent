"""Read-only evaluation of the actual worker output. Never controls the verdict."""
import json
import re
import time
from fivewhys.desk.evidence import WINDOW_START, WINDOW_END, timestamp
from fivewhys.evaluation.harness import score_citations
from fivewhys.evaluation.judge import parse_verdict


def measure(trace):
    rows = {int(row["id"]): {"epoch": timestamp(row).timestamp()}
            for step in trace["steps"] if step["tool"] == "search_logs"
            and step["status"] == "ok" for row in step["output"]}

    class SeenLogs:
        get_log = staticmethod(rows.get)

    ids = [int(i) for i in re.findall(r"\[log:(\d+)\]", trace["answer"])]
    return score_citations(ids, (WINDOW_START, WINDOW_END), SeenLogs())


def assess(result, infer, model):
    # Only synthetic evidence and the generated report. No question, browser or job ID.
    if result["status"] != "answered" or not result["sources"]:
        return
    facts = [s["raw"][:85] for s in result["sources"][:3]]
    summary = " ".join(p["text"] for p in result["points"])[:195]
    prompt = "Compare synthetic log excerpts with a draft. Rate evidence support 1 (contradiction) to 5 (fully supported). Reply with one digit."
    payload = dict(model=model, temperature=0, seed=42, max_tokens=6,
                   grammar="root ::= [1-5]",
                   messages=[dict(role="system", content=prompt),
                             dict(role="user", content=json.dumps([facts, summary], ensure_ascii=False))])
    start = time.perf_counter()
    result["modelCalls"] += 1
    try:
        reply = infer(payload)
        choice = reply["choices"][0]
        code = choice["message"]["content"].strip()
        if reply["model"] != model or choice["finish_reason"] != "stop" or not re.fullmatch("[1-5]", code):
            raise ValueError("incomplete")
        reason = "근거 재확인 권장" if int(code) <= 3 else "초안과 근거 대조 완료"
        verdict = parse_verdict(json.dumps(dict(coherence_score=int(code[0]),
            matches_ground_truth=int(code) >= 4, rationale=reason)))
        result["selfCheck"] = dict(score=verdict["coherence_score"],
            reason=verdict["rationale"],
            model=model, scope="worker_draft")
    except Exception:
        result["selfCheck"] = {"unavailable": True}
    result["timings"]["judgeMs"] = round((time.perf_counter()-start)*1000, 2)
