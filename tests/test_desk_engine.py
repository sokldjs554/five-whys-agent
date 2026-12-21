import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace
import json
import re

import pytest

from fivewhys.desk.engine import investigate, offline_plan
from fivewhys.desk.mcp_tools import INPUTS

QUESTION = "주문 서비스의 커넥션 풀 장애는 어느 배포와 관련이 있어?"
LOG = {"id": 31, "ts": "2026-07-03T14:05:00+09:00", "service": "order-service",
       "level": "ERROR", "component": "db-pool",
       "message": "HikariPool-1 Connection is not available, request timed out"}
CHANGE = {"id": 2, "ts": "2026-07-03T13:20:00+09:00", "service": "order-service",
          "kind": "deploy", "description": "주문 조회 customer_ref 조건 추가 v2.4.0"}
DOC = {"doc": "2025-11-14-db-connection-pool", "section": "요약",
       "text": "요약\nHikariPool connection pool이 고갈되었다.", "score": 0.02}
ROWS = {"search_logs": [LOG], "list_change_events": [CHANGE], "search_past_incidents": [DOC]}


class StubSession:
    async def initialize(self):
        pass

    async def list_tools(self):
        return SimpleNamespace(tools=[
            SimpleNamespace(name=name, description=name) for name in INPUTS
        ])

    async def call_tool(self, name, args):
        body = SimpleNamespace(type="text", text=json.dumps(ROWS[name]))
        return SimpleNamespace(isError=False, content=[body])


@asynccontextmanager
async def stub():
    yield StubSession()


def run(**kwargs):
    return asyncio.run(investigate(QUESTION, session_factory=stub, **kwargs))


def test_real_stdio_run_has_verbatim_citations():
    result = asyncio.run(investigate(QUESTION))
    assert result["reason"] == "verified"
    assert result["model_calls"] == 0
    assert {s["tool"] for s in result["steps"]} == set(INPUTS)
    assert all(s["status"] == "ok" for s in result["steps"])
    fields = {value for step in result["steps"] for row in step["output"]
              for value in row.values() if isinstance(value, str)}
    for citation in result["citations"]:
        assert citation["text"] in fields
        assert "[" + citation["id"] + "]" in result["answer"]


def test_invalid_plan_is_rejected_before_dispatch():
    async def planner(question, specs):
        calls = await offline_plan(question, specs)
        calls[-1]["input"]["unknown"] = True
        return calls

    result = run(planner=planner)
    assert result["reason"] == "invalid_plan"
    assert result["steps"] == result["citations"] == []
    assert result["model_calls"] == 1


@pytest.mark.parametrize(("change_rows", "reason"), [
    ([], "insufficient_evidence"),
    ([CHANGE, {**CHANGE, "id": 3, "description": "order-service v2.5.0 deploy"}], "conflict"),
    ([{**CHANGE, "ts": "not a date"}], "invalid_result"),
    ([{**CHANGE, "id": "2"}], "invalid_result"),
])
def test_failures_withhold(change_rows, reason):
    result = run(_result_hook=lambda name, rows: change_rows if name == "list_change_events" else rows)
    assert result["status"] == "withheld"
    assert result["reason"] == reason
    assert result["citations"] == []


def test_whole_investigation_timeout_cancels_pending_operation():
    @asynccontextmanager
    async def stalled():
        await asyncio.sleep(2)
        yield StubSession()

    result = asyncio.run(investigate(QUESTION, session_factory=stalled, timeout_seconds=0.02))
    assert result["reason"] == "timeout"
    assert result["steps"] == []


def test_out_of_scope_skips_model_and_transport():
    def no_transport():
        pytest.fail("MCP was opened for an unsupported question")

    result = asyncio.run(investigate("이번 주문 장애로 인한 매출 손실은 얼마인가요?", session_factory=no_transport))
    assert result["reason"] == "out_of_scope"
    assert result["model_calls"] == 0


@pytest.mark.parametrize("question", [
    "주문 서비스 장애로 언제 복구됐나요?",
    "주문 서비스 DNS 배포의 인증서 발급자를 조사해 줘",
    "주문 장애는 유럽 리전인가요?",
    "Which Kubernetes worker caused the order-service incident?",
    "주문 장애의 원인을 과거 보고서 두 개로 각각 설명해 주세요.",
    "Is order-service v8.9.1 the cause of the incident?",
    "주문 서비스 장애의 원인은 東京 인가요?",
])
def test_uncovered_subject_or_attribute_is_withheld(question):
    assert asyncio.run(investigate(question, session_factory=stub))["reason"] == "out_of_scope"


def test_supported_generic_diagnosis_is_answered():
    result = asyncio.run(investigate("이번 주문 장애의 원인을 조사해 줘", session_factory=stub))
    assert result["reason"] == "verified"


@pytest.mark.parametrize("question", [
    "지금 주문이 자꾸 실패하는데 무슨 일이 벌어졌는지 로그를 짚어볼래요?",
    "Any clues in the logs as to why the order API started acting up?",
])
def test_diagnostic_paraphrases_reach_evidence_tools(question):
    result = asyncio.run(investigate(question, session_factory=stub))
    assert result["status"] == "answered"
    assert len(result["steps"]) == 3


def test_historical_document_is_selected_by_supported_passage():
    irrelevant = {**DOC, "text": "요약\nHikariPool 메트릭 이름을 변경했습니다. DNS 요청이 지연됐습니다."}
    renamed = {**DOC, "doc": "archived-incident-314"}
    result = run(_result_hook=lambda name, rows:
                 [irrelevant, renamed] if name == "search_past_incidents" else rows)
    assert result["reason"] == "verified"
    assert result["citations"][-1]["source"].startswith("postmortems/archived-incident-314.md")


