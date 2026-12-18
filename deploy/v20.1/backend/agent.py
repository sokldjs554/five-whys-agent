"""Web adapter for the upstream Five Whys desk. Each request owns its MCP session."""

from contextlib import asynccontextmanager
from contextvars import ContextVar
from functools import wraps
from datetime import timedelta
import asyncio
import json
import os
from pathlib import Path
import re
from time import perf_counter

from fivewhys.desk import mcp_tools
from fivewhys.desk.comparison import (
    report_catalog,
    resolve_comparison,
    expand_plan,
    compare_evidence,
)
from fivewhys.desk.evidence import WINDOW_END, timestamp, in_scope, verify
from fivewhys.desk.local_model import LocalPlanner
from backend.questions import context_question

# Time only the two upstream verification functions, excluding retrieval and graph scheduling.
verification_times = ContextVar("verification_times", default=None)


def timed_check(fn):
    @wraps(fn)
    def check(*args, **kwargs):
        t = perf_counter()
        try:
            return fn(*args, **kwargs)
        finally:
            timings = verification_times.get()
            if timings is not None:
                timings["verifyMs"] = round(
                    timings.get("verifyMs", 0) + 1000 * (perf_counter() - t), 3
                )

    return check


check_current = timed_check(verify)
check_comparison = timed_check(compare_evidence)

ROOT = Path(__file__).resolve().parents[1] / "vendor" / "fivewhys-agent"
if (ROOT.parents[1] / "release" / "REVISION").is_file():
    ROOT = ROOT.parents[1] / "release"
REVISION = (ROOT / "REVISION").read_text().strip()
EXAMPLES = {
    r["id"]: r for r in json.loads((ROOT / "desk-demo" / "runs.json").read_text())
}
SERVICES = ["주문 서비스", "API 게이트웨이", "전체 서비스"]
PERIODS = {
    "전체 기간": None,
    "최근 15분": 15,
    "최근 30분": 30,
    "최근 1시간": 60,
    "최근 24시간": 1440,
    "최근 7일": 10080,
    "최근 30일": 43200,
}
LOCAL = os.getenv("FIVEWHYS_LOCAL_ENABLED") == "1"
NAMES = {
    "search_past_incidents": "과거 장애 보고서 검색",
    "search_logs": "장애 로그 검색",
    "list_change_events": "배포 이력 조회",
}
KINDS = {"change": "배포", "log": "로그", "doc": "보고서"}
DOC_TITLES = {r.doc: r.title for r in report_catalog()}
REF = re.compile(r"\[((?:change|log|doc):[^\]]+)\]")


def source(citation, steps):
    key = citation["id"]
    kind, ref, *_ = key.split(":")
    if kind == "doc":
        return dict(
            key=key,
            kind=KINDS[kind],
            date=ref[:10],
            link=f"https://github.com/sokldjs554/five-whys-agent/blob/{REVISION}/src/fivewhys/data/postmortems/{ref}.md"
            if ref in DOC_TITLES
            else None,
            title=DOC_TITLES.get(ref, ref),
            source=citation["source"],
            raw=citation["text"],
        )
    tool = "search_logs" if kind == "log" else "list_change_events"
    row = next(
        r
        for step in steps
        if step["tool"] == tool
        for r in step["output"]
        if str(r["id"]) == ref
    )
    stamp = timestamp(row)
    label = " · ".join([row["service"], row.get("level", "배포"), key])
    return dict(
        key=key,
        kind=KINDS[kind],
        title=label,
        source=citation["source"].split(" · ")[0],
        date=stamp.strftime("%Y-%m-%d %H:%M:%S KST"),
        raw=citation["text"],
        record=row,
    )


