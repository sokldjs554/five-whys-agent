import fs from 'node:fs'
import {spawnSync} from 'node:child_process'
import assert from 'node:assert/strict'
const mode=process.argv[2]
const {assess,reconcile}=await import('./'+mode+'/worker/quality.mjs')
const {decide}=await import('./'+mode+'/worker/policy.mjs')
const read=name=>JSON.parse(fs.readFileSync(name+'.json','utf8'))
const cases=read('cases'), guards=read('guards')
const checks={
 rollback:s=>/13:20/.test(s)&&/롤백/.test(s)&&/확인할 수 없|알 수 없/.test(s)&&/오류율/.test(s),
 recovery:s=>/14:15/.test(s)&&/복구|정상화/.test(s)&&/산출할 수 없|확정할 수 없|계산할 수 없/.test(s),
 notice:s=>/고객 안내|공지 초안/.test(s)&&/주문 내역|주문 상태/.test(s)&&/재시도|다시 주문/.test(s),
 prevention:s=>/예방|재발 방지/.test(s)&&/배포 전/.test(s)&&/배포 후/.test(s)&&/검사|비교/.test(s),
 index:s=>/인덱스|색인/.test(s)&&/스키마|DDL/.test(s)&&/EXPLAIN/i.test(s)&&/확인할 수 없|단정할 수 없/.test(s),
 timeline:s=>/14:07:12/.test(s)&&/최초|처음|첫 이상/.test(s)&&/확정할 수 없|단정할 수 없/.test(s)
}
const plans=JSON.parse(fs.readFileSync(mode+".plans"))
const raw=JSON.parse(fs.readFileSync(mode+".raw"))
assert.equal(raw.length,cases.length)
const outcome = cases.map(([k,q],i)=>{
 const p=plans[i]
 const r=p.hold||reconcile(p,raw[i])
 const content=[r.summary,...(r.points||[]).map(x=>x.text),r.advice].join(' ')
 const refs=(r.points||[]).flatMap(x=>x.refs||[])
 const valid=refs.every(x=>Number.isInteger(x)&&r.sources?.[x-1]?.key)
 const stamp=r.sources?.find(x=>x.key.startsWith("log:"))?.date
 return {k,status:r.status,partial:!!r.partial,calls:r.modelCalls||0,tools:r.validatedCalls||0,refs:refs.length,valid,stamp,stampIncluded:!!stamp&&content.includes(stamp),check:checks[k](content),content}
})
fs.writeFileSync(mode+'.evaluated.json',JSON.stringify(outcome,null,2))
console.table(outcome.map(({content,...r})=>r))
