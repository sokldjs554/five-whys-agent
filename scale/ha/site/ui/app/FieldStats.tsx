import { useState, useEffect } from "react";
import {
  Users,
  Copy,
  Activity,
  ChartNoAxesCombined,
  ArrowUpRight,
} from "lucide-react";
import { api } from "./types";

const cohorts = {
  study: "외부 평가",
  concurrent: "동시 접속 실험",
  direct: "일반 유입",
  auto: "자동화",
  ops: "운영 점검",
  dev: "개발 테스트",
  load: "부하 테스트",
  recheck: "재평가",
};
type C = keyof typeof cohorts;
type Metrics = {
  retries: number;
  success: number;
  measured: number;
  mature: number;
  unseen: number;
  peakBrowsers: number | null;
  recentIn: number;
  recentOut: number;
  cohort: C;
  days: number;
  t: number;
  start: number;
  joined: number;
  current: number;
  dau: number;
  wau: number;
  fresh: number;
  returningToday: number;
  n: number;
  browsers: number;
  done: number;
  failed: number;
  limited: number;
  http5: number;
  maxTps: number;
  maxRps: number;
  calls: number;
  hits: number;
  eligible: number;
  peak: number;
  score: number | null;
  ratings: number;
  reports: number;
  answered: number;
  partial: number;
  held: number;
  p50: number | null;
  p95: number | null;
  p99: number | null;
  hours: { label: string; n: number }[];
  daily: {
    label: string;
    n: number;
    score: number | null;
    votes: number;
    reports: number;
  }[];
  active: { day: string; n: number }[];
  people: { code: string; n: number; votes: number; score: number | null }[];
  heartbeat: { seen: number; since: number } | null;
  minutes: number;
  observed: number;
  events: { occurred: number; event: string; previous: number | null }[];
  failures: { reason: string; n: number; last: number }[];
};
const pct = (v: number, n: number) =>
  n ? ((100 * v) / n).toFixed(1) + "%" : "—";
const sec = (x: number | null) => (x == null ? "—" : x.toFixed(2) + "초");
const stamp = (s: number) =>
  new Date(s * 1000).toLocaleString("ko-KR", { timeZone: "Asia/Seoul" });
