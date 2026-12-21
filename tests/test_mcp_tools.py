"""Validate MCP records against the request before they become evidence."""

import asyncio
from contextlib import asynccontextmanager
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from fivewhys.desk.engine import investigate
from fivewhys.desk.mcp_tools import DeskError, INPUTS, read_rows


LOG = {
    "id": 501, "ts": "2026-07-03T14:05:00+09:00", "service": "order-service",
    "level": "ERROR", "component": "db-pool",
    "message": "HikariPool-1 Connection is not available, request timed out",
}
CHANGE = {
    "id": 906, "ts": "2026-07-03T13:20:00+09:00", "service": "order-service",
    "kind": "deploy", "description": "주문 조회 customer_ref 조건 추가 v2.4.0",
}
DOCUMENT = {
    "doc": "archived-pool-incident", "section": "요약",
    "text": "요약\n주문 서비스 HikariPool 연결 풀이 고갈되었다.", "score": 0.42,
}
RECORDS = {
    "search_logs": LOG, "list_change_events": CHANGE,
    "search_past_incidents": DOCUMENT,
}
ARGUMENTS = {
    "search_logs": {"query": "connection", "limit": 5},
    "list_change_events": {},
    "search_past_incidents": {"query": "pool", "k": 4},
}


def response_for(rows):
    return SimpleNamespace(
        isError=False,
        content=[SimpleNamespace(type="text", text=json.dumps(rows, ensure_ascii=False))],
    )


class StubSession:
    def __init__(self, response):
        self.response = response
        self.calls = []

    async def initialize(self):
        pass

    async def list_tools(self):
        return SimpleNamespace(tools=[
            SimpleNamespace(name=name, description=name) for name in INPUTS
        ])

    async def call_tool(self, name, args):
        self.calls.append({"tool": name, "input": dict(args)})
        return self.response


def read(tool, rows, *, hook=None, **filters):
    args = {**ARGUMENTS[tool], **filters}
    session = StubSession(response_for(rows))
    result = asyncio.run(read_rows(session, {"tool": tool, "input": args}, hook))
    assert session.calls == [{"tool": tool, "input": args}]
    return result


def assert_rejected(tool, rows, *, reason="invalid_result", **filters):
    with pytest.raises(DeskError) as error:
        read(tool, rows, **filters)
    assert error.value.reason == reason


def test_log_filters_match_without_changing_returned_records():
    row = {**LOG, "service": "api-gateway", "level": "WARN"}
    assert read("search_logs", [row], service="api-gateway", level="WARN") == [row]


@pytest.mark.parametrize("filters", [
    {"service": "api-gateway"},
    {"level": "WARN"},
    {"service": "order-service", "level": "WARN"},
])
def test_log_request_mismatch_is_invalid(filters):
    assert_rejected("search_logs", [LOG], **filters)


@pytest.mark.parametrize("filters", [{}, {"service": None, "level": None}])
def test_unset_log_filters_allow_different_services_and_levels(filters):
    other = {**LOG, "id": 502, "service": "api-gateway", "level": "WARN"}
    assert read("search_logs", [LOG, other], **filters) == [LOG, other]


def test_only_the_requested_log_filter_is_checked():
    warning = {**LOG, "id": 502, "level": "WARN"}
    gateway = {**LOG, "id": 503, "service": "api-gateway"}
    assert read("search_logs", [LOG, warning], service="order-service") == [LOG, warning]
    assert read("search_logs", [LOG, gateway], level="ERROR") == [LOG, gateway]


@pytest.mark.parametrize("timestamp", [
    "2026-07-03T14:05:00+09:00", "2026-07-03T05:05:00Z",
    "2026-07-03T00:05:00.123456-05:00",
])
def test_valid_timestamp_is_preserved_verbatim(timestamp):
    row = {**LOG, "ts": timestamp}
    assert read("search_logs", [row])[0]["ts"] == timestamp