@pytest.mark.parametrize("passage", [
    "HikariPool 메트릭을 추가했다. 장애 원인은 DNS 응답 지연이었다.",
    "HikariPool 고갈은 없었다. DNS 타임아웃이 발생했다.",
    "customer_ref 컬럼을 소개하는 문서다.",
    "HikariPool remained healthy while an unrelated DNS request timed out.",
])
def test_shared_keyword_cannot_confirm_historical_match(passage):
    result = run(_result_hook=lambda name, rows:
                 [{**DOC, "text": "요약\n" + passage}] if name == "search_past_incidents" else rows)
    assert result["reason"] == "insufficient_evidence"


def compare(question, **kwargs):
    return asyncio.run(investigate(question, **kwargs))


def test_compare_recent_deployment_with_one_historical_report():
    result = compare("HikariPool 오류가 주문 로그에 찍혔습니다. 최근 배포와 지난 장애 보고서를 대조해 주세요.")
    assert result["reason"] == "verified"
    assert {ref["id"].split(":")[0] for ref in result["citations"]} == {"log", "change", "doc"}


def test_colloquial_korean_named_comparison():
    result = compare("주문 서비스 DB 연결 풀 고갈 보고서와 로그 디스크 고갈 보고서는 뭐가 달라?")
    assert result["status"] == "answered" and len(result["citations"]) == 2


def test_two_archival_causes_live_stdio_without_current():
    result = compare("How do the Kafka consumer lag and TLS certificate expiry incident reports differ?")
    assert result["reason"] == "verified"
    assert len(result["plan"]) == 2 and len(result["proposed_plan"]) == 3
    assert all(c["tool"] == "search_past_incidents" for c in result["plan"])
    assert len({c["input"]["doc"] for c in result["plan"]}) == 2
    assert all(c["title"] and c["text"].startswith("근본 원인\n") for c in result["citations"])
    assert all(re.split(r"(?<=[.!?])\s+", c["text"].partition("\n")[2])[0] in result["answer"]
               for c in result["citations"])


def test_current_and_archives_keep_separate_evidence_scopes():
    async def provider(question, tools):
        plan = await offline_plan(question, tools)
        plan[1]["input"] = {"query": "redis cache stampede", "limit": 5}
        return plan

    result = compare("현재 주문 장애와 함께 커넥션 풀 보고서와 캐시 스탬피드 보고서의 근본 원인을 비교해 줘.", planner=provider)
    assert result["reason"] == "verified"
    assert result["model_calls"] == 1
    assert len(result["steps"]) == 4 and len(result["citations"]) == 4
    assert result["proposed_plan"][1]["input"]["query"] == "redis cache stampede"
    log = next(s for s in result["steps"] if s["tool"] == "search_logs")
    assert log["input"]["service"] == "order-service"
    assert "redis" not in log["input"]["query"]


def test_compare_missing_named_report_withholds():
    result = compare("Compare the rollback failure report and the unlisted satellite outage report.")
    assert result["reason"] == "insufficient_evidence"
    assert result["steps"] == []


@pytest.mark.parametrize(("fault", "reason"), [
    ("missing", "insufficient_evidence"), ("duplicate", "conflict"), ("swapped", "invalid_result"),
])
def test_two_report_attribution_fails_closed(fault, reason):
    def hook(name, rows):
        if name == "search_past_incidents" and "dns" in rows[0]["doc"]:
            if fault == "missing":
                return []
            if fault == "duplicate":
                return rows + rows
            return [{**rows[0], "doc": "a-different-report"}]
        return rows
    result = compare("Compare the DNS resolution and disk full logging reports", _result_hook=hook)
    assert result["reason"] == reason
    assert result["retry_count"] == 0
    assert result["status"] == "withheld"
    assert result["citations"] == []
    assert result["steps"][0]["input"] == result["plan"][0]["input"]
    assert result["steps"][0]["output"] == []
    if fault == "missing":
        assert len(result["steps"]) == 2
        assert all(step["status"] == "ok" for step in result["steps"])
    else:
        assert len(result["steps"]) == 1
        assert result["steps"][0]["status"] == reason


def test_observed_symptom_and_named_reports_include_live_evidence():
    result = compare("주문 장애에서 MySQL slow query가 관측됐어요. 캐시 스탬피드와 DB 커넥션 풀 문서의 원인을 대조해 줘.")
    assert result["reason"] == "verified"
    assert "두 장애 모두 DB 커넥션 고갈" in result["answer"]
    assert len(result["steps"]) == 4
    assert result["citations"][-1]["source"].startswith("db_pool_exhaustion/logs · mysql")


def test_live_observation_from_another_service_cannot_be_substituted():
    result = compare("Compare the DNS and disk full reports to the current billing-service incident.")
    assert result["reason"] == "out_of_scope" and result["steps"] == []


def test_korean_gateway_witness_requires_gateway_log():
    from fivewhys.desk.evidence import current_evidence, korean_gateway_timeout
    from fivewhys.desk.mcp_tools import DeskError

    question = "주문 프록시에서 응답 대기 시간이 넘었어요. 원인을 조사해 주세요."
    assert korean_gateway_timeout(question)
    assert not korean_gateway_timeout("주문 배포 후 프록시의 설정을 확인해 주세요.")
    with pytest.raises(DeskError) as exc:
        current_evidence({"list_change_events": [CHANGE], "search_logs": [LOG]}, question)
    assert exc.value.reason == "insufficient_evidence"


