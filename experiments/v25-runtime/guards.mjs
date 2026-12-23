import assert from 'node:assert/strict';
import { plan25 } from './v25/insight.mjs';
import { logIndex25 } from './v25/index25.mjs';
import { preflight } from './preflight.mjs';
import { briefFor,queueETA } from './v25/brief.mjs';
const route=q=>plan25(q,preflight(q));
const sample=(q,revision=logIndex25.revision)=>briefFor(route(q),'전체 서비스',revision);
const q="주문 504 발생 경위를 5 Whys로 분석해 줘";
assert.deepEqual(sample(q).map(r=>r.id),[1690,1819,1913]);
assert.deepEqual(sample(q,"other"),[]);
for(const qualifier of ["작년", "다음 주", "두 달 전", "이틀 전", "last month"]) {
  const query=qualifier+" "+q;
  assert.equal(route(query).hold.scopeReason,"time");
  assert.deepEqual(sample(query),[]);
}
for(const role of ["상담사에게", "고객 상담사도", "상담원이"]) {
  assert.ok(route(role+" 이해하도록 주문 504를 설명해 줘.").intent.simple);
}
for(const service of ["상담 서버","상담사 전용 서비스","인증 시스템"]) {
  assert.ok(route("주문 중 "+service+" 504 경위를 쉽게 알려 줘.").hold);
}
for(const action of ["원복","배포를 되돌렸을 때","roll back"]) {
  assert.ok(route("주문 배포 기록과 "+action+" 영향 알려 줘.").pending.includes("deploymentOutcome"));
}
assert.equal(queueETA(3,5,2,true),13);
assert.equal(queueETA(1,5,1,false),null);
assert.equal(queueETA(0,5,1,true),null);