const rating = (x: number | null) => (x == null ? "—" : x.toFixed(2) + " / 5");
export default function FieldStats({ refresh }: { refresh: number }) {
  const [cohort, select] = useState<C>("study"),
    [days, range] = useState(7),
    [data, show] = useState<Metrics>(),
    [err, error] = useState(""),
    [msg, say] = useState("");
  useEffect(() => {
    let live = true;
    async function update() {
      try {
        const x = await api<Metrics>(
          "admin/field?cohort=" + cohort + "&days=" + days,
        );
        if (live) {
          show(x);
          error("");
        }
      } catch {
        if (live)
          error("현장 지표를 읽을 수 없습니다. 다시 새로고침해 주세요.");
      }
    }
    update();
    const timer = setInterval(update, 60000);
    return () => {
      live = false;
      clearInterval(timer);
    };
  }, [cohort, days, refresh]);
  const d = data?.cohort === cohort && data.days === days ? data : null;
  const a = d ? d.n + d.limited + d.http5 : 0;
  const count = Array.from(
    { length: 24 },
    (_, i) => d?.hours.find((h) => +h.label === i)?.n || 0,
  );
  const max = Math.max(...count, 1);
  const link = (group: boolean) => "/participate" + (group ? "?group=1" : "");
  async function copy(group: boolean) {
    const url = new URL(link(group), location.origin).href;
    try {
      await navigator.clipboard.writeText(url);
      say((group ? "동시 실험" : "외부 평가") + " 링크를 복사했습니다.");
    } catch {
      say(url);
    }
  }
  return (
    <section className="panel fieldPanel">
      <div className="fhead">
        <h2>
          <ChartNoAxesCombined /> 외부 트래픽 관측
        </h2>
        <div>
          <select
            aria-label="관측 출처"
            value={cohort}
            onChange={(e) => select(e.target.value as C)}
          >
            {Object.entries(cohorts).map(([k, v]) => (
              <option value={k} key={k}>
                {v}
              </option>
            ))}
          </select>
          <select
            aria-label="관측 기간"
            value={days}
            onChange={(e) => range(+e.target.value)}
          >
            {[1, 7, 30].map((n) => (
              <option key={n} value={n}>
                {n === 1 ? "오늘" : n + "일"}
              </option>
            ))}
          </select>
        </div>
      </div>
      <p>
        이 패널은 위 필터와 독립적으로 집계합니다. V19 이후 · 한국 시간 · 1분
        갱신
      </p>
      <div className="fieldLinks">
        {[false, true].map((g) => (
          <div key={String(g)}>
            <a target="_blank" rel="noreferrer" href={link(g)}>
              {g ? "동시 실험 안내" : "평가 참여 안내"}{" "}
              <ArrowUpRight size={14} />
            </a>
            <button
              onClick={() => copy(g)}
              aria-label={g ? "동시 실험 링크 복사" : "평가 링크 복사"}
            >
              <Copy size={14} /> 링크 복사
            </button>
          </div>
        ))}
      </div>
      {msg && <p role="status">{msg}</p>}
      {err ? (
        <p role="alert">{err}</p>
      ) : !d ? (
        <p>기록을 불러오는 중입니다.</p>
      ) : (
        <>
          <div className="fscores">
            {[
              [
                "오늘 / 7일 활성 ID",
                ["study", "concurrent", "direct"].includes(cohort)
                  ? d.dau + " / " + d.wau
                  : "—",
                "오늘 신규 " + d.fresh + " · 재방문 " + d.returningToday,
              ],
              [
                "질문한 브라우저",
                d.browsers + "개",
                ["study", "concurrent"].includes(cohort)
                  ? "기간 내 신규 코드 " + d.joined + "개"
                  : "익명 방문 ID 기준",
              ],
              ["접수한 질문", d.n + "건", "최대 동시 실행 " + d.peak + "건"],
              [
                "응답 p95",
                sec(d.p95),
                "p50 " + sec(d.p50) + " · p99 " + sec(d.p99),
              ],
            ].map(([label, value, desc]) => (
              <div key={label}>
                <span>{label}</span>
                <strong>{value}</strong>
                <small>{desc}</small>
              </div>
            ))}
          </div>
          <details>
            <summary>
              <Activity size={17} /> 조사 완료와 재방문
            </summary>
            <div className="breakdown">
              <p>
                오늘 신규 / 재방문{" "}
                <strong>
                  {pct(d.fresh, d.dau)} / {pct(d.returningToday, d.dau)}
                </strong>
              </p>
              <p>
                분당 활동 브라우저 최대 <strong>{d.peakBrowsers ?? "—"}</strong>
              </p>
              <p>
                정상 완료{" "}
                <strong>
                  {d.success} / {d.measured} · {pct(d.success, d.measured)}
                </strong>
              </p>
              <p>
                재시도 포함{" "}
                <strong>
                  {d.retries}건 · {pct(d.retries, d.measured)}
                </strong>
              </p>
              <p>
                10분 이내 열람 미확인{" "}
                <strong>
                  {d.unseen} / {d.mature} · {pct(d.unseen, d.mature)}
                </strong>
              </p>
            </div>
            <p>
              신규·재방문은 V19부터 브라우저 ID 기준입니다. 나머지는 V20 접수
              건입니다. 분당 활동은 질문 제출 또는 첫 결과 열람이 같은 분에
              관측된 ID 수입니다. 실시간 연결 수와 다릅니다. 재시도는 접수된
              요청의 자동 재전송 또는 워커 재처리입니다. 10분 이내 열람 신호가
              없으면 이탈 가능성이 있으나 앱 종료나 통신 오류도 포함됩니다.
            </p>
          </details>
          {!d.n && (
            <p className="fieldzero">
              이 기간에 접수된 {cohorts[cohort]} 질문이 없습니다. 측정값이 없는
              비율은 — 로 표시합니다.
            </p>
          )}
          <div className="fgrid">
            <div>
              <h3>
                시간대별 요청 <small>최대 {Math.max(...count)}건</small>
              </h3>
              <div className="fhours">
                {count.map((x, i) => (
                  <span
                    key={i}
                    title={i + "시 " + x + "건"}
                    aria-label={i + "시 " + x + "건"}
                    style={{
                      height: x ? (x / max) * 100 + "%" : 2,
                      opacity: x ? 1 : 0.24,
                    }}
                  />
                ))}
              </div>
              <div className="fticks">
                {["00", "06", "12", "18", "23"].map((x) => (
                  <small key={x}>{x}</small>
                ))}
              </div>
              <p>
                최근 60초 접수 {(d.recentIn / 60).toFixed(3)} RPS · 정상 완료{" "}
                {(d.recentOut / 60).toFixed(3)} TPS
              </p>
              <p>
                최대 접수 시도 {d.maxRps || 0} RPS · 최대 정상 완료{" "}
                {d.maxTps || 0} TPS
              </p>
              <p>
                HTTP 429 {d.limited}건 ({pct(d.limited, a)}) · 5xx {d.http5}건 (
                {pct(d.http5, a)})
              </p>
            </div>
            <div>
              {[
                ["답변 완료", d.answered + "건 · " + pct(d.answered, d.done)],
                ["부분 답변", d.partial + "건 · " + pct(d.partial, d.done)],
                ["판단 보류", d.held + "건 · " + pct(d.held, d.done)],
                ["실행 실패", d.failed + "건 · " + pct(d.failed, d.done)],
                [
                  "Qwen 호출 / 캐시 적중",
                  d.calls + "회 / " + pct(d.hits, d.eligible),
                ],
                ["전체 만족도", rating(d.score) + " · " + d.ratings + "건"],
                ["오류 신고", d.reports + "건"],
              ].map(([name, v]) => (
                <div className="fmetric" key={name}>
                  <span>{name}</span>
                  <b>{v}</b>
                </div>
              ))}
            </div>
          </div>
          <details>
            <summary>
              <Users size={17} /> 일별 평가와 참여 코드 집계
            </summary>
            {d.daily.length || d.active.length ? (
              <div className="fscroll">
                <table>
                  <thead>
                    <tr>
                      {[
                        "한국 날짜",
                        "활성 ID",
                        "접수",
                        "별점 수",
                        "평균",
                        "신고",
                      ].map((v) => (
                        <th key={v}>{v}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {[
                      ...new Set([
                        ...d.daily.map((r) => r.label),
                        ...d.active.map((r) => r.day),
                      ]),
                    ]
                      .sort()
                      .reverse()
                      .map((day) => {
                        const r = d.daily.find((y) => y.label === day);
                        return (
                          <tr key={day}>
                            <td>{day}</td>
                            <td>
                              {d.active.find((y) => y.day === day)?.n ?? "—"}
                            </td>
                            <td>{r?.n || 0}</td>
                            <td>{r?.votes || 0}</td>
                            <td>{rating(r?.score ?? null)}</td>
                            <td>{r?.reports || 0}</td>
                          </tr>
                        );
                      })}
                  </tbody>
                </table>
              </div>
            ) : (
              <p>집계된 일별 기록이 없습니다.</p>
            )}
            {d.people.length > 0 && (
              <>
                <p>
                  최근 질문이 있는 코드 최대 100개 · 본인 인증 수단으로 사용할
                  수 없습니다.
                </p>
                {d.people.map((x) => (
                  <div className="fmetric" key={x.code}>
                    <code>{x.code}</code>
                    <span>
                      {x.n}건 · 별점 {x.votes}건 · {rating(x.score)}
                    </span>
                  </div>
                ))}
              </>
            )}
            <p>
              활성 ID는 해당 경로에서 관측한 쿠키 기준입니다. 재방문은 이전
              날짜에도 방문한 브라우저입니다. 일별 별점은 질문 접수일 기준 최신
              평가입니다. 같은 사람이 브라우저를 바꾸면 새 ID로 집계될 수
              있습니다.
            </p>
          </details>
          <details>
            <summary>
              <Activity size={17} /> 가용성 및 장애 이력
            </summary>
            <p>
              이 경로의 유효 접수 성공률 {pct(d.n, a)} · 429 포함 · 워커 신호가
              관측된 분 {d.observed}/{d.minutes} ({pct(d.observed, d.minutes)})
            </p>
            <p>
              전체 워커 마지막 응답{" "}
              {d.heartbeat ? stamp(d.heartbeat.seen) : "기록 없음"} · 무료
              서버의 유휴 시간도 신호가 없을 수 있습니다. 관측 시작 이후 신호
              비율이며 사이트 전체 가동률은 알 수 없습니다.
            </p>
            {d.failures.map((x) => (
              <p key={x.reason}>
                {x.reason} · {x.n}건 · {stamp(x.last)}
              </p>
            ))}
            {d.events.map((e, i) => (
              <p key={i}>
                {stamp(e.occurred)} · {e.event}
                {e.previous
                  ? " · 이전 신호와 " + sec(e.occurred - e.previous) + " 차이"
                  : ""}
              </p>
            ))}
          </details>
          <p className="fnotes">
            외부 평가는 동의한 브라우저만 포함합니다. 동시 실험은 별도 링크에서
            집계하며 실제 동시 실행 수는 처리 시각의 겹침으로 계산합니다.
            자동화는 알려진 클라이언트와 명시된 표식 기준입니다. 재평가는 기존
            평가 패널에서 전체 이력을 확인하세요.
          </p>
        </>
      )}
    </section>
  );
}
