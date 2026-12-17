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
    ("missing", "insufficient_evidence"), ("duplicate", "conflict"), ("swapped", "conflict"),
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
    assert result["citations"] == []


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
    assert result["reason"] == "insufficient_evidence"
    assert result["citations"] == []
    outputs = {step["tool"]: step["output"] for step in result["steps"]}
    assert outputs["list_change_events"] == [CHANGE]
    assert outputs["search_past_incidents"] == [DOC]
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


def test_504_needs_gateway_witness():
    result = asyncio.run(investigate("주문 서비스 504 오류 원인을 조사해 줘.", session_factory=stub))

    assert result["status"] == "withheld"
    assert result["reason"] == "insufficient_evidence"
    assert result["citations"] == []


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
