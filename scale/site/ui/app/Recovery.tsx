import { useEffect, useState, useRef } from "react";
import { ArchiveRestore, ChevronDown, Download, Trash2 } from "lucide-react";
import { api, dateLabel } from "./types";

export const classification = {
  real: "실제 참여자",
  ops: "운영 점검",
  dev: "개발자 테스트",
  load: "부하 테스트", auto:"자동화",concurrent:"동시 접속 실험",
};
type Category = keyof typeof classification;
type Item = {
  entry: string;
  kind: "run" | "feedback";
  category: Category;
  removed: number;
  created: number;
  question: string;
  rating: number | null;
  actor: "admin" | "self";
};
type Plan = {
  n: number;
  ratings: number;
  category: Category;
  token: string;
  phrase: string;
  active: number;
};
function post<T>(url: string, data: object) {
  return api<T>(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}

export function Recovery({
  scope,
  refresh,
  onChange,
}: {
  scope?: string;
  refresh: number;
  onChange: () => void;
}) {
  const [opened, setOpen] = useState(false),
    [offset, page] = useState(0),
    [items, show] = useState<Item[]>([]),
    [more, setMore] = useState(false);
  const [busy, start] = useState(false),
    [notice, say] = useState(""),
    [selected, choose] = useState<Item>();
  const modal = useRef<HTMLDialogElement>(null);
  const base = scope ? "admin/" : "";
  useEffect(() => {
    if (!opened) return;
    let valid = true;
    start(true);
    api<{ items: Item[]; more: boolean }>(
      base + "bin?scope=" + (scope || "all") + "&offset=" + offset,
    )
      .then((x) => {
        if (!valid) return;
        if (!x.items.length && offset > 0) {
          page(0);
          return;
        }
        show(x.items);
        setMore(x.more);
      })
      .catch(() => {
        if (valid) {
          show([]);
          say("휴지통을 불러오지 못했습니다. 다시 열어 주세요.");
        }
      })
      .finally(() => {
        if (valid) start(false);
      });
    return () => {
      valid = false;
    };
  }, [base, scope, offset, refresh, opened]);
  async function restore() {
    if (!selected || busy) return;
    start(true);
    try {
      await post(base + "restore", { entry: selected.entry, confirmed: true });
      say(
        selected.kind === "run"
          ? "조사 기록을 복구했습니다."
          : "피드백을 복구했습니다.",
      );
      show((prev) => prev.filter((x) => x.entry !== selected.entry));
      onChange();
    } catch (e) {
      say((e as Error).message);
    } finally {
      start(false);
      modal.current?.close();
    }
  }
  return (
    <section className="recycle">
      <div className="recycle-bar">
        <button
          aria-expanded={opened}
          onClick={() => {
            setOpen(!opened);
            say("");
          }}
        >
          <ArchiveRestore size={18} />
          휴지통
          {scope && scope in classification
            ? " · " + classification[scope as Category]
            : ""}
          <ChevronDown size={16} />
        </button>
        {scope && (
          <a href="/api/admin/baseline" download>
            <Download size={16} />
            V10 백업 다운로드
          </a>
        )}
      </div>
      {opened && (
        <div className="bin-list">
          <p>
            {scope
              ? "삭제 전 백업에서 복구합니다. 새로 제출된 피드백은 덮어쓰지 않습니다."
              : "이 브라우저에서 직접 삭제한 기록과 피드백을 복구할 수 있습니다."}
          </p>
          {scope && (
            <small>
              V10 백업에는 전환 시점의 모든 운영 데이터가 들어 있습니다. 외부에
              공유하지 마세요.
            </small>
          )}
          {notice && <p role="status">{notice}</p>}
          {!items.length && (
            <p>{busy ? "불러오는 중…" : "휴지통이 비어 있습니다."}</p>
          )}
          {items.map((x) => (
            <div className="bin-item" key={x.entry}>
              <div>
                <small>
                  {classification[x.category]} ·{" "}
                  {x.kind === "run" ? "조사 기록" : "피드백"} ·{" "}
                  {dateLabel(x.removed)} 삭제{" "}
                  {x.actor === "admin" ? "· 관리자" : ""}
                </small>
                <strong>{x.question}</strong>
                {x.rating != null && <small>별점 {x.rating}점</small>}
              </div>
              <button
                className="outline"
                disabled={busy}
                onClick={() => {
                  choose(x);
                  modal.current?.showModal();
                }}
              >
                복구
              </button>
            </div>
          ))}
          {(offset > 0 || more) && (
            <div className="row">
              <button
                disabled={!offset || busy}
                onClick={() => page(offset - 10)}
              >
                이전
              </button>
              <span>{1 + offset / 10} 페이지</span>
              <button
                disabled={!more || busy}
                onClick={() => page(offset + 10)}
              >
                다음
              </button>
            </div>
          )}
        </div>
      )}
      <dialog
        className="remove-dialog"
        ref={modal}
        aria-label="복구 확인"
        onCancel={(e) => {
          if (busy) e.preventDefault();
        }}
      >
        <h2>
          {selected?.kind === "feedback" ? "피드백" : "조사 기록"}을 복구할까요?
        </h2>
        {selected && (
          <div className="remove-target">
            <small>
              {classification[selected.category]} · 1건 ·{" "}
              {dateLabel(selected.created)}
            </small>
            <strong>{selected.question}</strong>
          </div>
        )}
        <p>
          원래 분류의 통계에 다시 반영됩니다. 피드백을 따로 삭제했다면 조사
          기록을 먼저 복구해 주세요.
        </p>
        <div className="remove-actions">
          <button
            className="outline"
            disabled={busy}
            onClick={() => modal.current?.close()}
          >
            취소
          </button>
          <button className="primary" disabled={busy} onClick={restore}>
            복구하기
          </button>
        </div>
      </dialog>
    </section>
  );
}

export function BulkRemove({
  scope,
  onChange,
}: {
  scope: string;
  onChange: () => void;
}) {
  const [plan, set] = useState<Plan>(),
    [typed, type] = useState(""),
    [busy, loading] = useState(false),
    [error, say] = useState("");
  const modal = useRef<HTMLDialogElement>(null);
  if (!Object.hasOwn(classification, scope)) return null;
  async function preview() {
    loading(true);
    say("");
    type("");
    set(undefined);
    modal.current?.showModal();
    try {
      set(
        await post<Plan>("admin/group", { action: "preview", category: scope }),
      );
    } catch (e) {
      say((e as Error).message);
    } finally {
      loading(false);
    }
  }
  async function submit() {
    if (!plan || busy || typed !== plan.phrase) return;
    loading(true);
    try {
      await post("admin/group", {
        category: plan.category,
        action: "trash",
        count: plan.n,
        token: plan.token,
        confirmed: true,
        phrase: typed,
      });
      modal.current?.close();
      onChange();
    } catch (e) {
      say((e as Error).message);
      set(undefined);
    } finally {
      loading(false);
    }
  }
  return (
    <>
      <button className="remove-trigger" onClick={preview} disabled={busy}>
        <Trash2 size={16} />
        {classification[scope as Category]} 전체 삭제
      </button>
      <dialog
        className="remove-dialog"
        ref={modal}
        aria-label="분류별 전체 삭제"
        onCancel={(e) => {
          if (busy) e.preventDefault();
        }}
      >
        <h2>분류 전체를 휴지통으로 이동</h2>
        {error && <p role="alert">{error}</p>}
        {busy && !plan && <p>대상을 확인하고 있습니다.</p>}
        {plan && (
          <>
            <div className="remove-target">
              <strong>
                {classification[plan.category]} · 조사 {plan.n}건
              </strong>
              피드백 {plan.ratings}건 포함 · 전체 기간
            </div>
            {plan.active || plan.n > 500 || !plan.n ? (
              <p>
                {plan.active
                  ? "진행 중인 조사가 끝나면 다시 시도해 주세요."
                  : plan.n > 500
                    ? "한 번에 500건까지만 이동할 수 있습니다."
                    : "삭제할 기록이 없습니다."}
              </p>
            ) : (
              <>
                <p>
                  이 분류의 모든 기록을 자동 백업 후 휴지통으로 이동합니다. 다른
                  분류는 유지됩니다.
                </p>
                <label className="confirm-label">
                  확인을 위해 <strong>{plan.phrase}</strong>를 입력하세요.
                  <input
                    value={typed}
                    onChange={(e) => type(e.target.value)}
                    placeholder={plan.phrase}
                    autoComplete="off"
                  />
                </label>
              </>
            )}
          </>
        )}
        <div className="remove-actions">
          <button
            className="outline"
            disabled={busy}
            onClick={() => modal.current?.close()}
          >
            취소
          </button>
          <button
            className="primary confirm-remove"
            onClick={submit}
            disabled={
              !plan ||
              busy ||
              typed !== plan.phrase ||
              !!plan.active ||
              plan.n > 500 ||
              !plan.n
            }
          >
            휴지통으로 이동
          </button>
        </div>
      </dialog>
    </>
  );
}
