"""Public, opt-in GitHub issue pilot. All GitHub writes target the opting-in issue."""
import argparse
from collections import Counter
from datetime import datetime, timezone
from html import escape
import json
import math
import os
from pathlib import Path
import subprocess
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

REPO = "sokldjs554/five-whys-agent"
LABEL = "desk-pilot"
CONSENT = "질문과 결과를 공개하고 자동 조사 댓글과 파일럿 운영 집계에 동의합니다."
MARKER = "<!-- fivewhys-pilot-v1 "
BUSINESS_HOLDS = {"insufficient_evidence", "conflict", "out_of_scope"}


def question_from(issue):
    head, sep, tail = (issue.get("body") or "").strip().partition("\n\n### 공개 실행 동의")
    if not sep or tail.strip().lower() != ("- [x] " + CONSENT).lower():
        return None
    prefix = "### 조사 질문\n\n"
    if not head.startswith(prefix):
        return None
    question = head[len(prefix):].strip()
    return question if 2 <= len(question) <= 700 else None


def normalize(issue):
    # Issue forms and Windows clients can submit CRLF Markdown.
    return {**issue, "body": (issue.get("body") or "").replace("\r\n", "\n")}


def cohort(issue):
    if issue["user"]["type"] != "User":
        return "automation"
    if (issue["author_association"] in {"OWNER", "MEMBER", "COLLABORATOR"}
            or issue["user"]["login"].casefold() == REPO.split("/")[0].casefold()):
        return "operator"
    return "external_account"


def gh(path, payload=None, pages=False):
    cmd = ["gh", "api", f"repos/{REPO}/{path}"]
    if pages:
        cmd += ["--paginate", "--jq", ".[] | @json"]
    if payload is not None:
        cmd += ["--method", "POST", "--input", "-"]
    raw = subprocess.check_output(cmd, input=json.dumps(payload).encode() if payload else None)
    return [json.loads(line) for line in raw.splitlines()] if pages else json.loads(raw)


def receipt_from(issue_number, author_id=None):
    for comment in gh(f"issues/{issue_number}/comments?per_page=100", pages=True):
        body = comment["body"]
        if comment["user"]["id"] == 41898282 and body.startswith(MARKER):
            data = json.loads(body.splitlines()[0][len(MARKER):-4])
            if data["issue"] == issue_number:
                if author_id is not None:
                    data["author_acknowledged"] = False
                    if comment.get("reactions", {}).get("eyes", 0):
                        reactions = gh(f"issues/comments/{comment['id']}/reactions?per_page=100", pages=True)
                        data["author_acknowledged"] = any(
                            r["content"] == "eyes" and r["user"]["id"] == author_id for r in reactions
                        )
                return data, comment["created_at"]
    return None


def event_issue():
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    if event["repository"]["full_name"] != REPO or "pull_request" in event["issue"]:
        raise ValueError("Unexpected repository or event")
    return normalize(event["issue"])


def now():
    return datetime.now(timezone.utc).isoformat()


def seconds(start, end):
    return max(0, (datetime.fromisoformat(end.replace("Z", "+00:00"))
                   - datetime.fromisoformat(start.replace("Z", "+00:00"))).total_seconds())


def http(path, body=None):
    request = Request("http://127.0.0.1:8000" + path, headers={"Content-Type": "application/json"},
                      data=json.dumps(body).encode() if body is not None else None)
    with urlopen(request, timeout=10) as response:
        return response.status, json.load(response)


def run(out):
    question = question_from(event_issue())
    if question is None:
        raise ValueError("Invalid question or consent")
    capture = {}
    try:
        code, accepted = http("/desk/jobs", {"engine": "local", "question": question})
        capture["submit_http"] = code
        if code != 202:
            raise ValueError("Invalid submission response")
        deadline = time.monotonic() + 190
        while time.monotonic() < deadline:
            _, job = http(accepted["status_url"])
            if job["status"] in {"completed", "withheld", "failed"}:
                break
            time.sleep(.25)
        else:
            raise TimeoutError("Investigation did not finish")
        _, result = http(accepted["result_url"])
        capture.update(job=job, result=result)
    except HTTPError as err:
        if "submit_http" not in capture:
            capture["submit_http"] = err.code
        raise
    finally:
        out.write_text(json.dumps(capture, ensure_ascii=False))


def prepare():
    issue = event_issue()
    labeled = any(x["name"] == LABEL for x in issue["labels"])
    eligible = bool(labeled and question_from(issue) and not receipt_from(issue["number"]))
    with open(os.environ["GITHUB_OUTPUT"], "a") as dest:
        print(f"eligible={str(eligible).lower()}", file=dest)
        print(f"started={now()}", file=dest)


