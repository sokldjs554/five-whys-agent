export type Evidence = {
  key: string;
  title: string;
  kind: string;
  date: string;
  source: string;
  raw: string;
  link?: string;
  record?: unknown;
};
export type Step = {
  title: string;
  tool: string;
  detail: string;
  ms: number | null;
  data?: unknown;
};
export type Feedback = { rating: number; issue: boolean; comment: string };
export type Run = {
  id: string;
  question: string;
  service: string;
  period: string;
  created: number;
  status: "running" | "queued" | "answered" | "held" | "failed";
  summary: string;
  points: { text: string; refs: number[] }[];
  sources: Evidence[];
  steps: Step[];
  duration: number;
  advice: string;
  partial?: boolean;
  followUp?: string;
  feedback?: Feedback;
  reviewed?: number | null;
  category_key?: "real" | "ops" | "dev" | "load" | "auto" | "concurrent";
  model: string;
  revision?: string;
  modelCalls?: number;
  workerRecent?: boolean;
  position?: number;
  eta?: number | null;
  attempt?: number;
  failure?: string;
  release?: string;
  cached?: boolean;
  cachedAt?: number;
  example?: boolean;
  title?: string;
  fixture?: string;
  mode?: string;
};
export const services = ["주문 서비스", "API 게이트웨이", "전체 서비스"];
export const periods = [
  "전체 기간",
  "최근 15분",
  "최근 30분",
  "최근 1시간",
  "최근 24시간",
  "최근 7일",
  "최근 30일",
];
export const statusLabel = {
  queued: "조사 대기",
  running: "조사 중",
  answered: "조사 완료",
  held: "판단 보류",
  failed: "조사 실패",
};
export const api = async <T>(url: string, opts?: RequestInit): Promise<T> => {
  const res = await fetch("/api/" + url, { cache: "no-store", ...opts });
  if (res.status === 409)
    throw Error(
      "기록이 변경되었거나 이미 복구됐습니다. 목록을 갱신하고 기존 피드백을 확인해 주세요.",
    );
  if (res.status === 404)
    throw Object.assign(
      new Error(
        "기록이 없거나 변경되었습니다. 새로고침 후 다시 확인해 주세요.",
      ),
      { status: 404 },
    );
  if (!res.ok)
    throw Error(
      res.status === 429
        ? "요청이 많습니다. 잠시 후 다시 시도해 주세요."
        : res.status === 401
          ? "관리자 계정으로 로그인해 주세요."
          : "요청에 실패했습니다. 다시 시도해 주세요.",
    );
  return res.json();
};
export function dateLabel(t: number) {
  return new Date(t * 1000).toLocaleString("ko-KR", {
    month: "long",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}
export const failureLabel = (code?: string | null) =>
  ({
    queue_timeout: "대기 중 서버에 연결되지 않아 조사 기한이 지났습니다.",
    worker_timeout: "워커가 작업 기한 안에 결과를 보내지 못했습니다.",
    timeout: "모델 또는 도구 실행 시간이 초과됐습니다.",
    model_init: "Qwen을 시작할 수 없었습니다.",
    model_error: "Qwen의 조사 계획을 받지 못했습니다.",
    tool_error: "자료를 검색하는 중 도구 연결이 끊겼습니다.",
    interrupted: "진행 중 휴지통으로 이동된 작업입니다. 새로 조사해 주세요.",
    execution: "조사 도중 실행 오류가 발생했습니다.",
  })[code || ""] || "상세 원인이 기록되지 않았습니다.";
