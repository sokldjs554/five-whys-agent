import { useState, useEffect } from "react";
import { api, dateLabel } from "./types";
type Answer = { summary: string; points: string; advice: string };
type Old = Answer & {
  id: string;
  question: string;
  rating: number;
  comment: string;
};
type Slot = Answer & {
  slot: number;
  version: number;
  code: string;
  original: string | null;
  run: string | null;
  duplicates: number;
  status: string;
  history: {
    revision: number;
    scores: number[];
    comment: string;
    created: number;
  }[];
};
type List = { slots: Slot[]; originals: Old[] };
function Text({ a }: { a: Answer }) {
  return (
    <>
      <p>{a.summary}</p>
      {(JSON.parse(a.points || "[]") as { text: string }[]).map((p, i) => (
        <p key={i}>{p.text}</p>
      ))}
      <p>{a.advice}</p>
    </>
  );
}
function Entry({
  item,
  data,
  reload,
}: {
  item: Slot;
  data: List;
  reload: () => void;
}) {
  const [chosen, choose] = useState(item.original || ""),
    [notice, tell] = useState(""),
    [busy, setBusy] = useState(false);
  const old = data.originals.find((o) => o.id === item.original),
    latest = item.history[0];
  const delta = latest && old ? latest.scores[0] - old.rating : null;
  const selected = data.originals.find((o) => o.id === chosen);
  async function change(action: string) {
    const text =
      action === "rotate"
        ? "이전 링크와 코드는 즉시 무효가 됩니다. 새 코드를 발급할까요?"
        : chosen
          ? "이 참여자의 질문이 맞는지 직접 확인하셨나요? 연결하면 코드 소지자가 아래 질문을 볼 수 있습니다. 조사를 시작한 뒤에는 변경할 수 없습니다.\n\n" +
            selected?.question
          : "이 연결을 해제하고 이전 링크를 무효화할까요?";
    if (!confirm(text)) return;
    setBusy(true);
    try {
      await api("admin/recheck", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          action,
          slot: item.slot,
          version: item.version,
          original: chosen || null,
          confirm: true,
        }),
      });
      reload();
    } catch (e) {
      tell((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <details className="participant">
      <summary>
        참여 코드 {String(item.slot).padStart(2, "0")} ·{" "}
        {!item.original
          ? "연결 미확인"
          : !old
            ? "원본 확인 필요"
            : latest
              ? "평가 완료"
              : !item.run
                ? "연결 완료"
                : item.status === "failed"
                  ? "조사 실패"
                  : item.status === "running" || item.status === "queued"
                    ? "조사 중"
                    : "평가 대기"}{" "}
        {delta !== null && old && (
          <strong>
            {" "}
            · {old.rating} → {latest.scores[0]}점 ({delta > 0 ? "+" : ""}
            {delta})
          </strong>
        )}
      </summary>
      <div className="tip">
        <code>{item.code}</code>
        <div className="controls">
          <button
            className="outline"
            disabled={!old}
            onClick={async () => {
              try {
                await navigator.clipboard.writeText(
                  location.origin + "/recheck#" + item.code,
                );
                tell("개인 링크를 복사했습니다.");
              } catch {
                tell("아래 공통 주소와 위 코드를 따로 전달해 주세요.");
              }
            }}
          >
            개인 링크 복사
          </button>
          <button
            className="muted"
            disabled={busy}
            onClick={() => change("rotate")}
          >
            코드 재발급
          </button>
        </div>
        {notice && <p role="status">{notice}</p>}
      </div>
      {!item.run && (
        <>
          <label>
            확인한 기존 질문
            <select value={chosen} onChange={(e) => choose(e.target.value)}>
              <option value="">연결 미확인</option>
              {data.originals.map((o, i) => (
                <option
                  key={o.id}
                  value={o.id}
                  disabled={data.slots.some(
                    (s) => s.slot !== item.slot && s.original === o.id,
                  )}
                >
                  Q{i + 1} · {o.question.slice(0, 36)}
                </option>
              ))}
            </select>
          </label>
          {selected && <p>{selected.question}</p>}
          <button
            className="outline"
            disabled={busy || chosen === (item.original || "")}
            onClick={() => change("match")}
          >
            {!chosen ? "연결 해제" : "본인 확인 후 연결"}
          </button>
          {item.original && <p>연결을 바꾸면 기존 링크는 폐기됩니다.</p>}
        </>
      )}
      {item.run && old && <p>{old.question}</p>}
      {old && (
        <div className="pair">
          <section>
            <h3>기존 · {old.rating}점</h3>
            <Text a={old} />
            <p>의견 · {old.comment || "없음"}</p>
          </section>
          <section>
            <h3>재평가 · {latest ? latest.scores[0] + "점" : "미제출"}</h3>
            {item.summary && <Text a={item} />}
            <p>의견 · {latest?.comment || "없음"}</p>
          </section>
        </div>
      )}
      <p>
        동일 제출 {item.duplicates}건 · 수정{" "}
        {Math.max(0, item.history.length - 1)}회
      </p>
      {latest && (
        <p>
          점수 순서 · 전체 만족도 / 정확성 / 근거 관련성 / 이해도 / 추가 안내
        </p>
      )}
      {item.history.map((h) => (
        <p key={h.revision}>
          {dateLabel(h.created)} ·{" "}
          {h.revision === 1 ? "최초" : "수정 " + (h.revision - 1)} ·{" "}
          {h.scores.join(" / ")} · {h.comment || "의견 없음"}
        </p>
      ))}
    </details>
  );
}
export default function RecheckAdmin() {
  const [data, set] = useState<List>(),
    [err, fail] = useState(""),
    [open, toggle] = useState(false);
  const load = () =>
    api<List>("admin/recheck")
      .then((x) => {
        set(x);
        fail("");
      })
      .catch((e) => fail(e.message));
  useEffect(() => {
    if (!open) return;
    load();
    const t = setInterval(load, 30000);
    return () => clearInterval(t);
  }, [open]);
  const pairs = (data?.slots || []).flatMap((s) => {
    const o = data?.originals.find((o) => o.id === s.original);
    return o && s.history.length ? [[o.rating, s.history[0].scores[0]]] : [];
  });
  const avg = (i: number) =>
    pairs.length
      ? (pairs.reduce((a, p) => a + p[i], 0) / pairs.length).toFixed(2) + "점"
      : "—";
  return (
    <details
      className="panel trials surveyAdmin"
      onToggle={(e) => toggle(e.currentTarget.open)}
    >
      <summary>기존 참여자 재평가 · 코드 및 결과</summary>
      <p>
        방문 ID로 배정하지 않습니다. 직접 확인한 질문만 연결하고 각 개인 링크는
        해당 참여자에게만 전달해 주세요. 공통 주소는 /recheck 입니다.
      </p>
      <button className="outline" onClick={load}>
        새로고침
      </button>
      {err && <p role="alert">{err}</p>}
      {data && (
        <>
          <p>
            연결 {data.slots.filter((s) => s.original).length} /{" "}
            {data.slots.length} · 조사 시작{" "}
            {data.slots.filter((s) => s.run).length} · 제출{" "}
            {data.slots.filter((s) => s.history.length).length}
          </p>
          <div className="tip">
            <strong>
              동일 질문 {pairs.length}쌍 · 기존 {avg(0)} → 재평가 {avg(1)}
            </strong>
            <p>
              상승 {pairs.filter(([a, b]) => b > a).length} · 유지{" "}
              {pairs.filter(([a, b]) => b === a).length} · 하락{" "}
              {pairs.filter(([a, b]) => b < a).length}
            </p>
          </div>
          <p>
            연결된 원본과 최신 제출이 모두 있는 쌍만 비교합니다. 이 영역은 일반
            통계의 기간·분류 필터와 별도로 집계됩니다.
          </p>
          {data.slots.map((s) => (
            <Entry
              key={s.slot + "-" + s.version}
              item={s}
              data={data}
              reload={load}
            />
          ))}
        </>
      )}
    </details>
  );
}
