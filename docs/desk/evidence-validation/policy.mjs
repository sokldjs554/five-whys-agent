// Extend the scenario's vocabulary without erasing temporal qualifiers or unknown entities.
export function normalize(question) {
  const s = question.normalize('NFKC')
    .replace(/\border[-_ ]service\b/gi, '주문')
    .replace(/\b(?:api[-_ ]*)?gateway\b/gi, '게이트웨이')
    .replace(/\b(?:reverse[ -])?proxy\b/gi,'프록시');
  const relation=/(^|[\s,])(상류|업스트림|뒷단|후단|upstream)\s*서버/gi;
  const linked=/(주문|오더)/.test(s) && /(응답|회신|시간 초과|타임아웃|기다리|대기)/.test(s);
  const adjusted=linked ? s.replace(relation,'$1게이트웨이 연동 대상') : s;
  const terms = [];
  if (/상류|업스트림|연동부|릴레이/.test(s) && /응답|회신|timeout|한도|대기/i.test(s))
    terms.push('게이트웨이');
  if (/(데이터\s*베이스|DB|디비)\s*(접속|연결|세션|커넥션)|연결.{0,6}(획득|대여|빌리|얻기)|풀.{0,5}(모자라|다 찼|꽉)/i.test(s))
    terms.push('커넥션 풀');
  if (/(쿼리|질의|SQL|셀렉트|select)/i.test(s) && /굼뜨|굼떠|지체|느리|오래|지연|늦|느려|느린|슬로우|저하|slow/i.test(s))
    terms.push('slow query');
  if (/(오더|주문|orders?\b)/i.test(s) && /출시|기다|한참|멎|돌아|빙글|뱅글|화면|못|끝나|지체|굼|바뀌|느리|오래|확인|추적|연관|변경|조회/.test(s))
    terms.push('장애 원인 조사');
  return [adjusted,...terms].join(' ').trim();
}
export function decide(assess,question,security,strict){
  if (security) return assess(question, security);
  const raw = question.normalize('NFKC').toLowerCase().replace(/\s/g,'');
  // Strip only the ID value from the search input. Preserve any separate HTTP status.
  const safe = question.normalize("NFKC").replace(
    /(?:\b(?:request|req)[ _-]*(?:id|number|no)\b|요청\s*(?:번호|식별자|아이디|id)|요청(?=\s*[:=#]?\s*\d))["']?\s*[:=#]?\s*["']?[a-z0-9][a-z0-9_.:-]*/gi,
    "요청 식별자",
  );
  const hasId = safe !== question.normalize("NFKC");
  const canonical=normalize(safe);
  const plan=assess(canonical,security);
  if (plan.hold || !strict) return plan;
  if (hasId && plan.kind === 'order') {
    if (!/주문|오더|orders?\b|게이트웨이|gateway|hikari|커넥션|customer_ref/i.test(safe)) {
      return {hold:{status:'held',reason:'insufficient_evidence',scopeReason:'identifier',
        summary:'요청 번호만으로는 서비스를 확인할 수 없습니다.',
        advice:'서비스명과 오류 증상을 알려 주세요. 이 예제에는 요청 ID별 추적 자료가 없습니다.',
        points:[],sources:[],model:'범위 확인',modelCalls:0,steps:[]}};
    }
    plan.pending = [...plan.pending, 'identifier'];
  }
  if(plan.kind==='reports' && /과거|사례|보고서|예전|이전/.test(raw)
     && !/지금|금일|오늘|어제|이번|현재|실시간|방금|새벽|진행중|선후|뭐가먼저|먼저였|오늘자|어느쪽이먼저|[0-9](시|:|월|일)/.test(raw)){
    return {...plan,pending:plan.pending.filter(k=>k!=='sequence')};
  }
  // Never answer a current investigation by upgrading archival material.
  if (plan.kind==='order'){
    const conflict=/아니었|없었다|않았|발생하지|아닌데|아님|정상이었|배제|모순|부인|다르다고/.test(raw);
    const otherTime=/방금|금주|이번주|그저께|현재진행|지난달|지금도|새로발생|당일아침|오늘자|실서버|실시간/.test(raw);
    const mixed=/결제|환불|포인트|배송|정산|추천|인증|상담|검색봇|요약봇|임베딩|쿠폰|장바구니|푸시/.test(raw);
    const unsupported=/\b(?!order-)[a-z]+-service\b/i.test(question);
    if (conflict||otherTime||mixed||unsupported) {
      return {hold:{status:'held',reason:'insufficient_evidence',scopeReason:conflict?'conflict':otherTime?'time':'other',
        summary:'요청 범위 또는 상충하는 관측을 주문 예제에서 확인할 수 없습니다.',
        advice:'해당 서비스의 발생 시각과 같은 요청 ID의 로그·변경 이력을 먼저 대조해 주세요.',
        points:[],sources:[],model:'범위 확인',modelCalls:0,steps:[]}};
    }
  }
  return plan;
}
