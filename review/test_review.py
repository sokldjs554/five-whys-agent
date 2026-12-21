"""Codex review only. Run from a clean copy of the lab with PYTHONPATH=src.
The first 10 cases deliberately check additional evidence requirements.
"""
import asyncio
import importlib.util
from pathlib import Path
import pytest
from fivewhys.desk.engine import investigate, offline_plan
from fivewhys.desk.evidence import current_log_query

spec = importlib.util.spec_from_file_location("fixtures_from_lab",Path("tests/test_desk_engine.py"))
lab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lab)


@pytest.mark.parametrize("subject", [
    "payment-service", "payment-service에서", "결제 서비스에서",
    "payment-v2-service", "payment-service 장애 보고서. 해당 서비스에서",
], ids=["separate-name","korean-particle","korean-name","number-in-name","sentence-context"])
def test_reject_foreign_report(subject):
    doc = {**lab.DOC, "text": f"요약\n{subject} HikariPool 연결 풀이 고갈되었다."}
    result = lab.run(_result_hook=lambda name, rows: [doc] if name == "search_past_incidents" else rows)
    assert result["status"] == "withheld", result["answer"]
    assert result["citations"] == []


@pytest.mark.parametrize("message", [
    "order-service upstream timeout HTTP 504",
    "order-service upstream timeout HTTP 503 request_id=15042",
    "order-service upstream timeout HTTP 503 request_id=504",
    "preorder-service upstream timeout HTTP 504",
], ids=["real-504", "id-overlap", "id-equals-504", "service-substring"])
def test_gateway_message(message):
    log = {**lab.LOG, "service": "api-gateway", "message":message}
    doc = {**lab.DOC, "text": "요약\n주문 서비스 HikariPool 연결 풀이 고갈되었다."}
    fixture = {"search_logs":[log], "search_past_incidents":[doc]}
    result = asyncio.run(investigate("주문 서비스 504 오류 원인을 조사해 줘.",session_factory=lab.stub,
        _result_hook=lambda name, rows: fixture.get(name,rows)))
    expected = "answered" if message == "order-service upstream timeout HTTP 504" else "withheld"
    assert result["status"] == expected, result["answer"]


def test_request_number_is_not_http_status():
    q = "주문 서비스 요청 15042의 장애 원인을 조사해 줘."
    plan = asyncio.run(offline_plan(q, []))
    log = next(x["input"] for x in plan if x["tool"] == "search_logs")
    assert log["service"] == "order-service", log


def test_duplicate_nested_object_key():
    from fivewhys.desk.local_model import parse_plan, LocalModelError
    with pytest.raises(LocalModelError):
        parse_plan('{"first_tool":"search_logs","log_query":{"a":1,"a":2},"report_query":"pool"}')


def test_first_rank_with_repeated_misses():
    from fivewhys.evaluation.ranking import mean_reciprocal_rank
    assert mean_reciprocal_rank([(["X","X","A"], {"A"}),([],{"B"})]) == pytest.approx(1/6)
