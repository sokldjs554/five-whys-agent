"""Bounded LangGraph investigation over a fresh MCP stdio session per request."""

from __future__ import annotations

import asyncio
import re
from typing import TypedDict
import unicodedata

from langgraph.graph import END, START, StateGraph

from fivewhys.desk.comparison import compare_evidence, expand_plan, resolve_comparison
from fivewhys.desk.evidence import current_evidence, current_log_query, in_scope, verify
from fivewhys.desk.mcp_tools import DeskError, desk_session, discover, read_rows, validate_plan

MESSAGES = {
    "out_of_scope": "현재 자료로 답할 수 있는 범위는 주문 서비스의 DB 커넥션 장애와 관련 배포 이력입니다.",
    "insufficient_evidence": "현재 로그, 배포 이력, 유사 장애 문서에서 일치하는 근거를 모두 찾지 못해 판단을 보류했습니다.",
    "conflict": "근거 기록이 서로 충돌하거나 배포 후보가 여러 개여서 원인 판단을 보류했습니다.",
    "invalid_plan": "조사 계획의 도구 또는 인자가 허용 범위를 벗어나 실행을 중단했습니다.",
    "invalid_result": "도구 응답을 검증할 수 없어 판단을 보류했습니다.",
    "tool_error": "근거를 읽는 도구가 실패해 판단을 보류했습니다.",
    "model_error": "모델에서 조사 계획을 받지 못해 판단을 보류했습니다.",
    "timeout": "조사 제한 시간을 초과해 판단을 보류했습니다.",
}

MAX_RETRIES = 2
GRAPH_RECURSION_LIMIT = 20


async def offline_plan(question: str, tools: list[dict]) -> list[dict]:
    """Deterministic query routing, also usable as a no-model evaluation baseline."""
    return [
        {"tool": "search_past_incidents", "input": {"query": "HikariPool connection pool " + question[:150], "k": 4}},
        {"tool": "search_logs", "input": current_log_query(question)},
        {"tool": "list_change_events", "input": {}},
    ]


class Investigation(TypedDict, total=False):
    plan: list[dict]
    steps: list[dict]
    reason: str
    answer: str
    citations: list[dict]
    retry_count: int
    search_history: list[str]
    retry_query: str | None


def _query_key(query: str) -> str:
    normalized = unicodedata.normalize("NFKC", query).casefold()
    return " ".join(re.findall(r"[a-z0-9_]+|[가-힣]+", normalized))


def _unused_query(query: str | None, state: Investigation) -> bool:
    if not isinstance(query, str) or not 0 < len(query) <= 200:
        return False
    key = _query_key(query)
    return bool(key) and key not in {_query_key(old) for old in state.get("search_history", [])}


def _confirmed_log(state: Investigation, question: str) -> dict | None:
    steps = state.get("steps", [])
    if not steps or any(step.get("status") != "ok" for step in steps):
        return None
    try:
        data = {step["tool"]: step["output"] for step in steps}
        _, log, _, _ = current_evidence(data, question)
        return log
    except (DeskError, KeyError, TypeError, ValueError):
        return None


def rewrite_query(question: str, state: Investigation) -> str | None:
    """Return an unused bilingual query grounded in the verified current log.

    The question may contribute a reported latency symptom. Failure mechanisms
    from unmatched reports or the initial plan are never added as observations.
    """
    log = _confirmed_log(state, question)
    if log is None:
        return None
    message = log["message"].casefold()
    terms = [("주문 서비스", "order-service")]
    # Use the observation accepted by log_observation, not unrelated terms in
    # the same message (for example, a note that no slow query was found).
    if log["service"] == "api-gateway":
        terms.extend((("api-gateway upstream HTTP 504", "api-gateway upstream HTTP 504"),
                      ("타임아웃", "timeout")))
    elif log["service"] == "mysql":
        terms.extend((("mysql customer_ref", "mysql customer_ref"), ("슬로우 쿼리", "slow query")))
    elif "hikaripool" in message and "not available" in message and "timed out" in message:
        terms.extend((("HikariPool", "HikariPool"), ("커넥션 획득 실패", "connection unavailable"),
                      ("타임아웃", "timeout")))
    elif "hikaripool" in message and "acquisition time" in message and "exceeds" in message:
        terms.extend((("HikariPool", "HikariPool"), ("커넥션 획득 지연", "connection acquisition latency")))
    elif "sqltransientconnectionexception" in message:
        terms.append(("SQLTransientConnectionException 연결 예외", "SQLTransientConnectionException connection exception"))
    else:
        return None
    if re.search(r"응답\s*지연|느려|느린|느리|latency", question, re.I):
        terms.append(("응답 지연", "latency"))
    for language in (0, 1):
        query = " ".join(dict.fromkeys(pair[language] for pair in terms))
        if _unused_query(query, state):
            return query
    return None


def should_retry(state: Investigation, question: str) -> bool:
    """Retry only a historical-evidence gap with valid current evidence."""
    if state.get("reason") != "insufficient_evidence" or state.get("retry_count", 0) >= MAX_RETRIES:
        return False
    if _confirmed_log(state, question) is None:
        return False
    return _unused_query(rewrite_query(question, state), state)