def present(trace, timings=None):
    """Retain the exact upstream text and map its citation IDs in first-use order."""
    timings = timings or []
    answered = trace["status"] == "answered"
    reason = trace["reason"]
    calls = trace["steps"]
    usage = trace.get("model_usage", {})
    planner = usage.get("model") or (
        "Qwen" if trace.get("model_calls") else "규칙 기반"
    )
    if not calls and not trace.get("model_calls"):
        planner = "범위 확인"
    ids = list(dict.fromkeys(REF.findall(trace["answer"])))
    lookup = {c["id"]: c for c in trace["citations"]}
    sources = [source(lookup[k], calls) for k in ids]
    points = []
    for p in trace["answer"].split("\n\n"):
        # Split after cited sentences so the number is adjacent to the claim.
        for sentence in re.split(r"(?<=\]\.)\s+", p):
            refs = list(dict.fromkeys(ids.index(k) + 1 for k in REF.findall(sentence)))
            text = REF.sub("", sentence).strip()
            text = re.sub(r" +\.", ".", text)
            if not any(
                "doc:" in k and "근본 원인" in lookup[k]["source"]
                for k in REF.findall(sentence)
            ):
                text = " ".join(text.split())
            if text:
                points.append(dict(text=text, refs=refs))
    comparison = sum(s["tool"] == "search_past_incidents" for s in calls) == 2
    if answered and comparison:
        summary = "두 장애 보고서의 근본 원인 비교"
        advice = "각 인용에서 최초 장애 요인과 이후 영향을 구분해 확인하세요. 과거 사례만으로 현재 장애를 단정할 수 없습니다."
        if points[0]["text"].startswith("두 보고서가 설명"):
            points.pop(0)
        docs = [
            (i + 1, src)
            for i, src in enumerate(sources)
            if src["key"].startswith("doc:")
        ]
        pool = next(
            (
                i
                for i, d in docs
                if "db-connection-pool:" in d["key"]
                and "풀스캔" in d["raw"]
                and "고갈" in d["raw"]
            ),
            None,
        )
        stamp = next(
            (
                i
                for i, d in docs
                if "cache-stampede:" in d["key"]
                and "중복 DB 조회" in d["raw"]
                and "고갈" in d["raw"]
            ),
            None,
        )
        if pool and stamp:
            points[:0] = [
                dict(
                    text="공통점 · 두 장애 모두 DB 커넥션이 고갈돼 다른 요청까지 처리하지 못했습니다.",
                    refs=[pool, stamp],
                ),
                dict(
                    text="차이점 · 주문 서비스에서는 인덱스가 없는 조회가 연결 하나를 오래 점유했습니다. 캐시 재시작 때는 같은 데이터를 동시에 조회하는 요청이 폭증했습니다.",
                    refs=[pool, stamp],
                ),
            ]

    elif answered:
        deployment = next((s["raw"] for s in sources if s["kind"] == "배포"), "")
        summary = (
            "원인 후보 · " + deployment if deployment else "조사 근거를 확인했습니다."
        )
        if "v2.4.0" in deployment and "customer_ref" in deployment:
            summary = "v2.4.0에서 추가한 customer_ref 조회 조건이 주요 원인 후보입니다."
        advice = "배포 전후의 쿼리 실행 계획과 DB 연결 대기 시간을 대조해 보세요. 과거 보고서의 수치는 이번 장애의 측정값과 구분해야 합니다."
    else:
        summary = "판단을 보류했습니다."
        advice = {
            "out_of_scope": "주문 서비스 504 오류, 관련 배포 또는 서로 다른 두 장애 보고서의 원인을 질문해 보세요.",
            "conflict": "배포 기록이 하나로 좁혀지는지, 동일한 ID의 원문이 일치하는지 확인하세요.",
            "insufficient_evidence": "전체 기간을 선택하고 증상이나 보고서 이름을 구체적으로 입력해 보세요.",
            "model_error": "로컬 모델의 연결을 확인하거나 규칙 기반 조사를 선택해 주세요.",
        }.get(reason, "실행 기록에서 중단된 단계를 확인한 뒤 다시 조사해 주세요.")

    def elapsed(i):
        return timings[i] if i < len(timings) else None

    steps = [
        dict(
            title="조사 계획 수립" if calls else "질문 범위 및 계획 확인",
            tool="plan_calls",
            detail=f"{planner} · 도구 {len(trace['plan'])}회 계획",
            ms=elapsed(0),
            data={
                "question": trace["question"],
                "proposed_plan": trace.get("proposed_plan", trace["plan"]),
                "plan": trace["plan"],
                "model_calls": trace["model_calls"],
                "model_usage": usage,
            },
        )
    ]
    for i, c in enumerate(calls):
        steps.append(
            dict(
                title=NAMES[c["tool"]],
                tool=c["tool"],
                ms=elapsed(i + 1),
                detail=f"{len(c['output'])}건 반환"
                if c["status"] == "ok"
                else c["status"],
                data=c,
            )
        )
    steps.append(
        dict(
            title="근거 검증 및 결과 작성",
            tool="verify",
            ms=elapsed(len(calls) + 1),
            detail=f"인용 {len(sources)}건 확인"
            if answered
            else "판단 보류 · " + reason,
            data={
                "reason": reason,
                "answer": trace["answer"],
                "citations": trace["citations"],
            },
        )
    )
    return dict(
        status="answered" if answered else "held",
        summary=summary,
        points=points,
        sources=sources,
        advice=advice,
        steps=steps,
        model=planner,
        reason=reason,
        revision=REVISION,
        modelCalls=trace["model_calls"],
    )