def test_named_intermediary_needs_its_own_witness_even_without_timeout_keyword():
    from fivewhys.desk.evidence import current_evidence, korean_gateway_timeout
    from fivewhys.desk.mcp_tools import DeskError

    question = "주문 중계 서버의 기록은 어느 배포를 가리키나요?"
    assert not korean_gateway_timeout(question)
    with pytest.raises(DeskError) as exc:
        current_evidence({"list_change_events": [CHANGE], "search_logs": [LOG]}, question)
    assert exc.value.reason == "insufficient_evidence"


def test_unrelated_service_log_cannot_be_cited():
    unrelated_log = {**LOG, "service": "payment-service"}
    result = run(_result_hook=lambda name, rows:
                 [unrelated_log] if name == "search_logs" else rows)

    assert result["status"] == "withheld"
    assert result["reason"] == "invalid_result"
    assert result["citations"] == []
    outputs = {step["tool"]: step["output"] for step in result["steps"]}
    assert "list_change_events" not in outputs
    assert outputs["search_logs"] == []
    assert outputs["search_past_incidents"] == [DOC]
    assert result["steps"][-1]["status"] == "invalid_result"
    assert result["retry_count"] == 0
    assert LOG["service"] == "order-service"


@pytest.mark.parametrize(("service", "expected"), [
    ("payment-service", "withheld"),
    ("order-service", "answered"),
])
def test_report_service_matches_incident(service, expected):
    passage = f"{service} HikariPool 연결 풀이 고갈되었다."
    report = {**DOC, "text": "요약\n" + passage}
    result = run(_result_hook=lambda name, rows:
                 [report] if name == "search_past_incidents" else rows)

    assert result["status"] == expected
    if expected == "withheld":
        assert result["reason"] == "insufficient_evidence"
        assert result["citations"] == []
    else:
        assert result["reason"] == "verified"
        citation = next(ref for ref in result["citations"] if ref["id"].startswith("doc:"))
        assert citation["text"] == report["text"]
        assert passage in result["answer"]
    assert DOC["text"] == "요약\nHikariPool connection pool이 고갈되었다."


@pytest.mark.parametrize(("logs", "reason"), [
    ([], "insufficient_evidence"),
    ([LOG], "invalid_result"),
], ids=["empty-gateway-result", "wrong-service-result"])
def test_504_needs_gateway_witness(logs, reason):
    result = asyncio.run(investigate(
        "주문 서비스 504 오류 원인을 조사해 줘.", session_factory=stub,
        _result_hook=lambda name, rows: logs if name == "search_logs" else rows,
    ))

    assert result["status"] == "withheld"
    assert result["reason"] == reason
    assert result["citations"] == []
    assert result["retry_count"] == 0
    log_step = next(step for step in result["steps"] if step["tool"] == "search_logs")
    assert log_step["input"]["service"] == "api-gateway"
    assert log_step["output"] == []
    assert log_step["status"] == ("invalid_result" if logs else "ok")
    assert len(result["steps"]) == (2 if logs else 3)


def test_504_with_gateway_witness():
    gateway_log = {**LOG, "service": "api-gateway",
                   "message": "order-service upstream timeout responding 504"}
    report = {**DOC, "text": "요약\n주문 서비스 HikariPool 연결 풀이 고갈되었다."}

    def hook(name, rows):
        if name == "search_logs":
            return [gateway_log]
        if name == "search_past_incidents":
            return [report]
        return rows

    result = asyncio.run(investigate("주문 서비스 504 오류 원인을 조사해 줘.",
                                    session_factory=stub, _result_hook=hook))

    assert result["status"] == "answered"
    assert result["reason"] == "verified"
    citation = next(ref for ref in result["citations"] if ref["id"].startswith("log:"))
    assert citation["text"] == gateway_log["message"]
    assert " · api-gateway · " in citation["source"]
    assert f"[{citation['id']}]" in result["answer"]
    assert result["citations"][-1]["text"] == report["text"]


@pytest.mark.parametrize(("sentence", "expected"), [
    ("ORDER-SERVICE HikariPool 연결 풀이 고갈되었다.", False),
    ("PAYMENT-SERVICE HikariPool 연결 풀이 고갈되었다.", True),
    ("order-service and payment-service HikariPool 연결 풀이 고갈되었다.", True),
    ("billing-api-service HikariPool 연결 풀이 고갈되었다.", True),
    ("HikariPool 연결 풀이 고갈되었다.", False),
])
def test_explicit_report_service_names(sentence, expected):
    from fivewhys.desk.evidence import mentions_other_service

    assert mentions_other_service(sentence) is expected


def test_historical_report_skips_other_service_and_keeps_searching():
    unrelated = "payment-service HikariPool 연결 풀이 고갈되었다."
    relevant = "order-service HikariPool 연결 풀이 고갈되었다."
    report = {**DOC, "text": "요약\n" + unrelated + " " + relevant}
    result = run(_result_hook=lambda name, rows:
                 [report] if name == "search_past_incidents" else rows)

    assert result["reason"] == "verified"
    assert relevant in result["answer"]
    assert unrelated not in result["answer"]
    assert result["citations"][-1]["text"] == report["text"]


def test_embedded_504_digits_do_not_require_gateway_witness():
    from fivewhys.desk.evidence import current_evidence

    _, log, _, citations = current_evidence(
        {"list_change_events": [CHANGE], "search_logs": [LOG]},
        "주문 서비스 요청 15042의 장애 원인을 조사해 줘.",
    )

    assert log == LOG
    assert citations[-1]["text"] == LOG["message"]


