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
    # Bound the optional second pass on the free CPU. Check the first cited
    # claim against its own sources, never a prefix of unrelated evidence.
    claim = next((p for p in result["points"] if p.get("text") and p.get("refs")), None)
    if not claim:
        result["selfCheck"] = {"unavailable": True}
        return
    refs = [i for i in claim["refs"] if type(i) is int and 1 <= i <= len(result["sources"])][:2]
    if not refs:
        result["selfCheck"] = {"unavailable": True}
        return
    facts = [result["sources"][i-1]["raw"][:68].strip() for i in refs]
    summary = claim["text"][:100]
    prompt = "Rate support for the claim by the excerpts. 1=contradicted, 5=supported. One digit."
    payload = dict(model=model, temperature=0, seed=42, max_tokens=6,
                   grammar="root ::= [1-5]",
                   messages=[dict(role="system", content=prompt),
                             dict(role="user", content="Claim: " + summary + "\nEvidence: " + " / ".join(facts))])
    start = time.perf_counter()
    result["modelCalls"] += 1
    try:
        reply = infer(payload)
        choice = reply["choices"][0]
        code = choice["message"]["content"].strip()
        if reply["model"] != model or choice["finish_reason"] != "stop" or not re.fullmatch("[1-5]", code):
            raise ValueError("incomplete")
        reason = "근거 재확인 권장" if int(code) <= 3 else "초안 첫 인용 대조 완료"
        verdict = parse_verdict(json.dumps(dict(coherence_score=int(code[0]),
            matches_ground_truth=int(code) >= 4, rationale=reason)))
        result["selfCheck"] = dict(score=verdict["coherence_score"],
            reason=verdict["rationale"],
            model=model, scope="first_cited_draft_claim")
    except Exception:
        result["selfCheck"] = {"unavailable": True}
    result["timings"]["judgeMs"] = round((time.perf_counter()-start)*1000, 2)