def example(r):
    result = present(r)
    return dict(
        **result,
        id=r["id"],
        question=r["question"],
        service="주문 서비스",
        period="전체 기간",
        example=True,
        title=r["title"],
        fixture=r.get("fixture"),
        mode=r["evaluation_mode"],
        duration=r["elapsed_ms"] / 1000 if "elapsed_ms" in r else None,
    )


class ObservedSession:
    """Forward MCP calls, restricting only current records to the selected window."""

    def __init__(self, session, period, emit, mark):
        self.session = session
        self.minutes = PERIODS[period]
        self.emit = emit
        self.mark = mark
        self.initialize = session.initialize

    async def list_tools(self):
        found = await self.session.list_tools()
        self.emit("MCP 서버 연결", "로그 · 배포 · 보고서 검색 도구 확인")
        self.started = False
        return found

    async def call_tool(self, name, args):
        if not self.started:
            self.started = True
            self.mark()
            self.emit("조사 계획 수립", "허용된 MCP 도구와 입력값 확인")
        response = await self.session.call_tool(name, args)
        if (
            response.isError
            or len(response.content) != 1
            or response.content[0].type != "text"
        ):
            return response
        rows = json.loads(response.content[0].text)
        if self.minutes and name != "search_past_incidents":
            start = WINDOW_END - timedelta(minutes=self.minutes)
            validated = mcp_tools.OUTPUTS[name].validate_python(rows)
            rows = [
                r
                for r, v in zip(rows, validated)
                if start <= timestamp(v.model_dump()) <= WINDOW_END
            ]
            response.content[0].text = json.dumps(rows, ensure_ascii=False)
        self.mark()
        self.emit(NAMES[name], f"{len(rows)}건 반환")
        return response