class RetrySession(StubSession):
    """Serve successive historical searches while recording actual tool calls."""

    def __init__(self, reports, *, logs=None, changes=None, stall_retry=False):
        self.reports = reports
        self.logs = [LOG] if logs is None else logs
        self.changes = [CHANGE] if changes is None else changes
        self.stall_retry = stall_retry
        self.calls = []
        self.past_calls = 0
        self.cancelled = False

    async def call_tool(self, name, args):
        self.calls.append({"tool": name, "input": dict(args)})
        if name == "search_past_incidents":
            attempt = self.past_calls
            self.past_calls += 1
            if self.stall_retry and attempt > 0:
                try:
                    await asyncio.Event().wait()
                except asyncio.CancelledError:
                    self.cancelled = True
                    raise
            rows = self.reports[min(attempt, len(self.reports) - 1)]
            if isinstance(rows, Exception):
                raise rows
        else:
            rows = self.logs if name == "search_logs" else self.changes
        body = SimpleNamespace(type="text", text=json.dumps(rows))
        return SimpleNamespace(isError=False, content=[body])


def run_retry_session(session, question=QUESTION, **kwargs):
    @asynccontextmanager
    async def factory():
        yield session

    return asyncio.run(investigate(question, session_factory=factory, **kwargs))


def retry_state(*, log=None):
    rows = {"search_past_incidents": [], "search_logs": [LOG if log is None else log],
            "list_change_events": [CHANGE]}
    return {
        "reason": "insufficient_evidence", "retry_count": 0,
        "search_history": ["initial historical search"], "retry_query": None,
        "steps": [{"tool": name, "input": {}, "status": "ok", "output": value}
                  for name, value in rows.items()],
    }


@pytest.mark.parametrize("retry_count", [0, 1, 2])
def test_historical_retry_recovers_and_keeps_current_reads_single(retry_count):
    unrelated = {**DOC, "doc": "unrelated-report", "text": "요약\nHikariPool 메트릭 이름 안내."}
    preceding = [[unrelated]] if retry_count == 1 else [[]] * retry_count
    session = RetrySession([*preceding, [DOC]])

    result = run_retry_session(session)

    assert result["status"] == "answered"
    assert result["reason"] == "verified"
    assert result["retry_count"] == retry_count
    assert session.past_calls == retry_count + 1
    assert len(result["steps"]) == 3 + retry_count
    assert all(step["status"] == "ok" for step in result["steps"])
    names = [call["tool"] for call in session.calls]
    assert names.count("search_logs") == names.count("list_change_events") == 1
    queries = [call["input"]["query"] for call in session.calls
               if call["tool"] == "search_past_incidents"]
    assert result["search_history"] == queries
    assert len({" ".join(query.casefold().split()) for query in queries}) == len(queries)
    assert result["retry_query"] == (queries[-1] if retry_count else None)
    assert result["model_calls"] == 0
    assert len(result["plan"]) == 3
    assert result["citations"][-1]["text"] == DOC["text"]
    if retry_count == 1:
        assert result["steps"][0]["output"] == [unrelated]
        assert all("unrelated-report" not in citation["source"] for citation in result["citations"])


def test_historical_retry_stops_after_two_unsuccessful_attempts():
    session = RetrySession([[]])

    result = run_retry_session(session)

    assert result["reason"] == "insufficient_evidence"
    assert result["status"] == "withheld"
    assert result["citations"] == []
    assert result["retry_count"] == 2
    assert session.past_calls == 3
    assert len(result["steps"]) == 5
    assert len(result["search_history"]) == 3
    assert len(set(result["search_history"])) == 3


@pytest.mark.parametrize(("fault", "reason"), [
    ("missing_log", "insufficient_evidence"),
    ("missing_change", "insufficient_evidence"),
    ("conflicting_change", "conflict"),
    ("invalid_report", "invalid_result"),
])
def test_historical_retry_does_not_replace_missing_or_invalid_current_evidence(fault, reason):
    logs = [] if fault == "missing_log" else [LOG]
    changes = [] if fault == "missing_change" else [CHANGE]
    if fault == "conflicting_change":
        changes.append({**CHANGE, "id": 3, "description": "order-service v2.5.0 deploy"})
    reports = [[{**DOC, "score": "not a number"}]] if fault == "invalid_report" else [[]]
    session = RetrySession(reports, logs=logs, changes=changes)

    result = run_retry_session(session)

    assert result["status"] == "withheld"
    assert result["reason"] == reason
    assert result["retry_count"] == 0
    assert session.past_calls == 1
    assert len(result["search_history"]) == 1
    assert result["citations"] == []


@pytest.mark.parametrize(("logs", "reason"), [
    ([], "insufficient_evidence"),
    ([LOG], "invalid_result"),
], ids=["empty-gateway-result", "wrong-service-result"])
def test_historical_retry_requires_the_current_gateway_witness(logs, reason):
    session = RetrySession([[], [DOC]], logs=logs)

    result = run_retry_session(session, "주문 서비스 HTTP 504 오류 원인을 조사해 줘.")

    assert result["status"] == "withheld"
    assert result["reason"] == reason
    assert result["retry_count"] == 0
    assert session.past_calls == 1
    assert result["citations"] == []
    log_step = next(step for step in result["steps"] if step["tool"] == "search_logs")
    assert log_step["input"]["service"] == "api-gateway"
    assert log_step["status"] == ("invalid_result" if logs else "ok")
    assert log_step["output"] == []
    assert len(session.calls) == len(result["steps"]) == (2 if logs else 3)


@pytest.mark.parametrize(("response", "reason"), [
    ({"unexpected": "object"}, "invalid_result"),
    (RuntimeError("historical search failed"), "tool_error"),
    ([DOC, {**DOC, "score": 0.5}], "conflict"),
])
def test_historical_retry_stops_on_invalid_or_conflicting_retry_results(response, reason):
    session = RetrySession([[], response])

    result = run_retry_session(session)

    assert result["status"] == "withheld"
    assert result["reason"] == reason
    assert result["retry_count"] == 1
    assert session.past_calls == 2
    assert len(result["search_history"]) == 2
    assert result["citations"] == []


