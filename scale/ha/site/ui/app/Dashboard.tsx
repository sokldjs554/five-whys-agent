import FieldStats from "./FieldStats";
import RecheckAdmin from "./RecheckAdmin";
import { Recovery, BulkRemove, classification as labels } from "./Recovery";
import Remove from "./Remove";
import { useEffect, useState } from "react";
import {
  Activity,
  Clock3,
  Users,
  MessageSquare,
  Star,
  RefreshCw,
  ChartColumn,
  SlidersHorizontal,
  ChevronDown,
} from "lucide-react";
import { api, Run, dateLabel, statusLabel, failureLabel } from "./types";

type Stats = {
  n: number;
  answered: number;
  ratings: number;
  score: number | null;
  issues: number;
};
import trials from "./trials.json";
import operations from "./operations.json";
const groups = { ...labels, test: "전체 테스트", all: "전체 기록" };
type Scope = keyof typeof groups;
const stages = {
  wakeLagMs: "접수부터 알림 수신",
  initWaitMs: "모델 준비 대기",
  mcpWaitMs: "MCP 대기",
  claimMs: "작업 획득 왕복",
  prepareMs: "입력 준비",
  modelInitMs: "모델 초기화",
  inferenceMs: "Qwen 추론",
  progressMs: "진행 상황 전송",
  mcpInitMs: "MCP 서버 초기화",
  mcpConnectMs: "MCP 세션 연결",
  searchMs: "도구 검색",
  verifyMs: "근거 검증",
  workerMs: "워커 처리 전체",
};
type Metrics = Ops & {
  scope: Scope;
  fresh: {
    n: number;
    mean: number | null;
    wait: number | null;
    within: number;
    inference: number | null;
  };

  entries: (Pick<
    Run,
    | "id"
    | "question"
    | "created"
    | "status"
    | "summary"
    | "model"
    | "period"
    | "service"
  > & {
    rating: number | null;
    is_test: number;
    category: keyof typeof labels | null;
    category_key: keyof typeof labels;
    dataset: string | null;
    alias: string;
    attempts: number;
    release: string | null;
    replay_of: string | null;
    failure: string | null;
    test_override: number | null;
    duration: number | null;
    wait: number | null;
    timings:
      | (Partial<Record<keyof typeof stages, number>> & {
          modelReused?: boolean;
          mcpReused?: boolean;
          trigger?: string;
        })
      | null;
    engine: string;
    comment: string | null;
    issue: number;
    reviewed: number | null;
  })[];
  more: boolean;
  online: boolean;
  auto: boolean;
  visitors: number;
  participants: number;
  total: number;
  requests: number;
  rps: number;
  errors: number[];
  calls: number;
  cost: number;
  avg: number | null;
  p95: number | null;
  queue: number | null;
  outcomes: number[];
  all: Stats;
  before: Stats;
  after: Stats;
};
const score = (s: Stats) =>
  s.score == null ? "—" : s.score.toFixed(1) + " / 5";
const percent = (n: number, base: number) =>
  base ? ((n / base) * 100).toFixed(1) + "%" : "—";
const seconds = (n: number | null) => (n === null ? "—" : n.toFixed(2) + "초");
function timing(ms?: number | null) {
  if (ms == null) return "—";
  return ms >= 1000 ? seconds(ms / 1000) : ms.toFixed(2) + " ms";
}
function asLocal(d: Date) {
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000)
    .toISOString()
    .slice(0, 16);
}
type Item = { n: number; label: string };
type Ops = {
  worker: { since: number | null; seen: number } | null;
  serverTime: number;
  p50: number | null;
  p99: number | null;
  returning: number;
  hits: number;
  eligible: number;
  daily: Item[];
  hourly: Item[];
  people: {
    alias: string;
    n: number;
    first: number;
    last: number;
    days: number;
    dataset: string | null;
  }[];
  versions: {
    model: string;
    engine: string;
    release: string;
    n: number;
    mean: number | null;
    failures: number;
    answers: number;
    rating: number | null;
    inference: number | null;
  }[];
  failures: { reason: string; n: number }[];
  events: { event: string; occurred: number; previous: number | null }[];
};
const partition = (name: string | null) =>
  name === "improve" ? "개선용" : name === "holdout" ? "최종 평가용" : "—";
