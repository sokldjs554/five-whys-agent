"""Reuse the read-only incident index with a fresh MCP session per investigation."""

import asyncio
from time import perf_counter
from contextlib import asynccontextmanager
import json
import os
import re
import sys
from types import SimpleNamespace
from backend.questions import context_question, excluded


INSTRUCTION = "First tool (L logs D deploys R reports), log ID, report ID. Logs 0=HikariPool 1=slow query 2=upstream timeout 3=504. Reports 0=slow query 1=connection pool."
TOOLS = {"L": "search_logs", "D": "list_change_events", "R": "search_past_incidents"}


def prepare(job, model):
    q = context_question(job["question"], job["service"])
    if excluded(q):
        return None
    # Mirror the actual evidence engine before paying for inference.
    from fivewhys.desk.comparison import resolve_comparison
    from fivewhys.desk.evidence import in_scope, has_504_code, _REQUEST_IDENTIFIER
    from fivewhys.desk.mcp_tools import DeskError

    try:
        if not resolve_comparison(q) and not in_scope(q):
            return None
    except DeskError:
        return None
    if re.search(
        r"(?<![0-9.])(?!504)[45]\d{2}(?![0-9.])|배송|장바구니|재고|회원|로그인", q
    ) and not re.search("비교|차이|대조|compare|versus", q, re.I):
        return None
    # Stable prefix permits llama.cpp to reuse the public catalog's KV state.
    # Comparisons are bound to two exact report IDs by the upstream graph.
    logs = ["HikariPool", "slow query customer_ref", "upstream timeout", "504"]
    reports = ["slow query", "HikariPool connection pool"]
    allowed = (
        "3"
        if has_504_code(q)
        else "2"
        if re.search(r"게이트\s*웨이|앞단|프록시|gateway|관문|중계", q, re.I)
        else "1"
        if re.search("슬로우|slow query|customer_ref", q, re.I)
        else "0"
        if _REQUEST_IDENTIFIER.search(q) or re.search("커넥션|연결 풀|hikari", q, re.I)
        else "0-2"
    )
    payload = {
        "model": model,
        "temperature": 0,
        "seed": 42,
        "max_tokens": 8,
        "grammar": "root ::= [LDR] [" + allowed + "] [0-" + str(len(reports) - 1) + "]",
        "messages": [
            {"role": "system", "content": INSTRUCTION},
            {"role": "user", "content": q},
        ],
    }
    return {"payload": payload, "question": q, "reports": reports, "logs": logs}


class CompactPlanner:
    def __init__(self, request, response, model):
        self.request = request
        self.response = response
        self.model = model
        self.last_usage = {}

    async def __call__(self, question, specs):
        if (
            not self.request
            or self.request["question"] != question
            or {s["name"] for s in specs} != set(TOOLS.values())
        ):
            raise ValueError("Question or tool set changed")
        completion = self.response["completion"]
        choice = completion["choices"][0]
        code = choice["message"]["content"].strip()
        if (
            completion["model"] != self.model
            or choice["finish_reason"] != "stop"
            or not re.fullmatch(r"[LDR][0-9][0-9]", code)
        ):
            raise ValueError("Invalid model plan")
        if not re.fullmatch(
            self.request["payload"]["grammar"].split("::= ")[1].replace(" ", ""), code
        ):
            raise ValueError("Plan outside the allowed menu")
        log = self.request["logs"][int(code[1])]
        report = self.request["reports"][int(code[2])]
        usage = completion["usage"]
        self.last_usage = dict(
            model=self.model,
            backend="llama.cpp",
            planner_version="compact-2",
            host="Render" if os.environ.get("RENDER") else "isolated",
            request_id=completion["id"],
            prompt_tokens=usage["prompt_tokens"],
            completion_tokens=usage["completion_tokens"],
            elapsed_ms=self.response["elapsed"],
            choice=code,
        )
        args = {
            "L": {"query": log, "limit": 5},
            "D": {},
            "R": {"query": report, "k": 4},
        }
        if log.startswith("upstream") or log == "504":
            args["L"]["service"] = "api-gateway"
        elif log == "HikariPool":
            args["L"]["service"] = "order-service"
        return [
            dict(tool=TOOLS[key], input=args[key])
            for key in dict.fromkeys(code[0] + "LDR")
        ]


_server = None


async def resolve(data, timings=None, emit=lambda *_: None):
    global _server
    if timings is None:
        timings = {}
    started = perf_counter()

    from backend.agent import investigate
    from mcp.shared.memory import create_connected_server_and_client_session
    from fivewhys.mcp_server.server import create_server

    body = SimpleNamespace(engine="local", **data["input"])
    planner = CompactPlanner(data["request"], data["response"], data["model"])
    fresh = _server is None
    if fresh:
        # In this pinned SDK create_server invokes pipeline.build_retriever exactly once.
        # The host serializes MCP initialization with mcp_lock.
        from fivewhys.mcp_server import server as module
        original = module.build_retriever
        def index(*args, **kwargs):
            t = perf_counter()
            try:
                return original(*args, **kwargs)
            finally:
                timings["indexWithEmbeddingMs"] = round(1000*(perf_counter()-t), 3)
        module.build_retriever = index
        try:
            _server = create_server("db_pool_exhaustion", 42)
        finally:
            module.build_retriever = original
    timings["mcpInitMs"] = round(1000 * (perf_counter() - started), 2) if fresh else 0
    timings["mcpReused"] = not fresh

    @asynccontextmanager
    async def connect():
        begin = perf_counter()
        async with create_connected_server_and_client_session(_server) as client:
            timings["mcpConnectMs"] = round(
                timings.get("mcpConnectMs", 0) + 1000 * (perf_counter() - begin), 2
            )

            async def query(*args, **kwargs):
                t = perf_counter()
                try:
                    return await client.call_tool(*args, **kwargs)
                finally:
                    timings["searchMs"] = round(
                        timings.get("searchMs", 0) + 1000 * (perf_counter() - t), 2
                    )

            # The memory transport already performed the initialize handshake.
            async def initialized():
                return None

            yield SimpleNamespace(
                initialize=initialized,
                list_tools=client.list_tools,
                call_tool=query,
            )

    from backend.agent import verification_times

    token = verification_times.set(timings)
    try:
        result = await investigate(body, emit, prepared=planner, connect=connect)
    finally:
        verification_times.reset(token)
    result["modelCalls"] = int(data["response"] is not None)
    if data["response"] and not planner.last_usage and result["steps"]:
        # A question can fall outside the engine's final scope after candidate selection.
        completion = data["response"]["completion"]
        meta = result["steps"][0]["data"]
        meta.update(
            model_calls=1,
            model_usage=dict(
                model=data["model"],
                planner_version="compact-2",
                backend="llama.cpp",
                elapsed_ms=data["response"]["elapsed"],
                request_id=completion["id"],
                **{
                    k: completion["usage"][k]
                    for k in ("prompt_tokens", "completion_tokens")
                },
            ),
        )
        result["model"] = data["model"] + " · 범위 확인"
    if planner.last_usage:
        result["steps"][0]["ms"] = planner.last_usage["elapsed_ms"]
    result["plannerVersion"] = "compact-2"
    return result


if __name__ == "__main__":
    print(json.dumps(asyncio.run(resolve(json.load(sys.stdin))), ensure_ascii=False))