def test_historical_retry_rejects_a_repeated_rewriter_output(monkeypatch):
    from fivewhys.desk import engine

    async def planner(question, specs):
        calls = await offline_plan(question, specs)
        calls[0]["input"]["query"] = "HikariPool timeout"
        return calls

    monkeypatch.setattr(engine, "rewrite_query", lambda *args: "  HIKARIPOOL   TIMEOUT  ")
    session = RetrySession([[]])

    result = run_retry_session(session, planner=planner)

    assert result["reason"] == "insufficient_evidence"
    assert result["retry_count"] == 0
    assert session.past_calls == 1
    assert result["search_history"] == ["HikariPool timeout"]
    assert result["model_calls"] == 1


def test_historical_retry_rewriter_skips_used_variants_and_stops_when_exhausted():
    from fivewhys.desk.engine import rewrite_query

    state = retry_state()
    first = rewrite_query(QUESTION, state)
    assert first
    state["search_history"].append("  " + "   ".join(first.upper().split()) + "  ")
    second = rewrite_query(QUESTION, state)
    assert second
    assert " ".join(first.casefold().split()) != " ".join(second.casefold().split())
    state["search_history"].append(second)
    assert rewrite_query(QUESTION, state) is None


def test_historical_retry_preserves_reordered_plan_and_requested_result_limit():
    proposed = []

    async def planner(question, specs):
        calls = await offline_plan(question, specs)
        calls[0]["input"]["k"] = 2
        calls = [calls[1], calls[2], calls[0]]
        proposed.append(json.loads(json.dumps(calls)))
        return calls

    session = RetrySession([[], [DOC]])
    result = run_retry_session(session, planner=planner)

    assert result["reason"] == "verified"
    assert result["retry_count"] == 1
    assert result["model_calls"] == 1
    assert result["plan"] == proposed[0]
    assert [call["tool"] for call in session.calls] == [
        "search_logs", "list_change_events", "search_past_incidents", "search_past_incidents",
    ]
    assert [call["input"]["k"] for call in session.calls
            if call["tool"] == "search_past_incidents"] == [2, 2]


def test_historical_retry_timeout_preserves_the_inflight_attempt():
    session = RetrySession([[]], stall_retry=True)

    result = run_retry_session(session, timeout_seconds=0.2)

    assert result["reason"] == "timeout"
    assert result["status"] == "withheld"
    assert session.cancelled
    assert result["retry_count"] == 1
    assert session.past_calls == 2
    assert len(result["search_history"]) == 2
    assert result["retry_query"] == result["search_history"][-1]
    assert result["steps"][-1]["tool"] == "search_past_incidents"
    assert result["steps"][-1]["status"] == "timeout"
    assert result["citations"] == []


@pytest.mark.parametrize(("log", "question", "required", "forbidden"), [
    (
        {**LOG, "message": LOG["message"] + "; no slow query or customer_ref issue found"},
        "주문 서비스의 장애 원인을 조사해 줘.",
        ("hikaripool", "timeout"), ("slow query", "슬로우 쿼리", "customer_ref", "고갈"),
    ),
    (
        {**LOG, "level": "WARN", "message": "HikariPool-1 acquisition time exceeds warning threshold; no timeout or SQLTransientConnectionException observed"},
        "주문 서비스의 응답 지연을 조사해 줘.",
        ("hikaripool", "latency"), ("timeout", "타임아웃", "sqltransientconnectionexception", "고갈"),
    ),
    (
        {**LOG, "level": "WARN", "message": "HikariPool-1 acquisition time 60000ms exceeds warning threshold"},
        "주문 서비스의 응답 지연을 조사해 줘.",
        ("hikaripool",), ("timeout", "타임아웃", "고갈", "exhaust", "customer_ref"),
    ),
    (
        {**LOG, "message": "java.sql.SQLTransientConnectionException: Could not obtain connection"},
        "주문 서비스의 장애 원인을 조사해 줘.",
        ("sqltransientconnectionexception",), ("hikaripool", "timeout", "타임아웃", "고갈", "customer_ref"),
    ),
    (
        {**LOG, "service": "api-gateway", "message": "order-service upstream timeout responding 504"},
        "주문 서비스 HTTP 504 오류 원인을 조사해 줘.",
        ("504", "upstream"), ("hikaripool", "customer_ref", "고갈", "exhaust"),
    ),
    (
        {**LOG, "service": "mysql", "message": "slow query: SELECT id FROM orders WHERE customer_ref = ?"},
        "주문 서비스의 장애 원인을 조사해 줘.",
        ("mysql", "customer_ref"), ("hikaripool", "full scan", "풀스캔", "비인덱스", "고갈"),
    ),
])
def test_historical_retry_query_is_grounded_in_the_confirmed_log(log, question, required, forbidden):
    from fivewhys.desk.engine import rewrite_query

    state = retry_state(log=log)
    candidates = []
    for _ in range(2):
        query = rewrite_query(question, state)
        assert query and len(query) <= 200
        candidates.append(query)
        state["search_history"].append(query)

    combined = " ".join(candidates).casefold()
    assert all(term in combined for term in required)
    assert all(term not in combined for term in forbidden)
    assert len(set(candidates)) == 2


