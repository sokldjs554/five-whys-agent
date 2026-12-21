"use client";
import { Recovery } from "./Recovery";
import Remove from "./Remove";
import { useEffect, useState, useRef, type ReactNode } from "react";
import {
  Activity,
  ArrowUpRight,
  ArrowUp,
  BarChart3,
  BookOpen,
  Box,
  Check,
  ChevronDown,
  CircleHelp,
  Clock3,
  Database,
  FileSearch,
  Files,
  GitBranch,
  History,
  LoaderCircle,
  Menu,
  Moon,
  Plus,
  RefreshCw,
  Search,
  Sparkles,
  Sun,
  X,
  Cpu,
  Zap,
} from "lucide-react";
import Waves from "./Waves";
import {
  api,
  services,
  periods,
  Run,
  Step,
  dateLabel,
  statusLabel,
} from "./types";
import Result from "./Result";
import Dashboard from "./Dashboard";

const samples = [
  [
    Activity,
    "장애 원인 조사",
    "주문 서비스에서 504 오류가 발생한 이유가 뭐야?",
  ],
  [
    GitBranch,
    "배포 영향 분석",
    "최근 배포가 주문 서비스 장애에 영향을 미쳤어?",
  ],
  [History, "과거 장애 검색", "이전에도 주문 서비스에 비슷한 장애가 있었어?"],
  [Files, "보고서 비교", "커넥션 풀 고갈과 캐시 스탬피드의 원인을 비교해 줘."],
  [FileSearch, "근거 검증", "커넥션 풀 고갈을 뒷받침하는 로그를 보여 줘."],
  [Zap, "쿼리 분석", "주문 서비스의 customer_ref 슬로우 쿼리를 조사해 줘."],
] as const;
function Selector({
  icon,
  value,
  options,
  change,
  label,
}: {
  icon: ReactNode;
  value: string;
  options: string[];
  change: (v: string) => void;
  label: string;
}) {
  return (
    <label className="selector">
      {icon}
      {value}
      <ChevronDown size={14} />
      <select
        aria-label={label}
        value={value}
        onChange={(e) => change(e.target.value)}
      >
        {options.map((s) => (
          <option key={s}>{s}</option>
        ))}
      </select>
    </label>
  );
}
function Home({
  start,
  initial,
}: {
  start: (q: string, s: string, p: string, engine: string) => void;
  initial: string;
}) {
  const [q, setQ] = useState(initial),
    [service, setService] = useState(services[0]),
    [period, setPeriod] = useState(periods[0]),
    [group, setGroup] = useState(0);
  const [local, setLocal] = useState<boolean>();
  const [auto, setAuto] = useState(false);
  const [cohort, enrolled] = useState("");
  const [size, setSize] = useState("");
  useEffect(() => {
    const check = (path: string) =>
      api<{ local: boolean; auto: boolean; model: string; cohort?: string }>(
        path,
      )
        .then((c) => {
          if (path === "config") enrolled(c.cohort || "");
          setLocal(c.local);
          setAuto(c.auto);
          setSize(c.model);
        })
        .catch(() => setLocal(false));
    check("config");
    const timer = setInterval(() => check("health"), 30000);
    return () => clearInterval(timer);
  }, []);
  const input = useRef<HTMLTextAreaElement>(null);
  const [warn, setWarn] = useState(false);
  function submit() {
    if (q.trim()) {
      start(q.trim(), service, period, "local");
    } else {
      setWarn(true);
      input.current?.focus();
    }
  }
  useEffect(() => {
    if (initial) input.current?.focus();
  }, [initial]);
  return (
    <main className="home">
      <Waves />
      <div className="center">
        <img className="core" src="/core.svg" alt="" />
        <h1>어떤 장애를 조사할까요?</h1>
        <p className="subtitle">
          AI가 주문 장애 예제의 로그와 배포 이력, 과거 보고서를 분석해{" "}
          <span>원인과 근거를 찾아드려요.</span>
        </p>
        {cohort && (
          <a href="/participate" className="enrolled">
            {cohort === "study" ? "외부 평가" : "동시 접속 실험"} 참여 중 · 코드
            확인 및 종료 <ArrowUpRight size={14} />
          </a>
        )}
        <form
          className="composer"
          onSubmit={(e) => {
            e.preventDefault();
            submit();
          }}
        >
          <textarea
            ref={input}
            value={q}
            maxLength={700}
            aria-label="장애 상황 또는 질문"
            placeholder="장애 상황이나 궁금한 점을 입력해 주세요"
            onChange={(e) => {
              setQ(e.target.value);
              setWarn(false);
            }}
            onKeyDown={(e) => {
              if (
                e.key === "Enter" &&
                !e.shiftKey &&
                !e.nativeEvent.isComposing &&
                e.keyCode !== 229
              ) {
                e.preventDefault();
                submit();
              }
            }}
          />
          {warn && (
            <small className="warn" role="alert">
              조사할 질문을 입력해 주세요.
            </small>
          )}
          <div className="actions">
            <Selector
              icon={<Box />}
              label="서비스"
              value={service}
              options={services}
              change={setService}
            />
            <i />
            <Selector
              icon={<Clock3 />}
              label="조사 기간"
              value={period}
              options={periods}
              change={setPeriod}
            />
            <i className="engine-line" />
            <div className="planner">
              <span
                className="selector"
                title={
                  local === false
                    ? "모델 연결 대기 중"
                    : "Qwen 2.5 " + (size ? size + "B " : "") + "Instruct"
                }
              >
                <Cpu />
                Qwen 2.5
              </span>
            </div>
            <button type="submit" className="primary">
              조사 시작 <ArrowUp size={19} strokeWidth={2.4} />
            </button>
          </div>
        </form>
        <p className="storage">
          질문과 피드백은 서버에 저장되며 관리자만 모아 볼 수 있습니다.
          개인정보나 인증 키는 입력하지 마세요.
        </p>
        {local === false && (
          <p className="storage">
            {auto
              ? "첫 질문이 들어오면 Qwen 서버를 시작합니다. 준비에 1분 이상 걸릴 수 있습니다."
              : "Qwen 서버 연결을 기다리고 있습니다. 연결되지 않으면 조사가 시간 초과로 종료됩니다."}
          </p>
        )}
        <div className="learnNav">
          <a href="/practice">장애 조사 실습 →</a>
          <a href="/participate">익명 평가 참여</a>
          <a href="/#examples">저장된 사례 보기</a>
        </div>
        <section className="examples">
          <div className="row">
            <h2>
              <Sparkles size={18} />
              추천 질문
            </h2>
            <button
              className="muted"
              onClick={() => setGroup((v) => (v === 0 ? 3 : 0))}
            >
              <RefreshCw size={14} />
              다른 질문 보기
            </button>
          </div>
          <div className="cards">
            {samples.slice(group, group + 3).map(([Icon, title, question]) => (
              <button
                className="sample"
                key={title}
                onClick={() => {
                  setQ(question);
                  setWarn(false);
                  input.current?.focus();
                }}
              >
                <div>
                  <b>
                    <Icon size={19} />
                  </b>
                  {title}
                  <ArrowUpRight className="corner" size={18} />
                </div>
                <p>{question}</p>
              </button>
            ))}
          </div>
        </section>
        <p className="note">
          <Database size={14} />
          <span>Five Whys Agent · 주문 서비스 합성 데이터</span>
        </p>
      </div>
    </main>
  );
}

