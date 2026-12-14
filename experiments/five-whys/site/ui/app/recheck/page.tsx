"use client";
import { useState, useEffect, useRef } from "react";
import { Star, ArrowRight, ShieldCheck, LoaderCircle } from "lucide-react";
import Result from "../Result";
import { Run } from "../types";
type Rating = { scores: number[]; comment: string; revision: number };
type State = {
  question: string;
  progress?: { position: number; status: string; steps: string[] };
  review: Rating | null;
  answer?: Run;
  launches: number;
};
const labels = [
  "조사 결과가 도움이 되었나요?",
  "답변의 정확성",
  "제시된 근거의 관련성",
  "설명의 이해도",
  "추가 조사 안내의 유용성",
];
async function send(code: string, action: string, body: object = {}) {
  const res = await fetch("/api/recheck", {
    method: "POST",
    credentials: "omit",
    cache: "no-store",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ code, action, ...body }),
  });
  if (!res.ok)
    throw Error(
      res.status === 401
        ? "코드를 확인하거나 관리자에게 질문 연결을 요청해 주세요."
        : res.status === 409
          ? "다른 창에서 제출한 내용이 있습니다. 코드를 다시 입력해 최신 평가를 확인해 주세요."
          : res.status === 429
            ? "조사 대기열이 가득 찼거나 재시도 횟수를 초과했습니다. 잠시 후 다시 확인해 주세요."
            : "연결을 확인하고 다시 시도해 주세요.",
    );
  return res.json();
}
function Form({ code, initial }: { code: string; initial: Rating | null }) {
  const [r, set] = useState(
    initial ?? { scores: [0, 0, 0, 0, 0], revision: 0, comment: "" },
  );
  const [saved, save] = useState(!!initial),
    [busy, wait] = useState(false),
    [note, notify] = useState("");
  const token = useRef("");
  async function submit() {
    if (busy || r.scores.includes(0)) return;
    wait(true);
    notify("");
    token.current ||= crypto.randomUUID().replaceAll("-", "");
    try {
      const res = await send(code, "submit", { ...r, request: token.current });
      set({ ...r, revision: res.revision });
      save(true);
      token.current = "";
      notify(
        res.kind === "duplicate"
          ? "동일한 평가가 이미 저장되어 한 번만 반영했습니다."
          : res.kind === "first"
            ? "참여해 주셔서 감사합니다."
            : "수정 이력을 저장했습니다.",
      );
    } catch (e) {
      notify((e as Error).message);
    } finally {
      wait(false);
    }
  }
  return (
    <section className="panel review survey">
      <div className="row">
        <h2>
          {saved
            ? "재평가 제출 완료"
            : r.revision
              ? "재평가 수정"
              : "답변 평가"}
        </h2>
        {saved && (
          <button
            className="outline"
            onClick={() => {
              save(false);
              notify("");
            }}
          >
            수정하기
          </button>
        )}
      </div>
      {saved ? (
        <p>
          가장 최근에 제출한 재평가가 반영됩니다. 수정한 횟수는 {r.revision - 1}
          회입니다.
        </p>
      ) : (
        <>
          <p>
            각 항목에서 별점을 선택해 주세요. 1점이 가장 낮고 5점이 가장
            높습니다.
          </p>
          {labels.map((name, i) => (
            <fieldset key={name}>
              <legend>
                {i === 0 ? (
                  <>
                    <small>전체 만족도</small>
                    <br />
                  </>
                ) : null}
                {name}
              </legend>
              <div className="stars">
                {[1, 2, 3, 4, 5].map((n) => (
                  <button
                    type="button"
                    key={n}
                    aria-label={name + " " + n + "점"}
                    aria-pressed={r.scores[i] === n}
                    disabled={busy}
                    onClick={() => {
                      token.current = "";
                      set({
                        ...r,
                        scores: r.scores.map((v, k) => (i === k ? n : v)),
                      });
                    }}
                  >
                    <Star
                      fill={r.scores[i] >= n ? "#ffb542" : "none"}
                      color={r.scores[i] >= n ? "#ffb542" : "var(--dim)"}
                    />
                  </button>
                ))}
                <span>{r.scores[i] || "–"} / 5</span>
              </div>
            </fieldset>
          ))}
          <label>
            자유 의견 <small>선택</small>
            <textarea
              maxLength={1500}
              disabled={busy}
              value={r.comment}
              placeholder="도움이 된 점이나 부족한 점을 알려주세요. 이름과 연락처 등 개인정보는 제외해 주세요."
              onChange={(e) => {
                token.current = "";
                set({ ...r, comment: e.target.value });
              }}
            />
          </label>
          <div className="row">
            <small>{r.scores.filter(Boolean).length} / 5개 항목 선택</small>
            <button
              className="primary"
              disabled={busy || r.scores.includes(0)}
              onClick={submit}
            >
              {busy ? "저장 중" : r.revision ? "수정 저장" : "재평가 제출"}
            </button>
          </div>
        </>
      )}
      {note && <p role="status">{note}</p>}
    </section>
  );
}
export default function Recheck() {
  const [input, enter] = useState(""),
    [code, setCode] = useState(""),
    [state, show] = useState<State>(),
    [busy, wait] = useState(false),
    [error, message] = useState("");
  const generation = useRef(0);
  useEffect(() => {
    const token = location.hash.slice(1);
    if (token) {
      history.replaceState(null, "", location.pathname);
      if (/^[a-f0-9]{32}$/.test(token)) enter(token);
    }
  }, []);
  async function load(action: string) {
    const secret = code || input.trim().toLowerCase();
    const current = ++generation.current;
    wait(true);
    message("");
    try {
      const data = await send(secret, action);
      if (current === generation.current) {
        show(data);
        setCode(secret);
        enter("");
      }
    } catch (e) {
      if (current === generation.current) message((e as Error).message);
    } finally {
      if (current === generation.current) wait(false);
    }
  }
  useEffect(() => {
    if (state?.progress && !busy && !error) {
      const h = setTimeout(() => load("open"), 2500);
      return () => clearTimeout(h);
    }
  });
  function exit() {
    generation.current++;
    show(undefined);
    enter("");
    setCode("");
    message("");
    wait(false);
    window.scrollTo(0, 0);
  }
  return (
    <div className="app">
      <header>
        <div className="bar">
          <div className="brand">
            <img src="/brand.svg" alt="" />
            Five Whys AI
          </div>
          {code && (
            <button className="outline" onClick={exit}>
              참여 종료
            </button>
          )}
        </div>
      </header>
      {error && (
        <div className="page short">
          <p role="alert">{error}</p>
          {state && (
            <button className="outline" onClick={() => load("open")}>
              다시 확인
            </button>
          )}
        </div>
      )}
      {!state ? (
        <main className="page short retest">
          <small>익명 재평가</small>
          <h1>개선된 답변을 평가해 주세요</h1>
          <p>
            지난번 질문을 다시 조사한 뒤 다섯 가지 항목을 평가합니다. 이전
            별점과 의견은 표시되지 않습니다.
          </p>
          <form
            className="panel"
            onSubmit={(e) => {
              e.preventDefault();
              load("open");
            }}
          >
            <label>
              개인 재평가 코드
              <input
                type="password"
                autoComplete="off"
                spellCheck={false}
                value={input}
                onChange={(e) => enter(e.target.value)}
                placeholder="전달받은 코드 32자리"
                maxLength={64}
              />
            </label>
            <button className="primary" disabled={busy || !input.trim()}>
              {busy ? "확인 중" : "내 질문 확인"}
              <ArrowRight size={17} />
            </button>
          </form>
          <p>
            <ShieldCheck size={17} /> 링크와 코드를 다른 사람에게 공유하지
            마세요. 재평가와 수정 이력은 서버에 저장되며 관리자만 모아 볼 수
            있습니다.
          </p>
        </main>
      ) : !state.answer ? (
        <main className="page short retest">
          <small>익명 재평가 · V16</small>
          <h1>
            {state.progress
              ? "질문을 다시 조사하고 있어요"
              : "내 질문이 맞나요?"}
          </h1>
          <section className="panel">
            <p>{state.question}</p>
            {state.progress ? (
              <div className="tip" role="status">
                <LoaderCircle className="spin" size={16} />{" "}
                {state.progress.status === "queued"
                  ? "대기 순서 " + state.progress.position + "번째"
                  : state.progress.steps.at(-1) || "조사 진행 중"}
              </div>
            ) : (
              <>
                <p>
                  본인의 질문이 아니라면 참여를 종료하고 관리자에게 알려 주세요.
                </p>
                <button
                  className="primary"
                  disabled={busy}
                  onClick={() => load("start")}
                >
                  이 질문 다시 조사
                  <ArrowRight size={16} />
                </button>
              </>
            )}
          </section>
          <p>
            서버가 처음 시작될 때 잠시 걸릴 수 있습니다. 같은 코드로 결과를 다시
            열 수 있습니다.
          </p>
        </main>
      ) : (
        <>
          <Result
            run={state.answer}
            survey
            go={exit}
            refresh={() => load("start")}
            onContinue={() => {}}
          />
          <div className="page surveyWrap">
            {state.answer.status === "failed" ? (
              <p>
                {state.launches >= 3
                  ? "재시도 한도에 도달했습니다. 관리자에게 문의해 주세요."
                  : "위의 다시 조사 버튼을 눌러 주세요."}
              </p>
            ) : (
              <Form code={code} initial={state.review} />
            )}
            <button className="muted" onClick={exit}>
              참여 종료 후 화면 비우기
            </button>
          </div>
        </>
      )}
    </div>
  );
}