def test_should_retry_requires_incomplete_history_and_current_evidence():
    from fivewhys.desk.engine import should_retry

    state = retry_state()
    assert should_retry(state, QUESTION)
    assert not should_retry({**state, "retry_count": 2}, QUESTION)
    for reason in ("verified", "conflict", "invalid_result", "tool_error", "timeout"):
        assert not should_retry({**state, "reason": reason}, QUESTION)
    missing = retry_state()
    next(step for step in missing["steps"] if step["tool"] == "search_logs")["output"] = []
    assert not should_retry(missing, QUESTION)


def test_historical_retry_does_not_expand_a_named_report_comparison():
    session = RetrySession([[]])

    result = run_retry_session(session, "Compare the DNS resolution and disk full logging reports")

    assert result["reason"] == "insufficient_evidence"
    assert result["retry_count"] == 0
    assert session.past_calls == 2
    assert len(result["steps"]) == len(result["plan"]) == 2
    assert all(call["tool"] == "search_past_incidents" for call in session.calls)


def test_historical_retry_recovers_through_real_stdio_search():
    past_calls = 0

    def hide_first_report(name, rows):
        nonlocal past_calls
        if name == "search_past_incidents":
            past_calls += 1
            if past_calls == 1:
                return []
        return rows

    result = asyncio.run(investigate(QUESTION, _result_hook=hide_first_report))

    assert result["status"] == "answered"
    assert result["reason"] == "verified"
    assert result["retry_count"] == 1
    assert past_calls == 2
    assert result["steps"][0]["output"] == []
    assert result["steps"][-1]["tool"] == "search_past_incidents"
    assert result["steps"][-1]["output"]
    assert result["citations"][-1]["text"] in {
        row["text"] for row in result["steps"][-1]["output"]
    }


def test_historical_retry_accepts_the_reported_order_latency_example():
    session = RetrySession([[], [DOC]])

    result = run_retry_session(session, "주문 서비스 응답이 느려졌어")

    assert result["reason"] == "verified"
    assert result["status"] == "answered"
    assert result["retry_count"] == 1
    assert session.past_calls == 2
    assert "응답 지연" in result["retry_query"]
    assert "HikariPool" in result["retry_query"]


@pytest.mark.parametrize("missing_attempts", [1, 2])
def test_retry_recovers_missing_report(missing_attempts):
    report_reads = 0
    planner_calls = 0

    def hide_missing_report(name, rows):
        nonlocal report_reads
        if name == "search_past_incidents":
            report_reads += 1
            if report_reads <= missing_attempts:
                return []
        return rows

    async def planner(question, specs):
        nonlocal planner_calls
        planner_calls += 1
        return await offline_plan(question, specs)

    session = RetrySession([[DOC]])
    result = run_retry_session(session, planner=planner, _result_hook=hide_missing_report)

    assert result["status"] == "answered"
    assert result["reason"] == "verified"
    assert result["retry_count"] == missing_attempts
    assert report_reads == session.past_calls == missing_attempts + 1
    assert planner_calls == result["model_calls"] == 1
    searches = [step for step in result["steps"] if step["tool"] == "search_past_incidents"]
    assert [step["output"] for step in searches] == [[]] * missing_attempts + [[DOC]]


def test_retry_stops_at_limit():
    # A fourth search would succeed, so an accidental extra attempt cannot pass.
    session = RetrySession([[], [], [], [DOC]])

    result = run_retry_session(session)

    assert result["status"] == "withheld"
    assert result["reason"] == "insufficient_evidence"
    assert result["retry_count"] == 2
    assert session.past_calls == 3
    assert len(result["steps"]) == 5
    assert all(step["status"] == "ok" for step in result["steps"])
    assert result["citations"] == []
    assert len(set(result["search_history"])) == 3


@pytest.mark.parametrize(("logs", "reason"), [
    ([], "insufficient_evidence"),
    ([{**LOG, "level": "INFO"}], "insufficient_evidence"),
    ([{**LOG, "ts": "2026-07-02T14:05:00+09:00"}], "insufficient_evidence"),
    ([{**LOG, "service": "notification-service"}], "invalid_result"),
], ids=["absent", "informational", "outside-current-window", "another-service"])
def test_no_retry_without_current_log(logs, reason):
    session = RetrySession([[], [DOC]], logs=logs)

    result = run_retry_session(session)

    assert result["status"] == "withheld"
    assert result["reason"] == reason
    assert result["retry_count"] == 0
    assert result["retry_query"] is None
    assert session.past_calls == len(result["search_history"]) == 1
    assert result["citations"] == []


@pytest.mark.parametrize("conflict_source", ["log", "change", "report"])
def test_no_retry_on_conflict(conflict_source):
    session = RetrySession([[], [DOC]])

    def conflicting_rows(name, rows):
        if conflict_source == "log" and name == "search_logs":
            return [LOG, {**LOG, "message": "HikariPool-1 is healthy"}]
        if conflict_source == "change" and name == "list_change_events":
            return [CHANGE, {**CHANGE, "description": "주문 조회 customer_ref 조건 제거 v2.4.1"}]
        if conflict_source == "report" and name == "search_past_incidents":
            return [DOC, {**DOC, "score": 0.7}]
        return rows

    result = run_retry_session(session, _result_hook=conflicting_rows)

    assert result["status"] == "withheld"
    assert result["reason"] == "conflict"
    assert result["retry_count"] == 0
    assert session.past_calls == 1
    assert result["citations"] == []


