import Remove from "./Remove";
import { useState, useRef } from "react";
import {
  ArrowLeft,
  Plus,
  Check,
  FileText,
  Star,
  Sparkles,
  TriangleAlert,
  Terminal,
  Flag,
  ChevronRight,
} from "lucide-react";
import {
  api,
  Run,
  Feedback,
  dateLabel,
  statusLabel,
  failureLabel,
} from "./types";

function Review({ run, onRemoved }: { run: Run; onRemoved: () => void }) {
  const [reviewed, setReviewed] = useState(run.reviewed);
  const [notice, notify] = useState("");
  const [saved, setSaved] = useState(!!run.feedback);
  const [form, setForm] = useState<Feedback>(
    run.feedback || { rating: 0, issue: false, comment: "" },
  );
  const [error, setError] = useState(""),
    [sending, setSending] = useState(false);
  async function save() {
    setSending(true);
    try {
      const reply = await api<{ reviewed: number }>(
        "run/" + run.id + "/feedback",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(form),
        },
      );
      setReviewed(reply.reviewed);
      notify("");
      setSaved(true);
      setError("");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSending(false);
    }
  }
  return (
    <>
      <section className="panel review">
        <div className="row">
          <h2>
            {saved ? "피드백을 저장했습니다" : "조사 결과가 도움이 되었나요?"}
          </h2>
          {saved && (
            <button className="muted" onClick={() => setSaved(false)}>
              수정하기
            </button>
          )}
        </div>
        {notice && <p role="status">{notice}</p>}
        <div className="stars">
          {[1, 2, 3, 4, 5].map((i) => (
            <button
              disabled={saved}
              aria-label={i + "점"}
              aria-pressed={form.rating === i}
              key={i}
              onClick={() => setForm({ ...form, rating: i })}
            >
              <Star
                fill={i <= form.rating ? "currentColor" : "none"}
                color={i <= form.rating ? "#ffb542" : "var(--dim)"}
              />
            </button>
          ))}
        </div>
        {!saved && (
          <>
            <label className="issue">
              <input
                type="checkbox"
                checked={form.issue}
                onChange={(e) => setForm({ ...form, issue: e.target.checked })}
              />
              <Flag size={15} />
              답변 오류 신고
            </label>
            <textarea
              placeholder="의견은 관리자에게 전달됩니다. 민감한 정보는 제외해 주세요."
              maxLength={1500}
              value={form.comment}
              onChange={(e) => setForm({ ...form, comment: e.target.value })}
            />
            <div className="row">
              <small>
                {error || (!form.rating ? "별점을 선택해 주세요." : "")}
              </small>
              <button
                className="primary"
                disabled={sending || !form.rating}
                onClick={save}
              >
                피드백 제출
              </button>
            </div>
          </>
        )}
        {saved && (
          <p>
            {form.issue ? "오류 신고 접수 · " : ""}
            {form.comment}
          </p>
        )}
      </section>
      <div className="remove-actions">
        {saved && (
          <Remove
            feedback
            record={{ ...run, reviewed }}
            onDeleted={() => {
              setSaved(false);
              setReviewed(null);
              setForm({ rating: 0, issue: false, comment: "" });
              setError("");
              notify("피드백을 휴지통으로 이동했습니다.");
            }}
          />
        )}
        <Remove
          disabled={sending}
          record={{ ...run, reviewed }}
          onDeleted={onRemoved}
        />
      </div>
    </>
  );
}