async def execute_prepared(question, planner, session_factory):
    """A fixed, already prepared plan only. Keep discovery and all upstream checks."""
    from fivewhys.desk.mcp_tools import DeskError

    trace = dict(question=question, model_calls=0, plan=[], steps=[], citations=[])

    async def run():
        if not isinstance(question, str) or not 0 < len(question.strip()) <= 800:
            raise DeskError("out_of_scope")
        comparison = resolve_comparison(question)
        if not comparison and not in_scope(question):
            raise DeskError("out_of_scope")
        async with session_factory() as session:
            # Exit the AnyIO task group cleanly, preserving typed validation errors.
            try:
                return await apply_plan(session, comparison)
            except (DeskError, TimeoutError) as exc:
                failure = exc
        raise failure

    async def apply_plan(session, comparison):
        specs = await mcp_tools.discover(session)
        trace["model_calls"] = 1
        try:
            calls = mcp_tools.validate_plan(await planner(question, specs))
            if comparison:
                trace["proposed_plan"] = calls
                calls = expand_plan(calls, comparison)
        except (DeskError, TimeoutError):
            raise
        except Exception as exc:
            raise DeskError("model_error") from exc
        finally:
            trace["model_usage"] = getattr(planner, "last_usage", {})
        if not 1 <= len(calls) <= 4:
            raise DeskError("invalid_plan")
        trace["plan"] = calls
        for call in calls:
            step = {**call, "output": [], "status": "running"}
            trace["steps"].append(step)
            rows = await mcp_tools.read_rows(session, call)
            step.update(output=rows, status="ok")
        if comparison:
            return check_comparison(trace["steps"], question, comparison)
        return check_current(trace["steps"], question)

    try:
        answer, citations = await asyncio.wait_for(run(), timeout=55)
        return {
            **trace,
            "status": "answered",
            "reason": "verified",
            "answer": answer,
            "citations": citations,
        }
    except DeskError as exc:
        reason = exc.reason
        if exc.detail and not trace["model_calls"]:
            return {
                **trace,
                "status": "withheld",
                "reason": reason,
                "answer": exc.detail,
            }
    except TimeoutError:
        reason = "timeout"
    except Exception:
        reason = "tool_error"
    for step in trace["steps"]:
        if step["status"] == "running":
            step["status"] = reason
    # The uncommon withheld and fallback branches still use the original engine.
    from fivewhys.desk.engine import MESSAGES

    return {**trace, "status": "withheld", "reason": reason, "answer": MESSAGES[reason]}


def fallback_engine():
    from fivewhys.desk import engine

    engine.verify = check_current
    engine.compare_evidence = check_comparison
    return engine


async def investigate(body, emit, prepared=None, connect=mcp_tools.desk_session):
    times = []
    last = perf_counter()

    def mark():
        nonlocal last
        now = perf_counter()
        times.append(round((now - last) * 1000, 2))
        last = now

    @asynccontextmanager
    async def session():
        async with connect() as s:
            yield ObservedSession(s, body.period, emit, mark)

    q = context_question(body.question, body.service)
    if re.search(
        r"(?<![0-9.])(?!504)[45]\d{2}(?![0-9.])|배송|장바구니|재고|회원|로그인", q
    ) and not re.search("비교|차이|대조|compare|versus", q, re.I):
        engine = fallback_engine()

        return present(
            dict(
                status="withheld",
                question=q,
                reason="out_of_scope",
                citations=[],
                plan=[],
                steps=[],
                model_calls=0,
                answer=engine.MESSAGES["out_of_scope"],
            )
        )
    local = body.engine == "local" or (body.engine == "auto" and LOCAL)
    planner = (prepared or LocalPlanner.from_env()) if local else None
    if local and prepared is not None and getattr(prepared, "request", None):
        trace = await execute_prepared(q, prepared, session)
    else:
        engine = fallback_engine()

        trace = await engine.investigate(
            q, planner=planner, session_factory=session, timeout_seconds=55
        )
    mark()
    first = present(trace, times)
    # Retry a retrieval miss once with the repository's independent rule planner.
    # Never override a scope rejection, conflict or validation failure.
    if (
        local
        and trace["reason"] == "insufficient_evidence"
        and trace["steps"]
        and body.period not in ("최근 15분", "최근 30분")
    ):
        emit("첫 검색의 근거 부족", "저장소의 규칙 기반 검색으로 한 번 더 확인합니다.")
        times.clear()
        engine = fallback_engine()

        retry = await engine.investigate(q, session_factory=session)
        mark()
        second = present(retry, times)
        second["steps"] = first["steps"] + second["steps"]
        second["model"] = first["model"] + " → 규칙 기반 재검색"
        second["modelCalls"] = first["modelCalls"]
        return second
    return first
