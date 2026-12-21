import asyncio

import pytest

from fivewhys.desk.local_model import LocalModelError, LocalPlanner, MODEL, TOOLS, parse_plan


SPECS = [{"name": name, "description": name} for name in TOOLS]


def completion(content):
    return {
        "id": "test-response",
        "model": MODEL,
        "choices": [{"finish_reason": "stop", "message": {"content": content}}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5},
    }


def test_local_plan_prioritizes_selected_evidence_and_clears_failed_usage(monkeypatch):
    planner = LocalPlanner(version="v1")
    response = completion(
        '{"first_tool":"list_change_events","log_query":"timeout","report_query":"pool"}'
    )
    monkeypatch.setattr(planner, "_post", lambda payload: response)

    async def run():
        calls = await planner("Check deploys first, then pool timeouts", SPECS)
        assert calls == [
            {"tool": "list_change_events", "input": {}},
            {"tool": "search_logs", "input": {"query": "timeout", "limit": 5}},
            {"tool": "search_past_incidents", "input": {"query": "pool", "k": 4}},
        ]
        assert planner.last_usage["request_id"] == "test-response"
        response["choices"][0]["finish_reason"] = "length"
        with pytest.raises(LocalModelError):
            await planner("Check deploys first", SPECS)
        assert planner.last_usage == {}

    asyncio.run(run())


@pytest.mark.parametrize(
    "content",
    [
        "{}",
        "broken",
        '{"first_tool":"write_to_database"}',
        '{"first_tool":"search_logs","log_query":" ","report_query":"pool"}',
        '{"first_tool":"write_to_database","log_query":"timeout","report_query":"pool"}',
        '{"first_tool":"search_logs","log_query":123,"report_query":"pool"}',
        '{"first_tool":"search_logs","log_query":"timeout","report_query":[]}',
        '{"first_tool":"search_logs","log_query":"' + "x" * 129 + '","report_query":"pool"}',
    ],
)
def test_malformed_model_result_stops_before_tool_execution(monkeypatch, content):
    planner = LocalPlanner()
    monkeypatch.setattr(planner, "_post", lambda payload: completion(content))
    with pytest.raises(LocalModelError):
        asyncio.run(planner("pool", SPECS))


@pytest.mark.parametrize(
    "question,term",
    [
        ("결제 메모리 OOM 재시작", "OutOfMemoryError"),
        ("TLS 인증서 갱신 실패", "SSL handshake"),
        ("디스크 고갈", "No space left on device"),
    ],
)
def test_glossary_retrieves_terms_across_independent_sources(question, term):
    from fivewhys.desk.vocabulary import relevant_vocabulary

    selected = relevant_vocabulary(question)
    assert any(term in options for options in selected.values())
    assert all(
        "HikariPool connection pool" not in options for options in selected.values()
    )
    assert relevant_vocabulary("unseen zeppelin") == {}


def test_vocabulary_plan_rejects_terms_not_offered(monkeypatch):
    planner = LocalPlanner()
    raw = completion(
        '{"first_tool":"search_logs","log_query":"invented","report_query":"OOMKiller"}'
    )
    monkeypatch.setattr(planner, "_post", lambda payload: raw)
    with pytest.raises(LocalModelError, match="outside"):
        asyncio.run(planner("결제 OOM", SPECS))


def test_report_body_disambiguates_component_and_http_error():
    from fivewhys.desk.vocabulary import grounded_vocabulary

    for question in ("order-service requests hang after a change", "api-gateway 504 order-service"):
        assert list(grounded_vocabulary(question)) == ["주문 API 커넥션 풀 고갈"]
    assert "SSL handshake" in sum(grounded_vocabulary("TLS 인증서 갱신 실패").values(), [])


def test_http_code_scopes_only_log_search(monkeypatch):
    planner = LocalPlanner()

    def reply(payload):
        schema = payload["response_format"]["json_schema"]["schema"]["properties"]
        assert schema["log_query"]["enum"] == ["504"]
        assert "HikariPool connection pool" in schema["report_query"]["enum"]
        return completion('{"first_tool":"search_logs","log_query":"504","report_query":"HikariPool connection pool"}')

    monkeypatch.setattr(planner, "_post", reply)
    calls = asyncio.run(planner("Why did order-service return 504?", SPECS))
    assert calls[0]["input"]["query"] == "504"


def test_missing_reply_is_a_component_search_not_a_presumed_error_code():
    from fivewhys.desk.evidence import current_log_query, missing_gateway_reply

    assert current_log_query("주문 중계기가 회신을 못 받았어요") == {
        "query": "upstream", "service": "api-gateway", "limit": 5
    }
    for question in ("주문 프록시가 회신을 받았습니다", "메일 회신을 못 받아 주문을 취소했어요",
                     "배송 프록시가 응답을 받지 못했습니다"):
        assert not missing_gateway_reply(question)


@pytest.mark.parametrize("suffix", [
    ',"first_tool":"search_logs"',
    ',"extra":true',
])
def test_ambiguous_plan(monkeypatch, suffix):
    planner = LocalPlanner(version="v1")
    raw = '{"first_tool":"list_change_events","log_query":"timeout","report_query":"pool"}'
    response = completion(raw)
    monkeypatch.setattr(planner, "_post", lambda payload: response)

    async def run():
        await planner("Check deploys first, then pool timeouts", SPECS)
        assert planner.last_usage["request_id"] == "test-response"
        response["choices"][0]["message"]["content"] = raw[:-1] + suffix + "}"
        with pytest.raises(LocalModelError):
            await planner("Check deploys first, then pool timeouts", SPECS)
        assert planner.last_usage == {}

    asyncio.run(run())


@pytest.mark.parametrize("raw", [
    "{",
    "[]",
    "null",
    "{}",
    '{"first_tool":"search_logs","log_query":"timeout"}',
    r'{"first_tool":"list_change_events","log_query":"timeout","report_query":"pool","\u0066irst_tool":"search_logs"}',
    '{"first_tool":"search_logs","log_query":NaN,"report_query":"pool"}',
])
def test_parse_plan_rejects_invalid_structure(raw):
    with pytest.raises(LocalModelError):
        parse_plan(raw)