export default function Result({
  run: r,
  survey = false,
  onContinue,
  go,
  refresh,
}: {
  refresh: () => void;
  onContinue: (question: string) => void;
  run: Run;
  survey?: boolean;
  go: (path: string, q?: string) => void;
}) {
  const [tab, setTab] = useState(0),
    [selected, setSelected] = useState(1);
  const [continuation, setContinuation] = useState(r.question);
  const panel = useRef<HTMLElement>(null);
  const source = r.sources[selected - 1];
  function show(n: number) {
    setSelected(n);
    setTab(0);
    requestAnimationFrame(() =>
      panel.current?.scrollIntoView({ block: "nearest", behavior: "smooth" }),
    );
  }
  return (
    <main className="page result">
      {!survey && (
        <div className="row">
          <button
            className="muted"
            onClick={() => go(r.example ? "examples" : "history")}
          >
            <ArrowLeft size={16} />
            {r.example ? "공개 실행 사례" : "조사 기록"}
          </button>
          <button className="outline" onClick={() => go("")}>
            <Plus />새 조사
          </button>
        </div>
      )}
      {!survey && (
        <small>
          {r.example
            ? "저장된 공개 사례 · 새 모델 호출 없음"
            : r.cached
              ? "저장된 답변 재사용"
              : "저장된 조사 결과 · " + (r.release || "이전 버전")}
        </small>
      )}
      <h1>{r.question}</h1>
      <p>
        {r.example
          ? "GitHub 공개 실행 사례 · " + r.title
          : r.service + " · " + r.period + " · " + dateLabel(r.created)}
        {r.duration != null && " · " + r.duration.toFixed(2) + "초"}
      </p>
      {r.cached && r.cachedAt && (
        <div className="reuse">
          <div>
            <strong>이전 조사 결과</strong>
            <p>
              {dateLabel(r.cachedAt)}에 확인한 답변과 근거입니다. 실행 기록도
              당시 조사 기준입니다.
            </p>
          </div>
          <button type="button" className="outline" onClick={refresh}>
            새로 조사
          </button>
        </div>
      )}
      {r.example && (
        <p className="sampleInfo">
          저장소에 공개된 과거 실행 기록입니다.{" "}
          {r.fixture && "오류 재현 조건이 적용된 사례입니다."}
        </p>
      )}
      <section className="panel answer">
        <div className="row">
          <h2>
            {r.status === "answered" ? <Sparkles /> : <TriangleAlert />}조사
            결과
          </h2>
          <span className={"badge " + r.status}>
            {r.partial ? "일부 확인 · 나머지 보류" : statusLabel[r.status]}
          </span>
        </div>
        <h3>{r.summary}</h3>
        {r.status === "failed" && !r.example && (
          <div className="reuse">
            <p>
              {failureLabel(r.failure)} 기존 요청과 피드백을 보존한 채 같은
              조건으로 다시 조사합니다.
            </p>
            <button className="outline" onClick={refresh}>
              다시 조사
            </button>
          </div>
        )}
        {r.points.map((p, i) => (
          <p key={i}>
            {p.text}{" "}
            {p.refs.map((n) => (
              <button
                className="ref"
                key={n}
                aria-label={"근거 " + n}
                title={r.sources[n - 1].title}
                onClick={() => show(n)}
              >
                {n}
              </button>
            ))}
          </p>
        ))}
        <div className="tip">
          <strong>다음 확인 사항</strong>
          <p>{r.advice}</p>
          {r.followUp && !r.example && (
            <details className="follow">
              <summary>이어서 조사하기</summary>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  const value = continuation.trim();
                  if (value && value !== r.question) onContinue(value);
                }}
              >
                <label htmlFor="follow-question">{r.followUp}</label>
                <textarea
                  id="follow-question"
                  maxLength={700}
                  rows={5}
                  value={continuation}
                  onChange={(e) => setContinuation(e.target.value)}
                />
                <p>
                  질문에 추가 정보를 반영해 주세요. 개인정보와 원본 식별자는 빼
                  주세요. 기존 기록은 유지되며 같은 조건으로 새 조사를
                  시작합니다.
                </p>
                <button
                  type="submit"
                  className="outline"
                  disabled={
                    !continuation.trim() || continuation.trim() === r.question
                  }
                >
                  추가 정보로 조사
                </button>
              </form>
            </details>
          )}
        </div>
        <div className="row">
          <small>
            {r.revision || r.release ? (
              <>
                {r.model} ·{" "}
                {r.cached ? "저장된 답변" : "모델 호출 " + r.modelCalls + "회"}
              </>
            ) : (
              "이전 데모 · " + r.model
            )}
          </small>
          {!survey && (
            <button className="muted" onClick={() => go("", r.question)}>
              {r.example ? "직접 조사하기" : "질문 수정"}
              <ChevronRight size={14} />
            </button>
          )}
        </div>
      </section>
      <section className="panel evidence" ref={panel}>
        <div className="tabs">
          <button
            className={tab === 0 ? "active" : ""}
            onClick={() => setTab(0)}
          >
            <FileText />
            근거 원문 {r.sources.length}
          </button>
          <button
            className={tab === 1 ? "active" : ""}
            onClick={() => setTab(1)}
          >
            <Terminal />
            실행 기록 {r.steps.length}
          </button>
        </div>
        {tab === 0 ? (
          source ? (
            <>
              <div className="sources">
                {r.sources.map((s, i) => (
                  <button
                    key={i}
                    className={selected === i + 1 ? "active" : ""}
                    onClick={() => show(i + 1)}
                  >
                    {i + 1} · {s.kind}
                  </button>
                ))}
              </div>
              <strong>{source.title}</strong>
              <p>
                {source.date} · {source.source}
              </p>
              <pre>{source.raw}</pre>
              {source.link && (
                <a
                  className="githubLink"
                  href={source.link}
                  target="_blank"
                  rel="noreferrer"
                >
                  GitHub에서 보고서 전체 읽기 ↗
                </a>
              )}
              {source.record != null && (
                <details className="rowInfo">
                  <summary>전체 레코드 보기</summary>
                  <pre>{JSON.stringify(source.record, null, 2)}</pre>
                </details>
              )}
            </>
          ) : (
            <p>질문과 일치하는 근거가 없습니다.</p>
          )
        ) : (
          r.steps.map((s, i) => (
            <details className="trace" key={i}>
              <summary className="stage done">
                <ChevronRight size={17} />
                <div>
                  {s.title}
                  <p>
                    {s.tool} · {s.detail}
                  </p>
                </div>
                {s.ms != null && (
                  <small>
                    {s.ms >= 1000
                      ? (s.ms / 1000).toFixed(2) + "초"
                      : s.ms + " ms"}
                  </small>
                )}
              </summary>
              <pre>{s.data ? JSON.stringify(s.data, null, 2) : s.detail}</pre>
            </details>
          ))
        )}
        {r.revision && (
          <footer className="origin">
            합성 데이터 ·{" "}
            <a
              className="githubLink"
              href={
                "https://github.com/sokldjs554/five-whys-agent/tree/" +
                r.revision +
                (r.example ? "/desk-demo" : "/src/fivewhys/desk")
              }
              target="_blank"
              rel="noreferrer"
            >
              Five Whys Agent · {r.revision.slice(0, 7)} ↗
            </a>
          </footer>
        )}
      </section>
      {!survey && !r.example && (
        <Review run={r} onRemoved={() => go("history")} />
      )}
    </main>
  );
}