function HistoryView({
  open,
  archive,
  newRun,
}: {
  open: (id: string) => void;
  archive: boolean;
  newRun: () => void;
}) {
  const [notice, notify] = useState("");
  const [revision, reload] = useState(0);
  const [cursor, setCursor] = useState<Run>();
  const [loading, setLoading] = useState(false);
  const [list, setList] = useState<Run[]>(),
    [filter, setFilter] = useState(""),
    [err, error] = useState("");
  useEffect(() => {
    let active = true;
    api<Run[]>(archive ? "examples" : "history")
      .then((rows) => {
        if (!active) return;
        error("");
        setList(rows);
        setCursor(!archive && rows.length === 100 ? rows.at(-1) : undefined);
      })
      .catch((e) => {
        if (active) error(e.message);
      });
    return () => {
      active = false;
    };
  }, [revision, archive]);
  async function loadOlder() {
    const last = cursor;
    if (!last || loading) return;
    setLoading(true);
    notify("");
    try {
      const rows = await api<Run[]>(
        "history?before=" + last.created + "&cursor=" + last.id,
      );
      setList((prev) => [...(prev || []), ...rows]);
      setCursor(rows.length === 100 ? rows.at(-1) : undefined);
    } catch (e) {
      notify((e as Error).message);
    } finally {
      setLoading(false);
    }
  }
  const filtered = list?.filter((r) =>
    (r.question + " " + (r.title || ""))
      .toLowerCase()
      .includes(filter.toLowerCase()),
  );
  return (
    <main className="page">
      <div className="row">
        <h1>조사 기록</h1>
        <button className="primary" onClick={newRun}>
          <Plus />새 조사
        </button>
      </div>
      <div className="tabs history-tabs">
        <button
          className={archive ? "" : "active"}
          onClick={() => open("history")}
        >
          내 조사 기록
        </button>
        <button
          className={archive ? "active" : ""}
          onClick={() => open("examples")}
        >
          공개 실행 사례
        </button>
      </div>
      <p>
        {archive
          ? "GitHub에 공개된 실행 기록 19건입니다. 새 조사와 운영 통계에는 포함되지 않습니다."
          : "이 브라우저에서 요청한 조사입니다. 피드백만 삭제하면 질문과 답변은 남습니다."}
      </p>
      <label className="field">
        <Search />
        <input
          placeholder="질문 검색"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
        />
      </label>
      {notice && <p role="status">{notice}</p>}
      {!archive && (
        <Recovery
          refresh={revision}
          onChange={() => {
            notify("");
            reload((i) => i + 1);
          }}
        />
      )}
      <div className="panel records">
        {err ||
          (!filtered ? (
            <LoaderCircle className="spin" />
          ) : filtered.length ? (
            filtered.map((r) => (
              <div className="record-row" key={r.id}>
                <button
                  className="record"
                  onClick={() => open((archive ? "examples/" : "run/") + r.id)}
                >
                  <div>
                    <span className={"badge " + r.status}>
                      {statusLabel[r.status]}
                    </span>
                    <strong>{r.title || r.question}</strong>
                    <p>
                      {archive
                        ? r.question
                        : r.service + " · " + dateLabel(r.created)}
                    </p>
                  </div>
                  <ArrowUpRight />
                </button>
                {!archive && (
                  <div className="history-actions">
                    {r.reviewed != null && (
                      <Remove
                        feedback
                        record={r}
                        onDeleted={() => {
                          setList((rows) =>
                            rows?.map((row) =>
                              row.id === r.id
                                ? { ...row, reviewed: null }
                                : row,
                            ),
                          );
                          notify("피드백을 휴지통으로 이동했습니다.");
                          reload((i) => i + 1);
                        }}
                      />
                    )}
                    <Remove
                      record={r}
                      onDeleted={() => {
                        setList((rows) =>
                          rows?.filter((row) => row.id !== r.id),
                        );
                        notify("조사 기록을 휴지통으로 이동했습니다.");
                        reload((i) => i + 1);
                      }}
                    />
                  </div>
                )}
              </div>
            ))
          ) : (
            <div className="empty">
              <History size={35} />
              {filter ? "검색 결과가 없습니다." : "아직 조사 기록이 없습니다."}
              {!filter && (
                <button className="outline" onClick={newRun}>
                  첫 조사 시작하기
                </button>
              )}
            </div>
          ))}
      </div>
      {cursor && (
        <button className="outline" disabled={loading} onClick={loadOlder}>
          {loading ? "불러오는 중…" : "이전 기록 더 보기"}
        </button>
      )}
    </main>
  );
}

