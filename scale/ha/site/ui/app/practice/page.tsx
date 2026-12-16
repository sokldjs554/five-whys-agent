"use client";
import { useEffect, useState } from "react";
import { ArrowRight, Check, FileSearch, Layers3 } from "lucide-react";

const cases = [
  {
    level: "기초",
    title: "주문 응답이 끊긴 오후",
    source: "qwen-after-reply-0",
    brief:
      "주문을 접수한 게이트웨이가 504를 반환합니다. 가장 먼저 확인할 변경과 그 이유를 적어 보세요.",
    clues: [
      ["13:20", "주문 서비스 v2.4.0 배포"],
      ["14:06", "상류 서버의 응답을 기다리다가 시간 초과"],
    ],
    finding:
      "v2.4.0의 주문 조회에 customer_ref 조건이 추가됐습니다. 과거에는 인덱스 없는 조건으로 조회가 느려져 DB 연결이 고갈됐습니다. 이번에도 같은 현상이 있었는지 확인해야 합니다.",
    checks: [
      "504를 증상으로 구분했다",
      "배포 전후 실행 계획과 연결 대기 시간을 확인한다",
    ],
    extra:
      "느린 쿼리와 풀 대기 시간을 같은 구간에서 대조하세요. 실행 계획을 보면 인덱스 사용 여부를 확인할 수 있습니다.",
    ref: [
      "PostgreSQL 실행 계획 읽기",
      "https://www.postgresql.org/docs/current/using-explain.html",
    ],
  },
  {
    level: "중급",
    title: "같은 DB 부하, 다른 시작점",
    source: "claude-hold-03",
    brief:
      "두 장애에서 모두 DB가 느려졌습니다. 어떤 관측값으로 원인과 결과의 순서를 구별할 수 있을까요?",
    clues: [
      ["보고서 A", "배포 후 개별 쿼리의 연결 점유 시간이 증가"],
      ["보고서 B", "캐시 만료 시점에 원본 조회가 집중"],
    ],
    finding:
      "A에서는 풀스캔으로 한 요청이 연결을 오래 점유했습니다. B에서는 같은 데이터를 다시 읽으려는 요청이 몰렸습니다. 둘 다 DB에 부담을 줬지만 한 건의 처리 시간과 동시 조회 수가 각각 첫 단서입니다.",
    checks: [
      "두 보고서의 공통점과 최초 원인을 구분했다",
      "쿼리 소요 시간과 캐시 미스 직후의 동시 요청 수를 비교한다",
    ],
    extra:
      "동일 키에 대한 중복 조회를 하나로 합치는 방법을 확인해 보세요. 쿼리 자체가 느릴 때에도 같은 처방이 유효할지 생각해 보세요.",
    ref: [
      "Go singleflight의 중복 호출 제어",
      "https://pkg.go.dev/golang.org/x/sync/singleflight",
    ],
  },
  {
    level: "심화",
    title: "배포 후보가 두 개라면",
    source: "hold-05",
    brief:
      "주문 API 장애 직전에 두 건의 변경이 겹쳤습니다. 롤백을 권하기 전에 무엇을 확인해야 할까요?",
    clues: [
      ["변경 이력", "같은 시간대에 원인 후보가 둘 이상 존재"],
      ["조사 기록", "오류가 발생한 인스턴스의 배포 버전 미확인"],
    ],
    finding:
      "시간상 가깝다는 이유만으로 한 배포를 선택할 수 없습니다. 저장된 조사도 기록 충돌로 판단을 보류했습니다. 실패 요청을 배포 버전별로 묶고 변경이 없던 인스턴스와 오류율을 대조하세요.",
    checks: [
      "판단 보류 사유를 구체적으로 밝혔다",
      "두 후보를 가려낼 추가 증거를 제안했다",
    ],
    extra:
      "추적 데이터에 서비스 이름과 버전을 함께 남기면 같은 시간에 동작한 여러 배포를 구분하는 데 도움이 됩니다.",
    ref: [
      "OpenTelemetry 서비스 속성",
      "https://opentelemetry.io/docs/specs/semconv/resource/service/",
    ],
  },
];
const key = "fw-practice-v20";
export default function Practice() {
  const [index, pick] = useState(0),
    [notes, setNotes] = useState(["", "", ""]),
    [opened, reveal] = useState(false),
    [checked, tick] = useState<boolean[]>([false, false]),
    [completed, save] = useState<number[]>([]);
  const scenario = cases[index];
  useEffect(() => {
    try {
      const ids: unknown = JSON.parse(localStorage.getItem(key) || "[]");
      if (Array.isArray(ids))
        save(cases.map((_, i) => i).filter((i) => ids.includes(i)));
    } catch {}
  }, []);
  function choose(i: number) {
    pick(i);
    reveal(false);
    tick([false, false]);
    window.scrollTo(0, 0);
  }
  function finish() {
    const ids = Array.from(new Set([...completed, index]));
    save(ids);
    try {
      localStorage.setItem(key, JSON.stringify(ids));
    } catch {}
    choose(
      cases.findIndex((_, i) => !ids.includes(i)) < 0
        ? (index + 1) % cases.length
        : cases.findIndex((_, i) => !ids.includes(i)),
    );
  }
  return (
    <div className="app study practice">
      <main>
        <div className="topLine">
          <a href="/" className="studylogo">
            <span>5</span> Five Whys AI
          </a>
          <a href="/participate">익명 평가 참여 →</a>
        </div>
        <div className="labIntro">
          <p className="tag">
            <Layers3 size={17} /> 장애 조사 실습 · 합성 사례
          </p>
          <h1>먼저 가설을 세워 보세요</h1>
          <p>
            단서를 읽고 내 가설을 저장된 조사 결과와 대조합니다. 실시간 모델
            호출 없이 바로 시작할 수 있어요.
          </p>
        </div>
        <div className="levels" role="group" aria-label="실습 난이도">
          {cases.map((c, i) => (
            <button
              key={c.level}
              aria-pressed={index === i}
              onClick={() => choose(i)}
            >
              {completed.includes(i) ? (
                <Check size={16} />
              ) : (
                <small>0{i + 1}</small>
              )}
              {c.level}
            </button>
          ))}
        </div>
        <section>
          <p className="tag">
            <FileSearch size={17} /> 사례 0{index + 1} / 03{" "}
            <span>완료 {completed.length}건</span>
          </p>
          <h2>{scenario.title}</h2>
          <p>{scenario.brief}</p>
          <ol>
            {scenario.clues.map(([at, msg]) => (
              <li key={at}>
                <b>{at}</b>
                {msg}
              </li>
            ))}
          </ol>
          <label htmlFor="hypothesis">내 가설과 확인할 근거</label>
          <textarea
            id="hypothesis"
            maxLength={700}
            rows={3}
            placeholder="가능성이 큰 원인과 이를 확인할 방법을 적어 보세요."
            value={notes[index]}
            onChange={(e) => {
              setNotes(notes.map((n, i) => (i === index ? e.target.value : n)));
              reveal(false);
              tick([false, false]);
            }}
          />
          <small>
            가설은 이 화면에만 남고, 완료한 사례 번호만 이 브라우저에
            저장됩니다.
          </small>
          {!opened ? (
            <button
              className="studygo"
              disabled={!notes[index].trim()}
              onClick={() => reveal(true)}
            >
              조사 결과와 대조하기 <ArrowRight size={18} />
            </button>
          ) : (
            <div className="compare" aria-live="polite">
              <h3>저장된 조사 해설</h3>
              <p>{scenario.finding}</p>
              <a
                href={"/#examples/" + scenario.source}
                target="_blank"
                rel="noreferrer"
              >
                저장된 원본과 실행 기록 열기 ↗
              </a>
              <h3>내 가설을 직접 점검해 보세요</h3>
              {scenario.checks.map((q, i) => (
                <label key={q}>
                  <input
                    type="checkbox"
                    checked={checked[i]}
                    onChange={() =>
                      tick(checked.map((v, j) => (i === j ? !v : v)))
                    }
                  />
                  {q}
                </label>
              ))}
              <aside>
                <b>한 걸음 더</b>
                <p>{scenario.extra}</p>
                <a href={scenario.ref[1]} target="_blank" rel="noreferrer">
                  {scenario.ref[0]} ↗
                </a>
              </aside>
              <button className="studygo" onClick={finish}>
                실습 완료하고 다음 사례 보기 <ArrowRight size={18} />
              </button>
            </div>
          )}
        </section>
        <a href="/" className="endstudy">
          직접 질문하고 실시간으로 조사하기 →
        </a>
      </main>
    </div>
  );
}
