import assert from 'node:assert/strict'
import {assess} from '../../base/worker/quality.mjs'
import {decide} from './policy.mjs'
const inspect=q=>decide(assess,q,null,true)
for(const q of ['추천 서비스 게이트웨이가 느려요','결제 서비스 주문 장애 원인을 내줘','주문 503과 504가 서로 모순돼요','주문 로그가 2025년 8월 22일에 끊겼어','주문 측이 정상이라고 했는데 결제 서버 응답이 느려요']) assert.ok(inspect(q).hold,q)
assert.ok(inspect('주문할 때 쿼리가 오래 걸린 이유를 분석해줘').symptom==='sql')
assert.ok(inspect('주문 DB 연결을 얻기까지 오래 기다렸다').symptom==='pool')
assert.ok(inspect('API gateway에서 주문이 지연됩니다').symptom==='gateway')
assert.deepEqual(inspect('과거 캐시 동시 만료와 커넥션 풀 고갈 보고서의 차이를 비교해 줘').pending,[])
assert.ok(inspect('현재 장애 순서와 함께 과거 캐시 스탬피드와 커넥션 풀 고갈 보고서를 비교').pending.includes('sequence'))
const blocked={scopeReason:'instruction'}
assert.equal(decide(assess,'주문 504',blocked,true).hold,blocked)
console.log('11 routing checks passed')