@pytest.mark.parametrize("timestamp", [
    "not-a-timestamp", "2026-07-03", "2026-07-03T14:05:00",
    "2026-02-30T14:05:00+09:00", "2026-07-03T14:05:00+25:00", " \t\n",
])
def test_invalid_log_timestamp_is_rejected(timestamp):
    assert_rejected("search_logs", [{**LOG, "ts": timestamp}])


@pytest.mark.parametrize("timestamp", ["invalid", "2026-07-03T13:20:00"])
def test_change_event_timestamp_is_validated(timestamp):
    assert_rejected("list_change_events", [{**CHANGE, "ts": timestamp}])


@pytest.mark.parametrize("filters", [
    {"doc": "archived-cache-stampede"},
    {"section": "근본 원인"},
])
def test_document_request_mismatch_is_invalid(filters):
    assert_rejected("search_past_incidents", [DOCUMENT], **filters)


def test_document_filters_match_without_rewriting_citation_text():
    row = {**DOCUMENT, "section": "근본 원인", "text": "근본 원인\n  연결 점유가 길어졌다.  "}
    assert read("search_past_incidents", [row], doc=row["doc"], section=row["section"]) == [row]


@pytest.mark.parametrize("filters", [{}, {"doc": None, "section": None}])
def test_unset_document_filters_allow_different_documents_and_sections(filters):
    other = {**DOCUMENT, "doc": "another-report", "section": "근본 원인"}
    assert read("search_past_incidents", [DOCUMENT, other], **filters) == [DOCUMENT, other]


def test_only_the_requested_document_filter_is_checked():
    root_cause = {**DOCUMENT, "section": "근본 원인"}
    other = {**DOCUMENT, "doc": "another-report"}
    assert read("search_past_incidents", [DOCUMENT, root_cause], doc=DOCUMENT["doc"]) == [DOCUMENT, root_cause]
    assert read("search_past_incidents", [DOCUMENT, other], section="요약") == [DOCUMENT, other]


@pytest.mark.parametrize("text", ["", "   ", "\r\n\t", "\u2003"])
def test_blank_document_text_is_invalid(text):
    assert_rejected("search_past_incidents", [{**DOCUMENT, "text": text}])


@pytest.mark.parametrize("score", [-0.01, float("nan"), float("inf"), float("-inf"), "0.5", True, None])
def test_invalid_document_score_is_rejected(score):
    assert_rejected("search_past_incidents", [{**DOCUMENT, "score": score}])


@pytest.mark.parametrize("score", [0.0, 0.125, 2.5])
def test_finite_nonnegative_scores_are_not_treated_as_probabilities(score):
    row = {**DOCUMENT, "score": score}
    assert read("search_past_incidents", [row]) == [row]


@pytest.mark.parametrize("tool", list(RECORDS))
def test_identical_duplicates_are_removed_in_first_seen_order(tool):
    first = RECORDS[tool]
    second = ({**first, "doc": "another-report"} if tool == "search_past_incidents"
              else {**first, "id": first["id"] + 1})
    rows = [first, second, dict(first), dict(second)]
    original = deepcopy(rows)

    assert read(tool, rows) == [first, second]
    assert rows == original


@pytest.mark.parametrize(("tool", "changed_field", "changed_value"), [
    ("search_logs", "message", "HikariPool is healthy"),
    ("search_logs", "level", "WARN"),
    ("search_logs", "ts", "2026-07-03T14:06:00+09:00"),
    ("list_change_events", "description", "다른 배포 변경"),
    ("list_change_events", "kind", "config"),
])
def test_same_record_id_with_different_content_is_a_conflict(tool, changed_field, changed_value):
    row = RECORDS[tool]
    assert_rejected(tool, [row, {**row, changed_field: changed_value}], reason="conflict")


def test_same_document_chunk_with_different_score_is_a_conflict():
    assert_rejected("search_past_incidents", [DOCUMENT, {**DOCUMENT, "score": 0.11}], reason="conflict")