def publish(out):
    issue = event_issue()
    if not question_from(issue) or receipt_from(issue["number"]):
        return
    latest = normalize(gh(f"issues/{issue['number']}"))
    if question_from(latest) != question_from(issue):
        raise SystemExit("Question or consent changed during the investigation")
    capture = json.loads(out.read_text()) if out.exists() else {}
    result, job = capture.get("result", {}), capture.get("job", {})
    status = job.get("status", "failed")
    reason = result.get("reason", "runner_or_api_error")
    outcome = "answered" if status == "completed" else "failed"
    if status == "withheld" and reason in BUSINESS_HOLDS:
        outcome = "withheld"
    record = dict(issue=issue["number"], cohort=cohort(issue), run_id=os.environ["GITHUB_RUN_ID"],
                  commit=os.environ["GITHUB_SHA"], outcome=outcome, reason=reason,
                  job_status=status, submit_http=capture.get("submit_http"), prepared=os.environ["PREPARED"],
                  opened=issue["created_at"], model_calls=result.get("model_calls"),
                  model=(result.get("model_usage") or {}).get("model"))
    if job.get("finished_at") is not None and job.get("started_at") is not None:
        record.update(queue_s=round(job["started_at"]-job["created_at"], 3),
                      job_s=round(job["finished_at"]-job["created_at"], 3))
    title = {"answered":"조사 결과", "withheld":"판단 보류", "failed":"실행 실패"}[outcome]
    body = [MARKER + json.dumps(record, ensure_ascii=True) + " -->", "### " + title,
            escape(result.get("answer") or "실행을 마치지 못했습니다. 실행 기록에서 실패 단계를 확인할 수 있습니다.")]
    for ref in result.get("citations", []):
        body.append(f"**{escape(ref['id'])}** · {escape(ref['source'])}\n\n<pre>{escape(ref['text'])}</pre>")
    steps = [step['tool'] for step in result.get("steps", [])]
    if steps:
        body.append("실행한 도구 · " + " → ".join(steps))
    if result:
        trace = {key: result[key] for key in ("plan", "steps", "model_usage", "reason") if key in result}
        detail = escape(json.dumps(trace, indent=2, ensure_ascii=False))
        if len(detail) + sum(map(len, body)) < 60000:
            body.append("<details><summary>실제 도구 입력·반환값과 모델 기록</summary>\n\n<pre>"
                        + detail + "</pre>\n\n</details>")
        else:
            body.append("전체 실행 기록은 아래 실행의 public-investigation-trace 아티팩트에 있습니다.")
    body.append(f"[실행 기록과 코드 버전](https://github.com/{REPO}/actions/runs/{record['run_id']})")
    body.append("질문 작성자가 이 댓글에 👀 반응을 남기면 집계에 ‘결과 확인’으로 기록됩니다.")
    gh(f"issues/{issue['number']}/comments", {"body": "\n\n".join(body)})
    if outcome == "failed":
        raise SystemExit("Failed pilot execution recorded")


def p95(values):
    return round(sorted(values)[math.ceil(.95*len(values))-1], 3) if values else None


def summarize(rows):
    by_cohort = {}
    for group in ("external_account", "operator", "automation"):
        items = [(i, r) for i, r in rows if (r[0]["cohort"] if r else cohort(i)) == group]
        complete = [(r, t) for _, data in items if data for r, t in [data]]
        outcomes = Counter(r["outcome"] for r, _ in complete)
        resolved = [(r,t) for r,t in complete if r["outcome"] in {"answered","withheld"}]
        by_cohort[group] = {
            "requests": len(items), "distinct_github_accounts": len({i["user"]["id"] for i,_ in items}),
            "author_acknowledged": sum(bool(r.get("author_acknowledged")) for r,_ in complete),
            "without_receipt": len(items)-len(complete), "outcomes": dict(outcomes),
            "backend_submit_http": dict(Counter(str(r["submit_http"]) for r,_ in complete if r["submit_http"])),
            "issue_to_public_result_p95_s": p95([seconds(r["opened"],t) for r,t in resolved]),
            "issue_to_worker_prepare_p95_s": p95([seconds(r["opened"],r["prepared"]) for r,_ in complete]),
            "backend_queue_p95_s": p95([r["queue_s"] for r,_ in complete if "queue_s" in r]),
            "backend_result_p95_s": p95([r["job_s"] for r,_ in resolved if "job_s" in r]),
            "issue_numbers": sorted(i["number"] for i,_ in items),
        }
    return {"as_of": now(), "cohorts": by_cohort}


def report():
    rows = []
    for issue in gh(f"issues?state=all&labels={LABEL}&per_page=100", pages=True):
        if "pull_request" in issue:
            continue
        receipt = receipt_from(issue["number"], issue["user"]["id"])
        if receipt or question_from(normalize(issue)):
            rows.append((issue, receipt))
    print(json.dumps(summarize(rows), indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare","run","publish","report"])
    parser.add_argument("--capture", type=Path, default=Path("pilot-result.json"))
    opts = parser.parse_args()
    if opts.action == "prepare":
        prepare()
    elif opts.action == "run":
        run(opts.capture)
    elif opts.action == "publish":
        publish(opts.capture)
    else:
        report()