function Guide({ close }: { close: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  return (
    <dialog
      ref={ref}
      onCancel={close}
      onClick={(e) => {
        if (e.target === ref.current) close();
      }}
    >
      <div className="guide">
        <div className="row">
          <h2>
            <BookOpen />
            사용 가이드
          </h2>
          <button aria-label="닫기" onClick={close}>
            <X />
          </button>
        </div>
        {[
          "장애 상황을 질문하세요",
          "조사 과정을 확인하세요",
          "결론과 근거를 검토하세요",
          "답변을 평가해 주세요",
        ].map((s, i) => (
          <article key={s}>
            <b>0{i + 1}</b>
            <div>
              <strong>{s}</strong>
              <p>
                {
                  [
                    "서비스와 기간을 선택하고 질문을 입력하세요. 추천 질문을 누르면 내용을 수정할 수 있습니다. 같은 브라우저에서 15분 이내에 질문과 조사 조건이 같으면 검증된 답변을 다시 보여드립니다. 결과 화면에서 새로 조사할 수 있습니다.",
                    "Qwen이 검색 순서와 검색어를 정합니다. 근거가 부족하면 규칙 기반으로 한 번 더 검색할 수 있습니다. 실행 기록을 펼쳐 실제 MCP 입력과 반환값을 확인하세요.",
                    "인용 번호를 누르면 원문을 볼 수 있습니다. 근거가 부족하면 판단을 보류하고 필요한 자료를 안내합니다.",
                    "별점과 함께 오류나 개선 의견을 남겨 주세요. 평가는 질문과 함께 서버에 저장되며 관리자가 확인할 수 있습니다.",
                  ][i]
                }
              </p>
            </div>
          </article>
        ))}
        <p className="guideNote">
          주문 서비스 합성 장애의 기준 시각은 2026년 7월 3일 14시
          15분(KST)입니다. 기간 필터는 현재 로그와 배포에 적용됩니다. 과거
          보고서 9건은 별도로 검색합니다. 질문과 피드백은 서버에 저장됩니다.
          민감한 정보는 입력하지 마세요.
        </p>
        <button className="primary" onClick={close}>
          확인
        </button>
      </div>
    </dialog>
  );
}

export default function App() {
  const [route, setRoute] = useState(""),
    [light, setLight] = useState(false),
    [guide, setGuide] = useState(false),
    [menu, setMenu] = useState(false);
  const [result, setResult] = useState<Run>(),
    [draft, setDraft] = useState(""),
    [question, setQuestion] = useState(""),
    [phase, setPhase] = useState("조사 대기 중"),
    [steps, setSteps] = useState<Step[]>([]),
    [err, setErr] = useState("");
  const sending = useRef(false);
  const active = useRef<AbortController | null>(null);
  useEffect(() => {
    setLight(localStorage.theme === "light");
    if (location.search === "?admin=1")
      history.replaceState(null, "", "/#dashboard");
    function sync() {
      active.current?.abort();
      const hash = location.hash.slice(1);
      const path =
        /^(history|examples|examples\/[a-z0-9-]+|dashboard|run\/[a-f0-9]+)$/.test(
          hash,
        )
          ? hash
          : "";
      setRoute(path);
      setMenu(false);
      setErr("");
      window.scrollTo(0, 0);
      if (path.includes("/")) {
        setResult(undefined);
        const control = new AbortController();
        active.current = control;
        async function loadRun() {
          let failures = 0;
          for (; !control.signal.aborted;) {
            let r: Run;
            try {
              r = await api<Run>(path, { signal: control.signal });
              failures = 0;
            } catch (e) {
              if (control.signal.aborted) return;
              if ((e as { status?: number }).status === 404) throw e;
              if (++failures > 3)
                throw new Error(
                  "결과를 불러올 수 없습니다. 연결이 복구되면 조사 기록에서 같은 요청을 열어 주세요.",
                );
              setPhase("연결을 다시 확인하고 있습니다 · " + failures + "/3");
              await new Promise((resolve) =>
                setTimeout(resolve, 1000 * failures),
              );
              continue;
            }
            if (control.signal.aborted) return;
            if (r.status === "running" || r.status === "queued") {
              setQuestion(r.question);
              setRoute("progress");
              setSteps(r.steps);
              const last = r.steps.at(-1)?.title || "";
              setPhase(
                r.status === "queued"
                  ? (r.position
                      ? "처리 순서 " + r.position + "번째"
                      : "조사 대기 중") +
                      (r.eta
                        ? " · 약 " + r.eta + "초 후 시작 예상"
                        : r.workerRecent
                          ? " · 워커 응답 확인"
                          : " · 서버의 첫 응답 대기 중")
                  : (r.attempt === 2 ? "자동 재시도 중 · " : "") +
                      (!last
                        ? "워커가 요청을 받았습니다"
                        : last === "질문 접수"
                          ? "조사 범위와 모델 확인 중"
                          : last === "Qwen 모델 준비 중"
                            ? "Qwen 모델과 조사 도구를 준비하고 있습니다"
                            : last === "모델 준비 완료"
                              ? "Qwen이 조사 계획을 만들고 있습니다"
                              : last.includes("Qwen")
                                ? "MCP 검색 준비 중"
                                : "근거 검색 및 검증 중"),
              );
              await new Promise((resolve) => setTimeout(resolve, 1200));
            } else {
              if (r.release === "V20" && path.startsWith("run/")) {
                const opened = () => {
                  if (
                    document.visibilityState === "visible" &&
                    !control.signal.aborted
                  ) {
                    document.removeEventListener("visibilitychange", opened);
                    void fetch("/api/" + path + "/opened", {
                      method: "POST",
                      headers: { "Content-Type": "application/json" },
                      body: "{}",
                      keepalive: true,
                    }).catch(() => {});
                  }
                };
                document.addEventListener("visibilitychange", opened);
                control.signal.addEventListener(
                  "abort",
                  () =>
                    document.removeEventListener("visibilitychange", opened),
                  { once: true },
                );
                opened();
              }
              setResult(r);
              setRoute(path);
              return;
            }
          }
        }
        loadRun().catch((e) => {
          if (!control.signal.aborted) setErr(e.message);
        });
      }
    }
    sync();
    window.addEventListener("hashchange", sync);
    return () => window.removeEventListener("hashchange", sync);
  }, []);
  function navigate(path = "", q = "") {
    active.current?.abort();
    setDraft(q);
    setMenu(false);
    setErr("");
    if (location.hash.slice(1) !== path) location.hash = path;
    else setRoute(path);
    window.scrollTo(0, 0);
  }
  async function start(
    q: string,
    service: string,
    period: string,
    engine: string,
    refresh = false,
  ) {
    if (sending.current) return;
    sending.current = true;
    const control = new AbortController();
    active.current?.abort();
    active.current = control;
    setQuestion(q);
    setSteps([]);
    setPhase("조사 대기 중");
    setErr("");
    setRoute("progress");
    setDraft("");
    window.scrollTo(0, 0);
    try {
      const requestId = crypto.randomUUID();
      const send = (attempt: number) =>
        fetch("/api/investigate", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            question: q,
            service,
            period,
            engine,
            refresh,
            requestId,
            retried: attempt > 0,
          }),
          signal: control.signal,
        });
      let res: Response;
      // A network retry and queue retry share a single budget and request ID.
      for (let attempt = 0; ; attempt++) {
        if (control.signal.aborted) return;
        try {
          res = await send(attempt);
        } catch {
          if (control.signal.aborted) return;
          if (attempt)
            throw Error(
              "연결이 끊겼습니다. 조사 기록에서 접수 여부를 먼저 확인해 주세요.",
            );
          setPhase("연결을 다시 확인하고 있습니다 · 1/1");
          await new Promise((resolve) => setTimeout(resolve, 1200));
          continue;
        }
        if (res.status !== 429) break;
        const seconds = Number(res.headers.get("Retry-After"));
        const detail = await res.json().catch(() => ({}));
        const queue = detail?.cause === "queue";
        const valid = Number.isInteger(seconds) && seconds > 0 && seconds <= 60;
        if (!attempt && queue && valid && seconds <= 8) {
          setPhase(
            `대기열이 가득 찼습니다. 약 ${seconds}초 후 한 번 더 접수합니다.`,
          );
          await new Promise((resolve) =>
            setTimeout(resolve, (seconds + Math.random()) * 1000),
          );
          continue;
        }
        const reason = queue
          ? "대기열이 가득 찼습니다."
          : detail?.cause === "visitor"
            ? "이 브라우저의 분당 요청 한도에 도달했습니다."
            : "전체 요청이 일시적으로 많습니다.";
        throw Error(
          reason +
            (valid
              ? ` 약 ${seconds}초 후 다시 시도해 주세요.`
              : " 잠시 후 다시 시도해 주세요."),
        );
      }
      if (!res.ok || !res.body) throw Error("조사 요청에 실패했습니다.");
      const data = await res.json();
      if (!control.signal.aborted) navigate("run/" + data.id);
    } catch (e) {
      if (!control.signal.aborted) setErr((e as Error).message);
    } finally {
      sending.current = false;
    }
  }
  const nav = [
    ["", "AI 장애 조사", Sparkles],
    ["history", "조사 기록", History],
    ["dashboard", "대시보드", BarChart3],
  ] as const;
  return (
    <div className={"app" + (light ? " light" : "")}>
      <header>
        <div className="bar">
          <button className="brand" onClick={() => navigate()}>
            <img src="/brand.svg" alt="" />
            Five Whys AI
          </button>
          <nav className={menu ? "show" : ""}>
            {nav.map(([link, label, Icon]) => (
              <button
                key={link}
                className={
                  route === link ||
                  (link === "history" && route.startsWith("examples")) ||
                  (!link &&
                    route !== "dashboard" &&
                    route !== "history" &&
                    !route.startsWith("examples"))
                    ? "selected"
                    : ""
                }
                onClick={() => navigate(link)}
              >
                <Icon size={17} />
                {label}
              </button>
            ))}
          </nav>
          <div className="tools">
            <button
              aria-label="사용 가이드"
              onClick={() => {
                setGuide(true);
                setMenu(false);
              }}
            >
              <CircleHelp size={18} />
              <span>사용 가이드</span>
            </button>
            <i />
            <button
              aria-label={light ? "다크 모드" : "라이트 모드"}
              onClick={() => {
                setLight(!light);
                localStorage.theme = light ? "dark" : "light";
              }}
            >
              {light ? <Moon size={20} /> : <Sun size={20} />}
            </button>
            <button
              aria-label="메뉴"
              aria-expanded={menu}
              className="menu"
              onClick={() => setMenu(!menu)}
            >
              {menu ? <X /> : <Menu />}
            </button>
          </div>
        </div>
      </header>
      {err ? (
        <main className="page">
          <div className="panel empty" role="alert">
            {err}
            <button className="outline" onClick={() => navigate("history")}>
              조사 기록 확인
            </button>
            <button className="outline" onClick={() => navigate("", question)}>
              다시 질문하기
            </button>
          </div>
        </main>
      ) : route === "dashboard" ? (
        <Dashboard />
      ) : route === "history" || route === "examples" ? (
        <HistoryView
          archive={route === "examples"}
          key={route}
          open={(path) => navigate(path)}
          newRun={() => navigate()}
        />
      ) : route === "progress" ? (
        <main className="page short">
          <small>실시간 조사</small>
          <h1>장애를 조사하고 있어요</h1>
          <p>{question}</p>
          <section className="panel" aria-live="polite">
            {steps.map((s, i) => (
              <div className="stage done" key={i}>
                <Check />
                <div>
                  {s.title}
                  <p>{s.detail}</p>
                </div>
              </div>
            ))}
            <div className="stage now">
              <LoaderCircle className="spin" />
              <div>{phase}</div>
            </div>
          </section>
          <a className="lookBack" href="/#examples">
            기다리는 동안 저장된 조사 사례 열기 →
          </a>
          <p>
            페이지를 떠나도 조사는 계속됩니다. 같은 브라우저의 조사 기록에서
            다시 열 수 있습니다. 예상 시간은 최근 처리 속도에 따라 달라집니다.
          </p>
          <button
            className="outline"
            onClick={() => {
              active.current?.abort();
              navigate("", question);
            }}
          >
            메인으로 돌아가기
          </button>
        </main>
      ) : route.includes("/") ? (
        result ? (
          <Result
            key={result.id}
            run={result}
            go={navigate}
            onContinue={(q) =>
              start(q, result.service, result.period, "local", true)
            }
            refresh={() =>
              start(
                result.question,
                result.service,
                result.period,
                "local",
                true,
              )
            }
          />
        ) : (
          <div className="empty">
            <LoaderCircle className="spin" />
          </div>
        )
      ) : (
        <Home start={start} initial={draft} />
      )}
      {guide && <Guide close={() => setGuide(false)} />}
    </div>
  );
}