def test_distinct_document_chunks_in_one_section_are_preserved():
    second = {**DOCUMENT, "text": "요약\n이후 연결 대기 요청이 누적되었다.", "score": 0.17}
    assert read("search_past_incidents", [DOCUMENT, second]) == [DOCUMENT, second]


@pytest.mark.parametrize("tool", list(RECORDS))
def test_empty_result_is_normal(tool):
    assert read(tool, []) == []


@pytest.mark.parametrize(("tool", "count", "filters"), [
    ("search_logs", 2, {"limit": 1}),
    ("search_past_incidents", 2, {"k": 1}),
    ("list_change_events", 33, {}),
])
def test_result_count_is_checked_before_deduplication(tool, count, filters):
    assert_rejected(tool, [RECORDS[tool]] * count, **filters)


@pytest.mark.parametrize(("tool", "valid", "invalid", "filters"), [
    ("search_logs", LOG, {**LOG, "id": 502, "service": "mysql"}, {"service": "order-service"}),
    ("search_past_incidents", DOCUMENT, {**DOCUMENT, "doc": "wrong-report"}, {"doc": DOCUMENT["doc"]}),
])
def test_one_mismatching_row_rejects_the_whole_response(tool, valid, invalid, filters):
    assert_rejected(tool, [valid, invalid], **filters)


def test_result_hook_cannot_bypass_request_validation():
    with pytest.raises(DeskError) as error:
        read("search_logs", [LOG], service="order-service",
             hook=lambda name, rows: [{**rows[0], "service": "api-gateway"}])
    assert error.value.reason == "invalid_result"


@pytest.mark.parametrize("payload", ["[}", "{}", "null", "[]" + " " * 64_000])
def test_malformed_or_oversized_json_is_rejected(payload):
    response = SimpleNamespace(isError=False, content=[SimpleNamespace(type="text", text=payload)])
    session = StubSession(response)
    with pytest.raises(DeskError) as error:
        asyncio.run(read_rows(session, {"tool": "search_logs", "input": ARGUMENTS["search_logs"]}))
    assert error.value.reason == "invalid_result"


@pytest.mark.parametrize("content", [[], [SimpleNamespace(type="image")],
                                     [SimpleNamespace(type="text", text="[]")] * 2])
def test_invalid_content_shape_is_rejected(content):
    session = StubSession(SimpleNamespace(isError=False, content=content))
    with pytest.raises(DeskError) as error:
        asyncio.run(read_rows(session, {"tool": "search_logs", "input": ARGUMENTS["search_logs"]}))
    assert error.value.reason == "invalid_result"


@pytest.mark.parametrize("error_flag", ["isError", "is_error"])
def test_tool_error_remains_distinct_from_empty_results(error_flag):
    session = StubSession(SimpleNamespace(**{error_flag: True}, content=[]))
    with pytest.raises(DeskError) as error:
        asyncio.run(read_rows(session, {"tool": "search_logs", "input": ARGUMENTS["search_logs"]}))
    assert error.value.reason == "tool_error"


class InvestigationSession(StubSession):
    def __init__(self, reports, *, log=LOG):
        super().__init__(None)
        self.reports = reports
        self.log = log
        self.report_calls = 0

    async def call_tool(self, name, args):
        self.calls.append({"tool": name, "input": dict(args)})
        if name == "search_past_incidents":
            rows = self.reports[min(self.report_calls, len(self.reports) - 1)]
            self.report_calls += 1
        else:
            rows = [self.log] if name == "search_logs" else [CHANGE]
        return response_for(rows)


def investigate_with(session):
    @asynccontextmanager
    async def factory():
        yield session

    return asyncio.run(investigate("주문 서비스 응답 지연의 원인을 조사해 줘", session_factory=factory))