@pytest.mark.parametrize(("tool", "invalid_rows"), [
    ("search_past_incidents", [{**DOC, "unrecognized_field": True}]),
    ("search_past_incidents", [{**DOC, "score": float("nan")}]),
    ("search_logs", [{**LOG, "id": "31"}]),
], ids=["unexpected-report-field", "non-finite-score", "invalid-log-id"])
def test_no_retry_on_invalid_result(tool, invalid_rows):
    session = RetrySession([[], [DOC]])

    result = run_retry_session(
        session,
        _result_hook=lambda name, rows: invalid_rows if name == tool else rows,
    )

    assert result["status"] == "withheld"
    assert result["reason"] == "invalid_result"
    assert result["retry_count"] == 0
    assert session.past_calls == 1
    assert result["steps"][-1]["tool"] == tool
    assert result["steps"][-1]["status"] == "invalid_result"
    assert result["citations"] == []


@pytest.mark.parametrize("duplicate", [
    "order service HikariPool timeout",
    "ＯＲＤＥＲ－ＳＥＲＶＩＣＥ ＨｉｋａｒｉＰｏｏｌ ｔｉｍｅｏｕｔ",
    "ORDER-SERVICE, HIKARIPOOL: TIMEOUT!",
])
def test_retry_query_is_unique(monkeypatch, duplicate):
    from fivewhys.desk import engine

    initial_query = "order-service HikariPool timeout"

    async def planner(question, specs):
        calls = await offline_plan(question, specs)
        calls[0]["input"]["query"] = initial_query
        return calls

    monkeypatch.setattr(engine, "rewrite_query", lambda *args: duplicate)
    session = RetrySession([[], [DOC]])
    result = run_retry_session(session, planner=planner)

    assert result["reason"] == "insufficient_evidence"
    assert result["retry_count"] == 0
    assert session.past_calls == 1
    assert result["search_history"] == [initial_query]
    assert result["retry_query"] is None


def test_retry_preserves_trace():
    first = {**DOC, "doc": "first-unmatched-report", "text": "요약\nHikariPool 메트릭 이름 안내."}
    second = {**DOC, "doc": "second-unmatched-report", "text": "요약\nHikariPool 고갈은 없었다."}
    session = RetrySession([[first], [second], [DOC]])

    result = run_retry_session(session)

    assert result["reason"] == "verified"
    assert result["retry_count"] == 2
    assert [{"tool": step["tool"], "input": step["input"]} for step in result["steps"]] == session.calls
    assert result["plan"] == session.calls[:3]
    assert [step["output"] for step in result["steps"]] == [[first], [LOG], [CHANGE], [second], [DOC]]
    searches = [call for call in session.calls if call["tool"] == "search_past_incidents"]
    assert result["search_history"] == [call["input"]["query"] for call in searches]
    assert result["plan"][0]["input"]["query"] == result["search_history"][0]
    assert result["retry_query"] == result["search_history"][-1]


def test_retry_timeout():
    class SecondRetryStalls(RetrySession):
        async def call_tool(self, name, args):
            if name == "search_past_incidents" and self.past_calls == 2:
                self.stall_retry = True
            return await super().call_tool(name, args)

    session = SecondRetryStalls([[]])

    result = run_retry_session(session, timeout_seconds=0.2)

    assert result["status"] == "withheld"
    assert result["reason"] == "timeout"
    assert result["retry_count"] == 2
    assert session.past_calls == 3
    assert session.cancelled
    assert len(result["steps"]) == 5
    assert all(step["status"] == "ok" for step in result["steps"][:-1])
    assert result["steps"][-1]["status"] == "timeout"
    assert result["steps"][-1]["tool"] == "search_past_incidents"
    assert result["steps"][-1]["output"] == []
    assert result["steps"][-1]["input"]["query"] == result["search_history"][-1] == result["retry_query"]
    assert result["citations"] == []


@pytest.mark.parametrize("service_filtered", [False, True], ids=["unfiltered", "order-service-filter"])
def test_retry_uses_confirmed_evidence(service_filtered):
    unrelated = {**DOC, "doc": "unconfirmed-cause", "text": "요약\n다른 장애의 원인은 deadlock과 full scan이었다."}
    logs = [
        {**LOG, "id": 29, "service": "payment-service", "message": "deadlock from full scan"},
        {**LOG, "id": 30, "level": "INFO", "message": "mysql customer_ref slow query advisory"},
        LOG,
    ]
    session = RetrySession([[unrelated], [], [DOC]], logs=logs)

    async def planner(question, specs):
        calls = await offline_plan(question, specs)
        calls[0]["input"]["query"] = "order-service deadlock full scan"
        # An unfiltered read may return several services; evidence selects the valid order log.
        if not service_filtered:
            calls[1]["input"].pop("service")
        return calls

    result = run_retry_session(session, "주문 서비스 응답이 느려졌어", planner=planner)

    log_step = next(step for step in result["steps"] if step["tool"] == "search_logs")
    assert ("service" in log_step["input"]) == service_filtered
    if service_filtered:
        assert result["status"] == "withheld"
        assert result["reason"] == "invalid_result"
        assert result["retry_count"] == 0
        assert session.past_calls == 1
        assert [call["tool"] for call in session.calls] == ["search_past_incidents", "search_logs"]
        assert log_step["status"] == "invalid_result"
        assert log_step["output"] == result["citations"] == []
        return
    assert result["status"] == "answered"
    assert result["reason"] == "verified"
    assert result["retry_count"] == 2
    assert session.past_calls == 3
    queries = result["search_history"][1:]
    assert len(queries) == 2
    assert all("hikaripool" in query.casefold() for query in queries)
    assert "응답 지연" in queries[0] and "latency" in queries[1]
    for query in queries:
        assert not any(term in query.casefold() for term in (
            "deadlock", "full scan", "customer_ref", "slow query", "payment", "고갈", "exhaust",
        ))
    citation = next(ref for ref in result["citations"] if ref["id"].startswith("log:"))
    assert citation["id"] == "log:31"
    assert citation["text"] == LOG["message"]


