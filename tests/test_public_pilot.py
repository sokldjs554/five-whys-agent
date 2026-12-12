import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "public_pilot", Path(__file__).resolve().parents[1] / "scripts/pilot/public_pilot.py"
)
pilot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pilot)


def issue(number=1, association="NONE", kind="User"):
    return dict(number=number, user={"login":"test", "id":number, "type":kind},
                author_association=association,
                body=f"### 조사 질문\r\n\r\n중계기 로그 조사\r\n\r\n### 공개 실행 동의\r\n\r\n- [x] {pilot.CONSENT}")


def test_pilot_requires_explicit_consent_and_bounded_question():
    data = pilot.normalize(issue())
    assert pilot.question_from(data) == "중계기 로그 조사"
    for body in [data["body"].replace("[x]", "[ ]"), data["body"]+" 다른 내용",
                 data["body"].replace("중계기 로그 조사","x"*701), "### 기타"]:
        assert pilot.question_from(dict(data,body=body)) is None


def test_public_pilot_counts_receipt_once_and_keeps_external_operator_and_bot_separate():
    stamp = "2026-12-12T01:00:00Z"
    record = dict(outcome="answered",cohort="operator",submit_http=202,opened=stamp,prepared=stamp,
                  queue_s=1.25, job_s=3.50)
    groups = pilot.summarize([(issue(1,"OWNER"),(record,"2026-12-12T01:01:00Z")),
                              (issue(2),None), (issue(3,"NONE","Bot"),None)])["cohorts"]
    assert groups["external_account"]["without_receipt"] == 1
    assert groups["external_account"]["issue_to_public_result_p95_s"] is None
    assert groups["automation"]["requests"] == 1
    assert groups["operator"]["issue_to_public_result_p95_s"] == 60
    assert groups["operator"]["backend_result_p95_s"] == 3.5


def test_receipt_requires_actions_bot_and_same_issue(monkeypatch):
    import json

    def comment(actor, issue_number):
        data = json.dumps({"issue": issue_number, "run_id": "observed"})
        return {"user": {"id": actor}, "body": pilot.MARKER + data + " -->\nresult", "created_at": "T"}

    comments = [comment(12, 1), comment(41898282, 2), comment(41898282, 1)]
    monkeypatch.setattr(pilot, "gh", lambda *args, **kwargs: comments)
    assert pilot.receipt_from(1) == ({"issue": 1, "run_id": "observed"}, "T")
    assert pilot.receipt_from(3) is None


def test_receipt_acknowledgement_requires_submitter_reaction(monkeypatch):
    comment = {"user":{"id":41898282}, "id":99, "body":pilot.MARKER+'{"issue": 1} -->',
               "created_at":"T", "reactions":{"eyes":1}}
    reactions = [{"user":{"id":9}, "content":"eyes"}, {"user":{"id":8}, "content":"+1"}]
    monkeypatch.setattr(pilot, "gh", lambda path, **_: reactions if "/reactions?" in path else [comment])
    assert pilot.receipt_from(1, 9)[0]["author_acknowledged"]
    assert not pilot.receipt_from(1, 8)[0]["author_acknowledged"]