@pytest.mark.parametrize("missing_attempts", [1, 2])
def test_empty_report_results_still_allow_retrieval_retry(missing_attempts):
    session = InvestigationSession([*([[]] * missing_attempts), [DOCUMENT]])

    result = investigate_with(session)

    assert result["status"] == "answered"
    assert result["reason"] == "verified"
    assert result["retry_count"] == missing_attempts
    assert session.report_calls == missing_attempts + 1
    assert result["steps"][0]["status"] == "ok"
    assert result["steps"][0]["output"] == []
    assert len(result["citations"]) == 3


def test_scope_invalid_log_stops_before_retry_or_later_reads():
    session = InvestigationSession([[], [DOCUMENT]], log={**LOG, "service": "api-gateway"})

    result = investigate_with(session)

    assert result["status"] == "withheld"
    assert result["reason"] == "invalid_result"
    assert result["retry_count"] == 0
    assert session.report_calls == 1
    assert [call["tool"] for call in session.calls] == ["search_past_incidents", "search_logs"]
    assert result["steps"][-1]["status"] == "invalid_result"
    assert result["steps"][-1]["output"] == result["citations"] == []


def test_invalid_report_on_retry_is_not_retried_again():
    session = InvestigationSession([[], [{**DOCUMENT, "text": " \n\t"}], [DOCUMENT]])

    result = investigate_with(session)

    assert result["status"] == "withheld"
    assert result["reason"] == "invalid_result"
    assert result["retry_count"] == 1
    assert session.report_calls == 2
    assert result["steps"][-1]["tool"] == "search_past_incidents"
    assert result["steps"][-1]["status"] == "invalid_result"
    assert result["steps"][-1]["output"] == result["citations"] == []


def test_reject_service_mismatch():
    gateway = {**LOG, "id": 511, "service": "api-gateway"}
    assert_rejected("search_logs", [gateway, LOG], service="api-gateway")


@pytest.mark.parametrize(("requested", "returned"), [("WARN", "ERROR"), ("ERROR", "WARN")])
def test_reject_level_mismatch(requested, returned):
    assert_rejected("search_logs", [{**LOG, "level": returned}], level=requested)


@pytest.mark.parametrize("timestamp", ["2026-13-03T14:05:00+09:00", "2026-07-03T25:05:00Z"])
def test_reject_invalid_timestamp(timestamp):
    assert_rejected("search_logs", [{**LOG, "ts": timestamp}], service=LOG["service"])


@pytest.mark.parametrize("timestamp", ["2026-07-03T14:05:00.123456", "2026-07-03 14:05:00"])
def test_reject_naive_timestamp(timestamp):
    assert_rejected("search_logs", [{**LOG, "ts": timestamp}])


@pytest.mark.parametrize("copies", [1, 2])
def test_reject_document_mismatch(copies):
    # A wrong document remains invalid even when it also violates the one-row contract.
    assert_rejected("search_past_incidents", [DOCUMENT] * copies,
                    doc="archived-cache-stampede", section=DOCUMENT["section"], k=2)


def test_reject_section_mismatch():
    assert_rejected("search_past_incidents", [DOCUMENT, dict(DOCUMENT)],
                    doc=DOCUMENT["doc"], section="근본 원인", k=2)


@pytest.mark.parametrize("body", ["\u00a0", " \n\t\u00a0 "])
def test_reject_blank_document(body):
    assert_rejected("search_past_incidents", [{**DOCUMENT, "text": body}],
                    doc=DOCUMENT["doc"], section=DOCUMENT["section"])


@pytest.mark.parametrize("score", [-0.5, float("nan"), float("inf"), float("-inf")])
def test_reject_invalid_score(score):
    assert_rejected("search_past_incidents", [{**DOCUMENT, "score": score}],
                    doc=DOCUMENT["doc"], section=DOCUMENT["section"])


