"""평가 하니스.

정답(GroundTruth)이 있는 시나리오에서 에이전트를 실행하고 규칙 기반으로
채점한다. LLM 출력 평가를 전부 LLM-judge에 맡기지 않고, 검증 가능한 것은
결정적 규칙으로 채점하는 것이 원칙이다:

- root_service_correct : 근본 원인 서비스 정확히 일치 (0/1)
- root_cause_keyword_hit: 근본 원인 서술에 정답 키워드 포함 (0/1)
- culprit_identified   : 원인 변경(배포/설정) 식별 (해당 시나리오만, 0/1)
- evidence_precision   : 인용한 로그 id 중 실제 존재하며 장애 구간에
                          속하는 비율 (환각 인용 탐지, 0~1). 인용이 하나도
                          없으면 None — "인용 안 함"과 "전부 환각"을 구분한다
- duplicate_citation_rate : 전체 인용 중 반복 인용의 비율
- nonexistent_citation_rate: 고유 인용 중 저장소에 존재하지 않는 비율
- out_of_window_citation_rate: 고유 인용 중 장애 시간 범위를 벗어난 비율
- whys_depth           : 왜? 체인 길이

주관적 품질(체인의 논리적 일관성)만 선택적으로 LLM-judge(judge.py)에 맡긴다.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from statistics import mean
from typing import Callable

from fivewhys.agent.five_whys import run_five_whys_agent
from fivewhys.agent.llm import LLMClient
from fivewhys.agent.scripted import ScriptedLLM
from fivewhys.agent.tools import ToolExecutor
from fivewhys.models import RCAReport
from fivewhys.pipeline import build_retriever, build_store
from fivewhys.scenarios.catalog import SCENARIOS, get_scenario
from fivewhys.scenarios.generator import ScenarioBundle
from fivewhys.store.db import LogStore


@dataclass
class EvalResult:
    scenario: str
    seed: int
    root_service_correct: bool
    root_cause_keyword_hit: bool
    culprit_applicable: bool
    culprit_identified: bool
    evidence_precision: float | None  # None == 인용 자체가 없음
    evidence_count: int
    whys_depth: int
    n_turns: int
    predicted_service: str
    error: str | None = None
    # Keep evidence_count as the original number of citations for compatibility.
    unique_evidence_count: int = 0
    duplicate_citation_rate: float = 0.0
    nonexistent_citation_rate: float = 0.0
    out_of_window_citation_rate: float = 0.0


@dataclass
class EvalSummary:
    engine: str
    results: list[EvalResult] = field(default_factory=list)

    @property
    def root_service_accuracy(self) -> float:
        ok = [r for r in self.results if r.error is None]
        return mean(r.root_service_correct for r in ok) if ok else 0.0

    @property
    def keyword_accuracy(self) -> float:
        ok = [r for r in self.results if r.error is None]
        return mean(r.root_cause_keyword_hit for r in ok) if ok else 0.0

    @property
    def culprit_accuracy(self) -> float:
        ok = [r for r in self.results if r.error is None and r.culprit_applicable]
        return mean(r.culprit_identified for r in ok) if ok else 0.0

    @property
    def mean_evidence_precision(self) -> float:
        ok = [
            r.evidence_precision
            for r in self.results
            if r.error is None and r.evidence_precision is not None
        ]
        return mean(ok) if ok else 0.0

    @property
    def no_citation_rate(self) -> float:
        ok = [r for r in self.results if r.error is None]
        return mean(r.evidence_precision is None for r in ok) if ok else 0.0


    @property
    def total_evidence_count(self) -> int:
        return sum(r.evidence_count for r in self.results if r.error is None)

    @property
    def total_unique_evidence_count(self) -> int:
        return sum(r.unique_evidence_count for r in self.results if r.error is None)

    @property
    def mean_unique_evidence_count(self) -> float:
        ok = [r.unique_evidence_count for r in self.results if r.error is None]
        return mean(ok) if ok else 0.0

    def _mean_citation_rate(self, field_name: str) -> float:
        # No-citation reports are counted by no_citation_rate instead of
        # reducing the observed error rates of reports that actually cited logs.
        cited = [r for r in self.results if r.error is None and r.evidence_count]
        return mean(getattr(r, field_name) for r in cited) if cited else 0.0

    @property
    def mean_duplicate_citation_rate(self) -> float:
        return self._mean_citation_rate("duplicate_citation_rate")

    @property
    def mean_nonexistent_citation_rate(self) -> float:
        return self._mean_citation_rate("nonexistent_citation_rate")

    @property
    def mean_out_of_window_citation_rate(self) -> float:
        return self._mean_citation_rate("out_of_window_citation_rate")

    @property
    def failure_rate(self) -> float:
        return mean(r.error is not None for r in self.results) if self.results else 0.0

    @property
    def evaluation_failure_rate(self) -> float:
        return self.failure_rate


def score_report(
    report: RCAReport, bundle: ScenarioBundle, store: LogStore
) -> dict:
    gt = bundle.ground_truth

    root_service_correct = report.root_cause_service.strip() == gt.root_cause_service

    text = f"{report.root_cause} {report.summary}".lower()
    keyword_hit = any(k.lower() in text for k in gt.root_cause_keywords)

    culprit_applicable = gt.culprit_change_match is not None
    culprit_identified = False
    if culprit_applicable and report.culprit_change:
        culprit_identified = gt.culprit_change_match.lower() in report.culprit_change.lower()

    cited: list[int] = []
    for step in report.five_whys:
        cited.extend(step.evidence_log_ids)

    return {
        "root_service_correct": root_service_correct,
        "root_cause_keyword_hit": keyword_hit,
        "culprit_applicable": culprit_applicable,
        "culprit_identified": culprit_identified,
        **score_citations(cited, bundle.incident, store),
        "whys_depth": len(report.five_whys),
        "predicted_service": report.root_cause_service,
    }


def score_citations(cited, incident, store):
    """Score the cited log IDs against the same incident window offline and online."""
    # The same log can appear in several Why steps. Verify each ID once,
    # without hiding how many times it was actually cited.
    unique_ids = list(dict.fromkeys(cited))
    valid = nonexistent = out_of_window = 0
    i_start, i_end = incident
    start_epoch, end_epoch = i_start.timestamp(), i_end.timestamp()
    for log_id in unique_ids:
        row = store.get_log(log_id)
        if row is None:
            nonexistent += 1
        elif not start_epoch <= row["epoch"] <= end_epoch:
            out_of_window += 1
        else:
            valid += 1

    unique_count = len(unique_ids)
    total_count = len(cited)
    evidence_precision = round(valid / unique_count, 3) if unique_count else None

    return {
        "evidence_precision": evidence_precision,
        "evidence_count": total_count,
        "unique_evidence_count": unique_count,
        "duplicate_citation_rate": round((total_count - unique_count) / total_count, 3) if total_count else 0.0,
        "nonexistent_citation_rate": round(nonexistent / unique_count, 3) if unique_count else 0.0,
        "out_of_window_citation_rate": round(out_of_window / unique_count, 3) if unique_count else 0.0,
    }


def _make_llm(engine: str) -> LLMClient:
    if engine == "scripted":
        return ScriptedLLM()
    if engine == "claude":
        from fivewhys.agent.llm import AnthropicLLM

        return AnthropicLLM()
    raise ValueError(f"알 수 없는 엔진: {engine}")


def evaluate(
    engine: str = "scripted",
    scenario_names: list[str] | None = None,
    seeds: tuple[int, ...] = (42,),
    llm_factory: Callable[[], LLMClient] | None = None,
) -> EvalSummary:
    """llm_factory: 실행(run)마다 새 LLMClient를 만들어야 상태가 섞이지 않는다."""
    summary = EvalSummary(engine=engine)
    for name in scenario_names or list(SCENARIOS):
        for seed in seeds:
            store: LogStore | None = None
            try:
                bundle = get_scenario(name, seed)
                store, _ = build_store(bundle)
                retriever = build_retriever(store)
                executor = ToolExecutor.for_bundle(bundle, store, retriever)
                agent_llm = llm_factory() if llm_factory is not None else _make_llm(engine)
                result = run_five_whys_agent(bundle, executor, agent_llm)
                scores = score_report(result.report, bundle, store)
                summary.results.append(
                    EvalResult(
                        scenario=name, seed=seed, n_turns=result.n_turns, **scores
                    )
                )
            except Exception as e:
                summary.results.append(
                    EvalResult(
                        scenario=name,
                        seed=seed,
                        root_service_correct=False,
                        root_cause_keyword_hit=False,
                        culprit_applicable=False,
                        culprit_identified=False,
                        evidence_precision=None,
                        evidence_count=0,
                        whys_depth=0,
                        n_turns=0,
                        predicted_service="",
                        error=f"{type(e).__name__}: {e}",
                    )
                )
            finally:
                if store is not None:
                    store.close()
    return summary


def render_markdown(summary: EvalSummary) -> str:
    columns = [
        "시나리오", "seed", "근본원인 서비스", "키워드", "원인 변경",
        "증거 정밀도", "인용 수", "고유 인용", "중복 인용률",
        "없는 로그 인용률", "구간 밖 인용률", "체인 깊이", "턴",
    ]
    lines = [
        f"### 평가 결과 — engine: `{summary.engine}`",
        "",
        "| " + " | ".join(columns) + " |",
        "|" + "---|" * len(columns),
    ]
    for r in summary.results:
        if r.error:
            # Do not let error text break the Markdown table structure.
            message = r.error
            cells = [r.scenario, str(r.seed), f"오류: {message}"] + [""] * (len(columns) - 3)
        else:
            culprit = ("✅" if r.culprit_identified else "❌") if r.culprit_applicable else "—"
            precision = "—" if r.evidence_precision is None else f"{r.evidence_precision:.2f}"
            cells = [
                r.scenario,
                str(r.seed),
                "✅" if r.root_service_correct else "❌ (" + r.predicted_service + ")",
                "✅" if r.root_cause_keyword_hit else "❌",
                culprit,
                precision,
                str(r.evidence_count),
                str(r.unique_evidence_count),
                f"{r.duplicate_citation_rate:.1%}",
                f"{r.nonexistent_citation_rate:.1%}",
                f"{r.out_of_window_citation_rate:.1%}",
                str(r.whys_depth),
                str(r.n_turns),
            ]
        lines.append("| " + " | ".join(str(c).replace("|", r"\|").replace("\n", " ") for c in cells) + " |")
    lines += [
        "",
        f"- 근본원인 서비스 정확도: **{summary.root_service_accuracy:.0%}**",
        f"- 근본원인 키워드 정확도: **{summary.keyword_accuracy:.0%}**",
        f"- 원인 변경 식별 정확도: **{summary.culprit_accuracy:.0%}** (해당 시나리오 한정)",
        f"- 평균 증거 정밀도: **{summary.mean_evidence_precision:.2f}**"
        f" (인용 없는 보고서 비율: {summary.no_citation_rate:.0%})",
        f"- 전체 인용 횟수 / 고유 인용 근거 수: **{summary.total_evidence_count} / {summary.total_unique_evidence_count}**",
        f"- 평균 중복 인용률: **{summary.mean_duplicate_citation_rate:.1%}**",
        f"- 평균 없는 로그 인용률: **{summary.mean_nonexistent_citation_rate:.1%}**",
        f"- 평균 장애 구간 밖 인용률: **{summary.mean_out_of_window_citation_rate:.1%}**",
        f"- 평가 실행 실패율: **{summary.failure_rate:.1%}**",
    ]
    return "\n".join(lines)
