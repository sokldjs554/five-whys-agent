import assert from "node:assert/strict";
import {decide} from "./policy.mjs";
import {assess} from "./quality.mjs";
const route = q => decide(assess, q, null, true);
for (const id of ["request_id=504", "요청 15042", "요청 번호 504", "req-id:504"]) {
  const plan = route("주문 서비스 " + id + "의 장애 원인을 조사해 줘.");
  assert.equal(plan.kind,"order");
  assert.ok(plan.pending.includes("identifier"));
  assert.ok(!/504|게이트웨이|15042/.test(plan.query));
}
assert.equal(route("요청 15042의 장애 원인").hold.scopeReason,"identifier");
assert.equal(route("주문 서비스 request_id=504 HTTP 504 오류 원인").symptom,"gateway");
assert.equal(route("주문 서비스 504 오류 원인").symptom,"gateway");
assert.ok(route("추천 서비스 504 오류 원인").hold);
console.log("ID masking, separate HTTP status, scope and partial-answer flags passed");