@pytest.mark.parametrize(("question", "supported"), [
    ("주문 서비스 응답이 느려졌어", True),
    ("주문 조회 API 응답이 느려졌어", True),
    ("주문 생성 API가 느려졌어", True),
    ("주문 API 지연 알림을 받았어. 원인을 조사해 줘.", True),
    ("주문 API가 느려졌다는 알림을 받았어", True),
    ("알림을 받았는데 주문 API가 느려졌어", True),
    ("주문 알림은 정상이고 주문 API가 느려졌어", True),
    ("주문 API 지연 원인 조사 방법을 추천해 줘", True),
    ("recommend a fix for order API timeout", True),
    ("주문 알림이 느려졌어", False),
    ("주문 추천 모델 응답이 느려졌어", False),
    ("주문 배송이 느려졌어", False),
    ("주문 알림 API 응답이 느려졌어", False),
    ("주문 서비스의 알림 응답이 느려졌어", False),
    ("order-service notification timeout", False),
    ("느려진 주문 알림", False),
    ("느린 주문 배송", False),
    ("Investigate delayed order notifications", False),
    ("주문 알림만 느려졌어", False),
    ("주문 배송만 느려졌어", False),
    ("주문 알림이 왜 느려졌어", False),
    ("주문 조회 API와 배송 API가 모두 느려졌어", False),
])
def test_unrelated_latency_is_withheld(question, supported):
    opened = 0
    planned = 0
    session = RetrySession([[DOC]])

    @asynccontextmanager
    async def factory():
        nonlocal opened
        opened += 1
        yield session

    async def planner(question, specs):
        nonlocal planned
        planned += 1
        return await offline_plan(question, specs)

    result = asyncio.run(investigate(question, planner=planner, session_factory=factory))

    if supported:
        assert result["status"] == "answered"
        assert result["reason"] == "verified"
        assert opened == planned == result["model_calls"] == 1
        assert len(session.calls) == len(result["steps"]) == 3
    else:
        assert result["status"] == "withheld"
        assert result["reason"] == "out_of_scope"
        assert opened == planned == result["model_calls"] == 0
        assert session.calls == result["steps"] == result["citations"] == []
        assert result["search_history"] == []
        assert result["retry_query"] is None
    assert result["retry_count"] == 0


@pytest.mark.parametrize(("missing_second", "unrelated_current"), [
    (False, False), (True, False), (False, True),
])
def test_comparison_does_not_retry(missing_second, unrelated_current):
    from fivewhys.desk.comparison import resolve_comparison

    question = "How do the Kafka consumer lag and TLS certificate expiry incident reports differ?"
    comparison = resolve_comparison(question)
    first = {**DOC, "doc": comparison.reports[0].doc, "section": "근본 원인",
             "text": "근본 원인\n컨슈머 처리 지연으로 메시지가 누적되었다."}
    second = {**DOC, "doc": comparison.reports[1].doc, "section": "근본 원인",
              "text": "근본 원인\n인증서 만료로 TLS 연결이 실패했다."}
    session = RetrySession([[first], [] if missing_second else [second], [DOC]])
    if unrelated_current:
        question = "현재 주문 알림이 느려졌어. Kafka consumer lag 보고서와 TLS certificate expiry 보고서의 원인을 비교해 줘."

    result = run_retry_session(session, question)

    if unrelated_current:
        assert result["status"] == "withheld"
        assert result["reason"] == "out_of_scope"
        assert result["retry_count"] == 0
        assert result["retry_query"] is None
        assert result["model_calls"] == 0
        assert session.calls == result["steps"] == result["citations"] == []
        return
    assert result["status"] == ("withheld" if missing_second else "answered")
    assert result["reason"] == ("insufficient_evidence" if missing_second else "verified")
    assert result["retry_count"] == 0
    assert result["retry_query"] is None
    assert session.past_calls == len(result["plan"]) == len(result["steps"]) == 2
    assert all(call["tool"] == "search_past_incidents" for call in session.calls)
    assert [call["input"]["doc"] for call in session.calls] == [first["doc"], second["doc"]]
    assert all(call["input"]["section"] == "근본 원인" for call in session.calls)
    assert len(result["citations"]) == (0 if missing_second else 2)


def test_retry_preserves_citations():
    earlier = {**DOC, "doc": "revisited-report", "text": "요약\nHikariPool 고갈은 없었다."}
    final = {**earlier, "section": "근본 원인",
             "text": "근본 원인\norder-service HikariPool 연결 풀이 고갈되었다."}
    unrelated = {**DOC, "doc": "payment-report",
                 "text": "요약\npayment-service HikariPool 연결 풀이 고갈되었다."}
    session = RetrySession([[earlier], [unrelated, final]])

    result = run_retry_session(session)

    assert result["reason"] == "verified"
    assert result["retry_count"] == 1
    assert len(result["citations"]) == 3
    refs = {ref["id"].split(":", 1)[0]: ref for ref in result["citations"]}
    assert refs["change"]["id"] == "change:2"
    assert refs["change"]["text"] == CHANGE["description"]
    assert refs["log"]["id"] == "log:31"
    assert refs["log"]["text"] == LOG["message"]
    assert refs["doc"]["text"] == final["text"]
    assert refs["doc"]["source"] == "postmortems/revisited-report.md · 근본 원인"
    assert refs["doc"]["id"].startswith("doc:revisited-report:")
    assert result["steps"][0]["output"] == [earlier]
    assert result["steps"][-1]["output"] == [unrelated, final]
    assert all(f"[{ref['id']}]" in result["answer"] for ref in result["citations"])
    assert "HikariPool 고갈은 없었다" not in result["answer"]
    assert "payment-service" not in result["answer"]
