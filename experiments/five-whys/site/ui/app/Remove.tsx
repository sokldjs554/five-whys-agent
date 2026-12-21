import { useId, useRef, useState } from "react";
import { classification } from "./Recovery";
import { Trash2 } from "lucide-react";
import { api, dateLabel, Run } from "./types";

type Target = Pick<
  Run,
  "id" | "question" | "created" | "status" | "reviewed" | "category_key"
>;
export default function Remove({
  record,
  feedback = false,
  admin = false,
  disabled = false,
  onDeleted,
}: {
  record: Target;
  feedback?: boolean;
  admin?: boolean;
  disabled?: boolean;
  onDeleted: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [target, select] = useState<Target>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const title = useId(),
    description = useId();
  const label = feedback ? "피드백" : "조사 기록";
  async function remove() {
    if (!target || busy) return;
    setBusy(true);
    setError("");
    try {
      await api(admin ? "admin/delete" : "delete", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          id: target.id,
          created: target.created,
          reviewed: target.reviewed ?? null,
          kind: feedback ? "feedback" : "run",
          confirmed: true,
          count: 1,
          category: target.category_key,
        }),
      });
      dialog.current?.close();
      onDeleted();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <button
        type="button"
        className="remove-trigger"
        disabled={disabled || busy || !record.category_key}
        aria-haspopup="dialog"
        aria-label={label + " 삭제 · " + record.question}
        onClick={() => {
          setError("");
          select(record);
          dialog.current?.showModal();
        }}
      >
        <Trash2 size={16} />
        {label} 삭제
      </button>
      <dialog
        ref={dialog}
        className="remove-dialog"
        aria-labelledby={title}
        aria-describedby={description}
        onCancel={(e) => {
          if (busy) e.preventDefault();
        }}
      >
        <h2 id={title}>{label}을 삭제할까요?</h2>
        <div id={description}>
          {target && (
            <div className="remove-target">
              <small>
                {target.category_key && classification[target.category_key]} ·
                1건 · {admin ? "관리자 · " : ""}
                {dateLabel(target.created)}
              </small>
              <strong>{target.question}</strong>
            </div>
          )}
          <p>
            {feedback
              ? "별점, 오류 신고와 의견을 휴지통으로 이동합니다. 조사 기록과 답변은 남습니다."
              : "이 질문과 답변, 인용 근거, 실행 기록과 피드백을 휴지통으로 이동합니다. 다른 조사 기록은 남습니다."}
          </p>
          {!feedback &&
            (target?.status === "running" || target?.status === "queued") && (
              <p>진행 중인 작업의 결과도 저장되지 않습니다.</p>
            )}
          <p>삭제 전에 자동 백업하며 휴지통에서 복구할 수 있습니다.</p>
        </div>
        {error && <p role="alert">{error}</p>}
        <div className="remove-actions">
          <button
            className="outline"
            type="button"
            disabled={busy}
            onClick={() => dialog.current?.close()}
          >
            취소
          </button>
          <button
            type="button"
            disabled={busy}
            className="primary confirm-remove"
            onClick={remove}
          >
            {busy ? "삭제 중…" : "휴지통으로 이동"}
          </button>
        </div>
      </dialog>
    </>
  );
}
