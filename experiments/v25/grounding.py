"""Independent checks for the seeded order incident's 5 Whys and timeline.

This is an evaluation oracle, never imported by the application. It verifies
the references on each claim, not just the presence of a log in the answer.
"""
import json
from pathlib import Path

# Independent annotations for the pinned July 3 fixture. The numbers are
# record IDs, never positions in the answer's deduplicated bibliography.
RELEASE = "change:2"
SLOW, WAIT, TIMEOUT, FETCH, PROXY, BREAKER = (
    "log:1690", "log:1749", "log:1819", "log:1838", "log:1913", "log:2036"
)
WHY = (
    ("504", {PROXY}),
    ("DB 연결 오류", {FETCH, PROXY}),
    ("연결 대기", {WAIT, TIMEOUT}),
    ("느린 주문 조회", {SLOW, TIMEOUT}),
    ("조회 조건", {RELEASE, SLOW}),
)
EVENTS = (
    ("직전 배포", RELEASE),
    ("주문 조회", SLOW),
    ("경고 기준", WAIT),
    ("연결 획득", TIMEOUT),
    ("연결 오류", FETCH),
    ("504", PROXY),
    ("차단기", BREAKER),
)


def records(index):
    """Use the independently regenerated, checksum-verified scenario for truth."""
    body = Path(index).read_text(encoding="utf-8").strip()
    scenario = json.loads(body.removeprefix("export const logIndex25 = ").removesuffix(";"))
    logs = {f"log:{r[0]}": r for r in scenario["rows"]}
    changes = {f"change:{r[0]}": r for r in scenario["deploys"]}
    return {**logs, **changes}


def problems(answer, originals, *, why=True, timeline=True, last=False):
    """Return all mismatched claim labels. Unscoped answer types are out of scope."""
    if not (why or timeline):
        raise ValueError("Choose a claim type")
    if answer.get("status") != "answered":
        return ["status"]
    sources = answer["sources"]
    keys = [s["key"] for s in sources]
    errors = []
    if len(keys) != len(set(keys)):
        errors.append("duplicate source")
    for s in sources:
        k, record = s["key"], s.get("record") or {}
        fields = ("id", "ts", "service", "level", "component", "message") if k.startswith("log:") else (
            "id", "ts", "service", "kind", "description"
        )
        row = originals.get(k)
        if not row or [record.get(f) for f in fields] != row or s.get("raw") != row[-1]:
            errors.append("original " + k)

    def check(point, label, phrase, expected):
        refs = point.get("refs", [])
        if (not isinstance(refs, list) or len(refs) != len(expected)
                or any(type(n) is not int or not 1 <= n <= len(keys) for n in refs)
                or {keys[n - 1] for n in refs} != expected):
            errors.append(label + " references")
        if phrase not in point["text"]:
            errors.append(label + " subject")

    points = answer["points"]
    events = EVENTS + ((("마지막 504", "log:2322"),) if last else ())
    required = (len(WHY) if why else 0) + (len(events) if timeline else 0)
    if len(points) != required:
        return errors + ["point count"]
    if why:
        for i, (phrase, expected) in enumerate(WHY, 1):
            p = points[i - 1]
            label = f"why {i}"
            check(p, label, phrase, expected)
            if not p["text"].startswith(f"{i}. 왜"):
                errors.append(label + " order")
            if i >= 4 and "가설" not in p["text"]:
                errors.append(label + " uncertainty")
        points = points[len(WHY):]
    if timeline:
        for p, (phrase, key) in zip(points, events):
            check(p, key, phrase, {key})
            if not p["text"].startswith(originals[key][1][11:19] + " · "):
                errors.append(key + " time")
    return errors


def audit_runs():
    """Audit every designated 5 Whys and timeline case, across all repeats."""
    import subprocess

    script = """
    import fs from 'node:fs';
    import {preflight} from './preflight.mjs';
    import {plan25,finish25} from './v25/insight.mjs';
    const load = name => JSON.parse(fs.readFileSync(name));
    for(const dataset of ['cases','unseen','probe']){
      const questions = load(dataset+'.json');
      for(const n of [1,2,3]){
        const responses = load(dataset+'-v25-'+n+'.raw');
        if(responses.length !== questions.length) throw Error('missing response');
        questions.forEach(([kind,q],i)=>{
          if(kind!=='why' && kind!=='timeline') return;
          const plan=plan25(q,preflight(q));
          const result=plan.hold || finish25(plan,responses[i]);
          console.log(JSON.stringify([dataset,i+1,n,kind,result]));
        });
      }
    }
    """
    originals = records("v25/index25.mjs")
    lines = subprocess.check_output(["node", "--input-type=module", "-e", script]).splitlines()
    failures = []
    for line in lines:
        group, number, repeat, kind, answer = json.loads(line)
        errors = problems(answer, originals, why=kind == "why",
                          timeline=kind == "timeline", last=(group, number) == ("cases", 2))
        if errors:
            failures.append((group, number, repeat, errors))
    print(f"Claim-level checks: {len(lines)} answers, {len(failures)} failed")
    if failures or len(lines) != 24:
        raise SystemExit(f"Expected 24 valid answers. Failures: {failures}")


if __name__ == "__main__":
    audit_runs()