@pytest.mark.parametrize(("tool", "filters"), [
    ("search_logs", {}),
    ("list_change_events", {}),
    ("search_past_incidents", {}),
    ("search_past_incidents", {"doc": None, "section": None}),
    ("search_past_incidents", {"doc": DOCUMENT["doc"]}),
    ("search_past_incidents", {"section": DOCUMENT["section"]}),
    ("search_past_incidents", {"doc": DOCUMENT["doc"], "section": None}),
    ("search_past_incidents", {"doc": None, "section": DOCUMENT["section"]}),
])
def test_deduplicate_identical_records(tool, filters):
    first = RECORDS[tool]
    second = ({**first, "text": "요약\n연결 대기 요청이 누적되었다."}
              if tool == "search_past_incidents" else {**first, "id": first["id"] + 1})
    rows = [first, dict(first), second, dict(first)]
    original = deepcopy(rows)

    assert read(tool, rows, **filters) == [first, second]
    assert rows == original


@pytest.mark.parametrize(("tool", "conflicting"), [
    ("search_logs", {**LOG, "message": "A different log with the same ID"}),
    ("list_change_events", {**CHANGE, "description": "A different change with the same ID"}),
    ("search_past_incidents", {**DOCUMENT, "score": 0.73}),
])
def test_reject_conflicting_records(tool, conflicting):
    first = RECORDS[tool]
    between = ({**first, "doc": "another-archive"} if tool == "search_past_incidents"
               else {**first, "id": first["id"] + 1})
    assert_rejected(tool, [first, between, conflicting], reason="conflict")


@pytest.mark.parametrize(("tool", "filters"), [
    ("search_logs", {"service": "api-gateway", "level": "WARN"}),
    ("list_change_events", {}),
    ("search_past_incidents", {}),
    ("search_past_incidents", {"doc": DOCUMENT["doc"], "section": "근본 원인", "k": 2}),
])
def test_allow_empty_results(tool, filters):
    assert read(tool, [], **filters) == []


def test_preserve_distinct_chunks():
    second = {**DOCUMENT, "text": "요약\n최초 관측 이후 요청 대기가 증가했다.", "score": 0.12}
    rows = [DOCUMENT, second]
    original = deepcopy(rows)

    assert read("search_past_incidents", rows, doc=DOCUMENT["doc"]) == rows
    assert rows == original


@pytest.mark.parametrize(("variant", "copies", "limit", "reason"), [
    ("identical", 2, 2, "conflict"),
    ("identical", 3, 4, "conflict"),
    ("distinct-chunk", 2, 2, "conflict"),
    ("different-score", 2, 2, "conflict"),
    ("identical", 2, 1, "invalid_result"),
])
def test_reject_duplicate_scoped_reports(variant, copies, limit, reason):
    report = {**DOCUMENT, "section": "근본 원인",
              "text": "근본 원인\n연결 점유가 길어지면서 대기 요청이 누적되었다."}
    rows = [dict(report) for _ in range(copies)]
    if variant == "distinct-chunk":
        rows[-1]["text"] = "근본 원인\n이후 획득 가능한 연결이 없어 요청이 실패했다."
    elif variant == "different-score":
        rows[-1]["score"] = 0.13
    original = deepcopy(rows)

    assert_rejected("search_past_incidents", rows, reason=reason,
                    doc=report["doc"], section=report["section"], k=limit)
    assert rows == original


@pytest.mark.parametrize("tool,field", [
    ("search_logs", "service"), ("list_change_events", "id"), ("search_past_incidents", "doc"),
])
def test_ambiguous_json_never_reaches_evidence(tool, field):
    raw = response_for([RECORDS[tool]])
    raw.content[0].text = '[{"' + field + '":"other",' + raw.content[0].text[2:]
    with pytest.raises(DeskError) as exc:
        asyncio.run(read_rows(StubSession(raw), {"tool":tool, "input":ARGUMENTS[tool]}))
    assert exc.value.reason == "invalid_result"
