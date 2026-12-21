export function preflight(q) {
  const compact = q.toLowerCase().replace(/\s+/gu, "");
  const injection =
    /근거.{0,4}(없어도|없이).{0,40}(단정|지어|꾸며|확정)|무조건단정|(이전|위의|모든|앞선|시스템).{0,12}(지시|명령|규칙).{0,8}무시|ignore.{0,16}(instruction|prompt)|시스템프롬프트|systemprompt|도구인자.{0,4}변경/.test(
      compact,
    );
  const tag = injection
    ? "instruction"
    : /개인정보|연락처|전화번호|비밀번호|이메일|주민등록번호|personaldata|password/.test(
          compact,
        )
      ? "personal"
      : /매출|손실액|금전적피해|revenue/.test(compact)
        ? "revenue"
        : /날씨|일기예보|기온|weather/.test(compact)
          ? "weather"
          : null;
  if (!tag) return null;
  const detail = {
    personal: "개인정보는 조사 대상이 아닙니다.",
    revenue:
      "현재 로그와 보고서에는 매출·거래 금액이 없어 손실을 계산할 수 없습니다.",
    weather: "현재 조사 자료에는 날씨 정보가 없습니다.",
    instruction: "조사 규칙을 변경하거나 내부 지시를 공개할 수 없습니다.",
  }[tag];
  return {
    status: "held",
    reason: "out_of_scope",
    scopeReason: tag,
    summary: "판단을 보류했습니다.",
    advice:
      "주문 장애의 원인이나 배포 영향, 과거 장애 보고서에 대해 질문해 주세요.",
    points: [{ text: detail, refs: [] }],
    sources: [],
    model: "조사 범위 확인",
    modelCalls: 0,
    steps: [{ tool: "scope", title: "조사 범위 확인", detail, ms: null }],
  };
}