def graph_for(session, specs, question, planner, result_hook, trace, comparison):
    async def plan(_state):
        if planner is not None:
            trace["model_calls"] += 1
        try:
            raw = await (planner or offline_plan)(question, specs)
            calls = validate_plan(raw)
            if comparison:
                trace["proposed_plan"] = calls
                calls = expand_plan(calls, comparison)
        except (asyncio.TimeoutError, TimeoutError):
            return {"reason": "timeout"}
        except DeskError as error:
            return {"reason": error.reason}
        except Exception:
            return {"reason": "model_error"}
        finally:
            usage = getattr(planner, "last_usage", None)
            if isinstance(usage, dict):
                trace["model_usage"] = usage
        trace["plan"] = calls
        return {"plan": calls}

    async def read_call(state, call, *, retry=False):
        step = {**call, "status": "running", "output": []}
        history = list(state.get("search_history", []))
        retry_count = state.get("retry_count", 0) + int(retry)
        if call["tool"] == "search_past_incidents":
            history.append(call["input"]["query"])
        trace.update(search_history=history, retry_count=retry_count)
        # Keep a live trace, including the in-flight call if the outer deadline expires.
        trace["steps"].append(step)
        reason = ""
        try:
            rows = await read_rows(session, call, result_hook)
        except (asyncio.TimeoutError, TimeoutError):
            reason = "timeout"
        except DeskError as error:
            reason = error.reason
        except Exception:
            reason = "tool_error"
        else:
            step.update(status="ok", output=rows)
        if reason:
            step["status"] = reason
        return {"reason": reason, "steps": [*state["steps"], step],
                "search_history": history, "retry_count": retry_count}

    async def execute(state):
        call = state["plan"][len(state["steps"])]
        return await read_call(state, call)

    def rewrite(state):
        query = rewrite_query(question, state)
        if not _unused_query(query, state):
            return {"reason": "insufficient_evidence", "retry_query": None}
        trace["retry_query"] = query
        return {"reason": "", "retry_query": query}

    async def retry_search(state):
        query = state.get("retry_query")
        if state.get("retry_count", 0) >= MAX_RETRIES or not _unused_query(query, state):
            return {"reason": "insufficient_evidence"}
        initial = next(call for call in state["plan"] if call["tool"] == "search_past_incidents")
        call = {"tool": "search_past_incidents", "input": {**initial["input"], "query": query}}
        return await read_call(state, call, retry=True)

    def decide(state):
        try:
            if comparison:
                answer, citations = compare_evidence(state["steps"], question, comparison)
            else:
                answer, citations = verify(state["steps"], question)
            return {"reason": "verified", "answer": answer, "citations": citations}
        except DeskError as error:
            return {"reason": error.reason}

    def next_step(state):
        if state.get("reason"):
            return END
        return "verify" if len(state["steps"]) == len(state["plan"]) else "read"

    def after_verify(state):
        if comparison is None and should_retry(state, question):
            return "rewrite_query"
        return END

    def after_rewrite(state):
        return END if state.get("reason") else "retry_search"

    def after_retry(state):
        return END if state.get("reason") else "verify"

    graph = StateGraph(Investigation)
    graph.add_node("plan_calls", plan)
    graph.add_node("read", execute)
    graph.add_node("verify", decide)
    graph.add_node("rewrite_query", rewrite)
    graph.add_node("retry_search", retry_search)
    graph.add_edge(START, "plan_calls")
    graph.add_conditional_edges("plan_calls", next_step)
    graph.add_conditional_edges("read", next_step)
    graph.add_conditional_edges("verify", after_verify, {"rewrite_query": "rewrite_query", END: END})
    graph.add_conditional_edges("rewrite_query", after_rewrite, {"retry_search": "retry_search", END: END})
    graph.add_conditional_edges("retry_search", after_retry, {"verify": "verify", END: END})
    return graph.compile()


async def investigate(question: str, *, planner=None, session_factory=None,
                      timeout_seconds: float = 30.0, _result_hook=None) -> dict:
    """Investigate the bundled incident. Fault injection is an internal Python-only seam.

    A supplied async planner receives the question and three discovered tool specs. The
    caller may supply a session factory for offline protocol tests; normal requests
    initialize, discover and call the shared server via the MCP SDK's stdio transport.
    """
    trace = {
        "question": question, "engine": "langgraph+mcp-stdio/" + ("model" if planner else "offline"),
        "model_calls": 0, "plan": [], "steps": [], "citations": [],
        "retry_count": 0, "search_history": [], "retry_query": None,
    }

    async def run():
        # Enter and leave MCP's AnyIO task groups in the same task.
        async with (session_factory or desk_session)() as session:
            specs = await discover(session)
            graph = graph_for(session, specs, question, planner, _result_hook, trace, comparison)
            return await graph.ainvoke(
                {"steps": [], "retry_count": 0, "search_history": [], "retry_query": None},
                config={"recursion_limit": GRAPH_RECURSION_LIMIT},
            )

    reason = "out_of_scope"
    detail = ""
    comparison = None
    can_run = False
    if isinstance(question, str) and 0 < len(question.strip()) <= 800:
        try:
            comparison = resolve_comparison(question)
            can_run = bool(comparison) or in_scope(question)
        except DeskError as error:
            reason = error.reason
            detail = error.detail
    if can_run:
        try:
            state = await asyncio.wait_for(run(), timeout_seconds)
        except (asyncio.TimeoutError, TimeoutError):
            reason = "timeout"
        except DeskError as error:
            reason = error.reason
        except Exception:
            reason = "tool_error"
        else:
            reason = state["reason"]
            if reason == "verified":
                return {**trace, "status": "answered", "reason": reason,
                        "answer": state["answer"], "citations": state["citations"]}
    for step in trace["steps"]:
        if step["status"] == "running":
            step["status"] = reason
    return {**trace, "status": "withheld", "reason": reason, "answer": detail or MESSAGES[reason]}