const modes: Record<string, string> = {
  scope: "범위 확인",
  local: "직접 조사",
  cache: "캐시",
};
const eventLabel: Record<string, string> = {
  restart: "워커 재시작",
  resumed: "응답 공백 후 복귀",
  reclaim: "작업 회수",
  model_ready: "모델 초기화 완료",
  model_recovered: "모델 복구",
  failure: "실행 실패",
  timeout: "작업 만료",
};
function uptime(value: number) {
  const s = Math.max(0, Math.floor(value));
  return [
    Math.floor(s / 3600) + "시간",
    Math.floor((s % 3600) / 60) + "분",
    (s % 60) + "초",
  ].join(" ");
}
function Chart({ items, hour = false }: { items: Item[]; hour?: boolean }) {
  const max = Math.max(1, ...items.map((a) => a.n));
  return (
    <div className="activityList">
      {!items.length && <p>이 기간에 질문이 없습니다.</p>}
      {items.map(({ label, n }) => (
        <div className="activityLine" key={label}>
          <span>
            {label}
            {hour ? "시" : ""}
          </span>
          <div>
            <i style={{ width: (n / max) * 100 + "%" }} />
          </div>
          <strong>{n}건</strong>
        </div>
      ))}
    </div>
  );
}
function Operations({ d, days }: { d: Metrics; days: string }) {
  const [part, choose] = useState("all"),
    [busy, busySet] = useState(false),
    [message, show] = useState("");
  async function download(format: "csv" | "json") {
    busySet(true);
    show("파일을 준비하고 있습니다.");
    try {
      const data: Record<string, unknown>[] = [];
      let until = 0,
        more = true;
      while (more) {
        const page = await api<{
          records: Record<string, unknown>[];
          more: boolean;
          until: number;
        }>(
          "admin/export?" +
            new URLSearchParams({
              scope: d.scope,
              part: d.scope === "real" ? part : "all",
              days,
              offset: String(data.length),
              until: String(until),
            }),
        );
        data.push(...page.records);
        more = page.more;
        until = page.until;
      }
      if (!data.length) {
        show("선택한 조건의 조사 기록이 없습니다.");
        return;
      }
      const keys = Object.keys(data[0]);
      function cell(value: unknown) {
        let s =
          typeof value === "object" && value
            ? JSON.stringify(value)
            : String(value ?? "");
        if (/^[\s\u0000-\u001f]*[=+@-]/.test(s)) s = "'" + s;
        return '"' + s.replaceAll('"', '""') + '"';
      }
      const content =
        format === "json"
          ? JSON.stringify(data, null, 2)
          : "\uFEFF" +
            [
              keys.join(","),
              ...data.map((row) => keys.map((k) => cell(row[k])).join(",")),
            ].join("\r\n");
      const link = document.createElement("a");
      link.href = URL.createObjectURL(
        new Blob([content], {
          type:
            format === "json" ? "application/json" : "text/csv;charset=utf-8",
        }),
      );
      link.download =
        "five-whys-" +
        d.scope +
        "-" +
        new Date().toISOString().slice(0, 10) +
        "." +
        format;
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 30000);
      show(data.length + "건을 내보냈습니다.");
    } catch {
      show(
        "내보내기에 실패했습니다. 관리자 로그인 상태를 확인하고 다시 시도하세요.",
      );
    } finally {
      busySet(false);
    }
  }
  return (
    <>
      <section className="panel latency">
        <div className="row">
          <h2>
            <Activity />
            처리 성능
          </h2>
          <span className="muted">선택한 기간 · 완료 건 기준</span>
        </div>
        <div className="breakdown">
          {[
            ["p50", seconds(d.p50)],
            ["p95", seconds(d.p95)],
            ["p99", seconds(d.p99)],
            ["캐시 적중률", percent(d.hits, d.eligible)],
            ["절약한 모델 호출", d.hits + "회"],
            ["재방문율", percent(d.returning, d.visitors)],
          ].map(([k, v]) => (
            <p key={k}>
              {k}
              <strong>{v}</strong>
            </p>
          ))}
        </div>
        <p>
          재방문자는 한국 시간 기준 서로 다른 날짜에 방문한 익명 브라우저입니다.
          V9 이전에는 질문과 마지막 방문 기록만 반영합니다. 캐시 적중률은 범위
          확인에서 끝난 요청을 제외합니다.
        </p>
      </section>
      <details className="panel trials">
        <summary>방문자와 질문 추이 · 한국 시간</summary>
        <div className="cols">
          <div>
            <h3>일별 질문</h3>
            <Chart items={d.daily} />
          </div>
          <div>
            <h3>시간대별 질문</h3>
            <Chart items={d.hourly} hour />
          </div>
        </div>
        <p>
          기간 내 방문 ID {d.visitors}개 · 재방문 ID {d.returning}개 · 질문한 ID{" "}
          {d.participants}개
        </p>
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                {[
                  "익명 ID",
                  "질문",
                  "질문한 날",
                  "첫 질문",
                  "최근 질문",
                  "평가 구분",
                ].map((x) => (
                  <th key={x}>{x}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {d.people.map((x) => (
                <tr key={x.alias}>
                  <td>{x.alias}</td>
                  <td>{x.n}건</td>
                  <td>{x.days}일</td>
                  <td>{dateLabel(x.first)}</td>
                  <td>{dateLabel(x.last)}</td>
                  <td>{partition(x.dataset)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
      <details className="panel trials">
        <summary>모델·배포 버전별 성능</summary>
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                {[
                  "배포",
                  "모델",
                  "방식",
                  "질문",
                  "평균 완료",
                  "평균 추론",
                  "답변",
                  "실패",
                  "평점",
                ].map((x) => (
                  <th key={x}>{x}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {d.versions.map((x) => (
                <tr key={x.release + x.model + x.engine}>
                  <td>{x.release}</td>
                  <td>{x.model}</td>
                  <td>{modes[x.engine] || x.engine}</td>
                  <td>{x.n}</td>
                  <td>{seconds(x.mean)}</td>
                  <td>{timing(x.inference)}</td>
                  <td>{x.answers}</td>
                  <td>{x.failures}</td>
                  <td>{x.rating?.toFixed(1) ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p>배포 버전을 저장하기 전의 조사는 미기록으로 표시합니다.</p>
      </details>
      <details className="panel trials">
        <summary>
          워커 상태와 장애 이력 · {d.online ? "응답 중" : "응답 대기"}
        </summary>
        <p>
          마지막 응답{" "}
          {d.worker
            ? new Date(d.worker.seen * 1000).toLocaleString("ko-KR")
            : "—"}{" "}
          · 연속 응답 시간{" "}
          {d.worker?.since ? uptime(d.worker.seen - d.worker.since) : "—"}
        </p>
        <p>
          워커의 연속 응답은 첫 신호부터 마지막 신호까지 측정합니다.
          재시작하거나 응답 간격이 100초를 넘으면 새로 집계합니다. 무료 서버의
          절전 중에도 공백이 생길 수 있습니다.
        </p>
        <h3>선택한 기록의 실패 원인</h3>
        {d.failures.length ? (
          d.failures.map((x) => (
            <p key={x.reason}>
              {failureLabel(x.reason)} · {x.n}건
            </p>
          ))
        ) : (
          <p>집계된 실패가 없습니다.</p>
        )}
        <h3>전체 서비스의 최근 이벤트</h3>
        {!d.events.length && <p>아직 기록된 이벤트가 없습니다.</p>}
        {d.events.map((x, i) => (
          <p key={i}>
            {dateLabel(x.occurred)} · {eventLabel[x.event] || x.event}
            {x.event === "resumed" && x.previous
              ? " · 공백 " + uptime(x.occurred - x.previous)
              : ""}
          </p>
        ))}
      </details>
      <details className="panel trials">
        <summary>조사 기록 내보내기 · CSV / JSON</summary>
        <p>
          선택한 기간과 사용자 그룹의 질문, 답변, 인용 원문, 평가, 버전 정보를
          포함합니다. 아래 질문 검색 조건은 적용되지 않습니다. 사용자 입력에
          민감한 정보가 있을 수 있으니 파일을 안전하게 보관하세요.
        </p>
        {d.scope === "real" && (
          <p>
            익명 ID를 기준으로 약 75%는 개선용, 25%는 최종 평가용으로
            고정합니다. 같은 브라우저의 질문은 양쪽에 섞이지 않습니다. 최종
            평가용은 개선 과정에서 제외하세요.
          </p>
        )}
        <div className="filters">
          {d.scope === "real" && (
            <select
              className="opsSelect"
              aria-label="데이터 용도"
              value={part}
              onChange={(e) => choose(e.target.value)}
            >
              <option value="all">전체 용도</option>
              <option value="improve">개선용</option>
              <option value="holdout">최종 평가용</option>
            </select>
          )}
          <button
            className="outline"
            disabled={busy}
            onClick={() => download("csv")}
          >
            CSV 저장
          </button>
          <button
            className="outline"
            disabled={busy}
            onClick={() => download("json")}
          >
            JSON 저장
          </button>
        </div>
        <p role="status">{message}</p>
      </details>
    </>
  );
}

export default function Dashboard() {
  const [data, setData] = useState<Metrics>(),
    [days, setDays] = useState("7"),
    [split, setSplit] = useState("");
  const [scope, setScope] = useState<Scope>("real");
  const [saving, save] = useState(false);
  const [notice, notify] = useState("");
  const [filter, setFilter] = useState("all"),
    [query, setQuery] = useState(""),
    [offset, setOffset] = useState(0),
    [auth, setAuth] = useState(false),
    [refresh, update] = useState(0),
    [err, error] = useState(""),
    [busy, setBusy] = useState(false);
  useEffect(() => {
    setSplit(localStorage.split || asLocal(new Date(Date.now() - 86400000)));
  }, []);
  useEffect(() => {
    if (!split) return;
    let active = true;
    async function fetchData() {
      setBusy(true);
      try {
        const data = await api<Metrics>(
          "metrics?days=" +
            days +
            "&scope=" +
            scope +
            "&split=" +
            new Date(split).getTime() / 1000 +
            "&filter=" +
            filter +
            "&offset=" +
            offset +
            "&q=" +
            encodeURIComponent(query),
        );
        if (active) {
          setData(data);
          setAuth(false);
          error("");
        }
      } catch (e) {
        if (active) {
          const msg = (e as Error).message;
          setData(undefined);
          setAuth(msg.includes("관리자"));
          error(msg);
        }
      } finally {
        if (active) setBusy(false);
      }
    }
    fetchData();
    const id = setInterval(fetchData, 15000);
    return () => {
      active = false;
      clearInterval(id);
    };
  }, [scope, days, split, refresh, filter, query, offset]);
  function removed(label: string) {
    setOffset(0);
    update((i) => i + 1);
    notify(label + "을 휴지통으로 이동했습니다.");
  }
  async function classify(id: string, category: string | null) {
    save(true);
    notify("");
    try {
      await api("admin/classify", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id, category }),
      });
      setOffset(0);
      update((i) => i + 1);
      notify("분류를 저장했습니다.");
    } catch (e) {
      notify((e as Error).message);
    } finally {
      save(false);
    }
  }
  async function replay(id: string) {
    save(true);
    try {
      await api("admin/replay", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id }),
      });
      setQuery("");
      setOffset(0);
      setFilter("all");
      setScope("dev");
      update((i) => i + 1);
      notify(
        "같은 조건으로 새 개발자 테스트를 요청했습니다. 원래 기록은 유지됩니다.",
      );
    } catch {
      notify(
        "워커가 비었을 때 다시 시도하세요. 동일 요청은 분당 한 번만 재현할 수 있습니다.",
      );
    } finally {
      save(false);
    }
  }
  const d = data?.scope === scope ? data : undefined;
  return (
    <main className="page dash">
      <div className="row">
        <h1>운영 대시보드</h1>
        <div className="tools">
          <label className="selector">
            {days === "0"
              ? "전체 기간"
              : days === "1"
                ? "최근 24시간"
                : "최근 " + days + "일"}
            <ChevronDown size={15} />
            <select
              aria-label="집계 기간"
              value={days}
              onChange={(e) => {
                setOffset(0);
                setDays(e.target.value);
              }}
            >
              {["1", "7", "30", "0"].map((n, i) => (
                <option key={n} value={n}>
                  {["최근 24시간", "최근 7일", "최근 30일", "전체 기간"][i]}
                </option>
              ))}
            </select>
          </label>
          <button aria-label="새로고침" onClick={() => update((v) => v + 1)}>
            <RefreshCw className={busy ? "spin" : ""} size={18} />
          </button>
        </div>
      </div>
      {!auth && (
        <div className="audience">
          <div role="group" aria-label="통계에 포함할 기록">
            {(Object.keys(groups) as Scope[]).map((key) => (
              <button
                key={key}
                aria-pressed={scope === key}
                onClick={() => {
                  setScope(key);
                  setFilter("all");
                  setOffset(0);
                  notify("");
                }}
              >
                {groups[key]}
              </button>
            ))}
          </div>
          <p>
            {scope === "real"
              ? "점검·개발·부하·자동화·동시 실험·재평가 제외"
              : scope === "test"
                ? "모든 테스트 포함"
                : scope === "all"
                  ? "점검과 테스트 포함"
                  : groups[scope] + "만 집계"}{" "}
            · 15초마다 갱신
          </p>
        </div>
      )}
      {auth ? (
        <section className="panel signin">
          <h2>관리자 전용 페이지</h2>
          <p>
            질문과 피드백은 이 사이트를 만든 ChatGPT 계정으로 로그인한 후 확인할
            수 있습니다.
          </p>
          <a
            className="primary"
            target="_top"
            href="/signin-with-chatgpt?return_to=%2F%3Fadmin%3D1"
          >
            ChatGPT로 로그인
          </a>
        </section>
      ) : err ? (
        <p role="alert">{err}</p>
      ) : (
        d && (
          <>
            <FieldStats refresh={refresh} />
            <RecheckAdmin />
            <p className="health">
              Qwen 2.5 ·{" "}
              {d.online
                ? "조사 서버 연결됨"
                : d.auto
                  ? "최근 서버 응답 없음 · 요청 시 자동 시작"
                  : "조사 서버 응답 없음"}
            </p>
            <div className="kpis">
              <section className="panel">
                <h2>
                  <Users />
                  익명 방문 ID
                </h2>
                <b>{d.visitors}개</b>
                <p>질문한 ID {d.participants}개</p>
              </section>
              <section className="panel">
                <h2>
                  <MessageSquare />
                  기간 내 질문
                </h2>
                <b>{d.all.n}건</b>
                <p>전체 누적 {d.total}건</p>
              </section>
              <section className="panel">
                <h2>
                  <Clock3 />
                  평균 응답 시간
                </h2>
                <b>{seconds(d.avg)}</b>
                <p>p95 {seconds(d.p95)}</p>
              </section>
              <section className="panel">
                <h2>
                  <Star />
                  사용자 만족도
                </h2>
                <b>{score(d.all)}</b>
                <p>
                  평가 {d.all.ratings}건 · 오류 신고 {d.all.issues}건
                </p>
              </section>
            </div>
            <details className="panel trials">
              <summary>방문 ID 집계 방식과 품질 평가 자료</summary>
              <p>같은 브라우저 프로필에서는 쿠키가 유지되는 동안 하나의 ID를 사용합니다. 공유 브라우저에서는 여러 사람이 한 ID를 쓸 수 있고, 쿠키 삭제나 다른 프로필 사용으로 ID가 늘어날 수 있습니다.</p>
              <p>질문 수는 요청 건수입니다. 기기 수와 실제 인원은 측정하지 않습니다. 모집 인원과 만족도 평가 건수는 각각 따로 확인하세요.</p>
              <p>관리자 전용 파일에는 질문과 의견 원문이 포함됩니다. 외부 공유에 주의해 주세요.</p>
              <a href="/api/admin/quality" download>V13·V16 평가 보고서와 실행 원본 받기</a>
              <a href="/api/admin/baseline?version=13" download>변경 전 V13 데이터 백업 받기</a>
            </details>
            <section className="panel latency">
              <h2>
                <Clock3 />
                새로 조사한 답변
              </h2>
              <div className="breakdown">
                <p>
                  평균 완료 <strong>{seconds(d.fresh.mean)}</strong>
                </p>
                <p>
                  평균 큐 대기 <strong>{seconds(d.fresh.wait)}</strong>
                </p>
                <p>
                  평균 추론 <strong>{timing(d.fresh.inference)}</strong>
                </p>
                <p>
                  15초 이내{" "}
                  <strong>
                    {d.fresh.within} / {d.fresh.n}건
                  </strong>
                </p>
              </div>
              <p>
                평균 완료 목표는 15초 이내입니다. Qwen을 호출해 답변한 조사만
                집계하며 저장된 답변은 제외합니다.
              </p>
            </section>
            <Operations key={scope + days} d={d} days={days} />
            <details className="panel trials benchmark">
              <summary>V8 · V9 성능 실험과 검증 기록</summary>
              <p>
                같은 로컬 CPU 코어와 Qwen 0.5B에서 동시 요청 수별로 세 번씩
                측정했습니다. 일반 질문은 모두 캐시를 끄고 실행했습니다.
                처리량은 묶음별 소요 시간의 합으로 완료 건수를 나눈 값입니다.
              </p>
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      {[
                        "버전",
                        "동시 요청",
                        "표본",
                        "처리량 (건/초)",
                        "평균 대기",
                        "평균 완료",
                        "완료 p95",
                        "오류율",
                      ].map((x) => (
                        <th key={x}>{x}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {operations.map((r) => (
                      <tr key={r[0] + r[1]}>
                        {r.map((v, i) => (
                          <td key={i}>{v}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p>
                두 버전 모두 일반 질문 54건을 한 번씩 완료했습니다. 요약 54건,
                인용 ID 목록 30건이 같았습니다. 504, 커넥션 풀, 슬로우 쿼리 등
                질문에서 특정한 현상이 실제 로그와 일치하는지 검사했습니다. 이
                기준은 V8 45건, V9 54건이 충족했습니다.
              </p>
              <p>
                매출 손실 질문은 3회 평균 1.63초에서 0.003초로 줄고, 모델 호출은
                건당 1회에서 0회가 됐습니다. 이 값은 실험용 서버의 처리
                시간입니다. 운영 서버의 절전 복귀와 외부 통신은 포함하지
                않습니다.
              </p>
              <p>
                원본에는 범위 밖 질문을 포함한 실험과 CPU 시간 제한 실험, 실패
                및 복구 사례, 합성 한국어 질문 평가가 포함됩니다. 실험 결과와
                운영 통계는 분리했습니다.
              </p>
              <a href="/api/admin/experiments" download="five-whys-v9.json">
                실행 환경과 측정 원본 내려받기 (JSON)
              </a>
            </details>
            <details className="panel trials benchmark">
              <summary>격리 환경 성능 비교 · V6 ~ V8</summary>
              <p>
                각 동시 요청 수를 3회 반복했습니다. 버전마다 로컬 CPU 한
                코어에서 실제 Qwen을 호출했고, 저장된 답변은 사용하지
                않았습니다. 무료 서버의 절전 복귀와 외부 통신 시간은 포함하지
                않습니다.
              </p>
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      {[
                        "버전",
                        "동시 요청",
                        "답변 / 요청",
                        "처리량 (건/초)",
                        "평균 대기",
                        "평균 완료",
                        "완료 p95",
                        "실패율",
                      ].map((x) => (
                        <th key={x}>{x}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {trials.map((row) => (
                      <tr key={row[0] + row[1]}>
                        {row.map((x, i) => (
                          <td key={i}>{x}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p>
                V6와 V7의 동시 10건 중 매회 2건은 HTTP 429로 거절됐습니다.
                시간은 완료 건 기준이며 처리량은 전체 실험 시간당 답변 수입니다.
                V8은 54건 모두 근거 검증을 통과했습니다. V7과 공통인 48건은
                본문과 인용이 일치했습니다. V6와 공통인 48건은 요약이 같았으며,
                12건은 인용 로그와 본문이 달랐습니다.
              </p>
              <p>
                실험은 단일 워커가 요청을 순서대로 처리하는 조건입니다. 실제
                이용자의 답변 만족도는 별도 평가가 필요합니다.
              </p>
              <a href="/api/admin/benchmark" download="five-whys-v8.csv">
                측정 기록 162건 내려받기 (CSV)
              </a>
            </details>
            <Recovery
              scope={scope}
              key={scope}
              refresh={refresh}
              onChange={() => {
                setOffset(0);
                notify("");
                update((i) => i + 1);
              }}
            />
            <section className="panel inbox">
              <h2>
                <MessageSquare />
                사용자 질문 및 피드백
              </h2>
              <div className="filters">
                <input
                  value={query}
                  onChange={(e) => {
                    setQuery(e.target.value);
                    setOffset(0);
                  }}
                  aria-label="질문 또는 의견 검색"
                  placeholder="질문 또는 개선 의견 검색"
                />
                <label className="selector">
                  {filter === "rated"
                    ? "평가 있음"
                    : filter === "issues"
                      ? "오류 신고"
                      : filter === "failed"
                        ? "실행 실패"
                        : filter === "holdout"
                          ? "최종 평가용"
                          : filter === "improve"
                            ? "개선용"
                            : "전체 질문"}
                  <ChevronDown size={15} />
                  <select
                    aria-label="피드백 필터"
                    value={filter}
                    onChange={(e) => {
                      setFilter(e.target.value);
                      setOffset(0);
                    }}
                  >
                    <option value="all">전체 질문</option>
                    <option value="rated">평가 있음</option>
                    <option value="issues">오류 신고</option>
                    <option value="failed">실행 실패</option>
                    {scope === "real" && (
                      <>
                        <option value="improve">개선용</option>
                        <option value="holdout">최종 평가용</option>
                      </>
                    )}
                  </select>
                </label>
              </div>
              {days === "0" && !query && filter === "all" && (
                <BulkRemove
                  key={scope}
                  scope={scope}
                  onChange={() => removed("해당 분류 전체 기록")}
                />
              )}
              {scope in labels &&
                (days !== "0" || query || filter !== "all") && (
                  <small>
                    분류 전체 삭제는 전체 기간에서 검색과 필터를 해제하면 사용할
                    수 있습니다.
                  </small>
                )}
              <div role="status">{notice}</div>
              {d.entries.map((e) => (
                <article key={e.id}>
                  <div className="tags">
                    <span className={"badge " + e.status}>
                      {statusLabel[e.status]}
                    </span>
                    <strong>{labels[e.category_key]}{e.release==="V13" && e.category_key==="ops" && /\(운영 점검 [A-H]\)$/.test(e.question) ? " · 재점검" : ""}</strong>
                    <small>
                      {e.alias} · {e.release || "배포 미기록"}{" "}
                      {e.dataset ? "· " + partition(e.dataset) : ""}{" "}
                      {e.replay_of ? "· 실패 재현" : ""}
                    </small>
                    {dateLabel(e.created)} · {e.service} · {e.period}
                  </div>
                  <h3>{e.question}</h3>
                  {e.status === "failed" && (
                    <p>
                      {failureLabel(e.failure)} · 시도 {e.attempts}회
                    </p>
                  )}
                  {e.summary && (
                    <p>
                      {e.summary}{" "}
                      {e.model && (
                        <small>
                          {" "}
                          · {e.model}
                          {e.engine === "cache" ? " · 저장된 답변" : ""}
                        </small>
                      )}
                    </p>
                  )}
                  {e.rating ? (
                    <div className="reviewline">
                      <strong>★ {e.rating} / 5</strong>
                      {!!e.issue && <b>오류 신고</b>}{" "}
                      {e.reviewed && <small>{dateLabel(e.reviewed)}</small>}
                      {e.comment && <p>{e.comment}</p>}
                    </div>
                  ) : (
                    <p>아직 평가가 없습니다.</p>
                  )}
                  <div className="audit">
                    <details>
                      <summary>소요 시간 · {seconds(e.duration)}</summary>
                      <div className="breakdown">
                        <p>
                          큐 대기 <strong>{seconds(e.wait)}</strong>
                        </p>
                        {e.timings &&
                          (Object.keys(stages) as (keyof typeof stages)[]).map(
                            (key) => (
                              <p key={key}>
                                {stages[key]}{" "}
                                <strong>
                                  {(key === "modelInitMs" &&
                                    e.timings?.modelReused) ||
                                  (key === "mcpInitMs" && e.timings?.mcpReused)
                                    ? "재사용"
                                    : timing(e.timings?.[key])}
                                </strong>
                              </p>
                            ),
                          )}
                      </div>
                      <p>
                        {e.engine === "cache"
                          ? "저장된 답변을 제공했습니다."
                          : e.timings
                            ? "작업 획득 방식은 " +
                              ({
                                startup: "서버 시작",
                                poll: "주기적 확인",
                                wake: "즉시 알림",
                                drain: "이전 작업 완료",
                              }[e.timings.trigger || ""] || "미확인") +
                              "입니다. 알림과 획득 시간은 큐 대기와 겹칠 수 있습니다."
                            : "단계별 기록이 없습니다."}
                      </p>
                    </details>
                    <div>
                      {e.status === "failed" && (
                        <button disabled={saving} onClick={() => replay(e.id)}>
                          개발자 테스트로 재현
                        </button>
                      )}
                      <select
                        className="opsSelect"
                        disabled={
                          saving ||
                          ((e.release==="V13" || e.release==="V16" || e.release==="V18" || e.release==="V19" || e.release==="V20") && /\(운영 점검 [A-H]\)$/.test(e.question))
                        }
                        aria-label="질문 분류"
                        value={
                          e.category ??
                          (e.test_override != null ? e.category_key : "")
                        }
                        onChange={(ev) =>
                          classify(e.id, ev.target.value || null)
                        }
                      >
                        <option value="">
                          자동 분류 ·{" "}
                          {e.category || e.test_override != null
                            ? "복원"
                            : labels[e.category_key]}
                        </option>
                        {Object.entries(labels).map(([k, v]) => (
                          <option key={k} value={k}>
                            {v}
                          </option>
                        ))}
                      </select>
                      {e.rating != null && (
                        <Remove
                          admin
                          feedback
                          disabled={saving}
                          record={e}
                          onDeleted={() => removed("피드백")}
                        />
                      )}
                      <Remove
                        admin
                        record={e}
                        disabled={saving}
                        onDeleted={() => removed("조사 기록")}
                      />
                    </div>
                  </div>
                </article>
              ))}
              {!d.entries.length && <p>조건에 맞는 질문이 없습니다.</p>}
              {(offset > 0 || d.more) && (
                <div className="row">
                  <button
                    className="outline"
                    disabled={!offset}
                    onClick={() => setOffset(offset - 10)}
                  >
                    이전
                  </button>
                  {1 + offset / 10} 페이지
                  <button
                    className="outline"
                    disabled={!d.more}
                    onClick={() => setOffset(offset + 10)}
                  >
                    다음
                  </button>
                </div>
              )}
            </section>
            <div className="cols">
              <section className="panel">
                <h2>
                  <ChartColumn />
                  조사 결과 분포
                </h2>
                {["답변", "판단 보류", "실패"].map((s, i) => (
                  <div className="dist" key={s}>
                    <div className="row">
                      {s}
                      <span>
                        {d.outcomes[i]}건 · {percent(d.outcomes[i], d.all.n)}
                      </span>
                    </div>
                    <div>
                      <i
                        style={{
                          width: d.all.n
                            ? (d.outcomes[i] / d.all.n) * 100 + "%"
                            : "0",
                        }}
                      />
                    </div>
                  </div>
                ))}
              </section>
              <section className="panel">
                <h2>
                  <Activity />
                  요청 및 모델 사용량
                </h2>
                {[
                  ["RPS (최근 60초)", d.rps.toFixed(2)],
                  [
                    "평균 큐 대기 시간",
                    d.queue === null
                      ? "—"
                      : (d.queue * 1000).toFixed(2) + " ms",
                  ],
                  ["HTTP 429 발생률", percent(d.errors[0], d.requests)],
                  ["HTTP 500 발생률", percent(d.errors[1], d.requests)],
                  [
                    "Qwen 호출 및 API 비용",
                    d.calls + "회 · $" + d.cost.toFixed(2),
                  ],
                ].map(([label, val]) => (
                  <p key={label} className="row">
                    {label}
                    <strong>{val}</strong>
                  </p>
                ))}
              </section>
            </div>
            <section className="panel comparison">
              <div className="row">
                <h2>
                  <SlidersHorizontal />
                  피드백 개선 전후 비교
                </h2>
                <label>
                  개선 적용 시점{" "}
                  <input
                    type="datetime-local"
                    value={split}
                    onChange={(e) => {
                      if (e.target.value) {
                        localStorage.split = e.target.value;
                        setSplit(e.target.value);
                      }
                    }}
                  />
                </label>
              </div>
              <p>
                선택한 기간 내 조사 시작 시각을 기준으로 나눕니다. 개선 사항을
                적용한 시점으로 설정하세요.
              </p>
              <table>
                <thead>
                  <tr>
                    {["구분", "질문", "답변율", "오류 신고", "만족도"].map(
                      (s) => (
                        <th key={s}>{s}</th>
                      ),
                    )}
                  </tr>
                </thead>
                <tbody>
                  {[d.before, d.after].map((s, i) => (
                    <tr key={i}>
                      <td>{i ? "개선 후" : "개선 전"}</td>
                      <td>{s.n}건</td>
                      <td>{percent(s.answered, s.n)}</td>
                      <td>{s.issues}건</td>
                      <td>{score(s)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
            <p>
              응답 시간은 큐 대기와 MCP 연결 시간을 포함합니다. HTTP 지표는 조사
              요청 기준이며, 표본이 없으면 — 로 표시합니다.
            </p>
          </>
        )
      )}
    </main>
  );
}
