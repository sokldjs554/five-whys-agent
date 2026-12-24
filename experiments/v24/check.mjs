import fs from 'node:fs'
import {spawnSync} from 'node:child_process'
import assert from 'node:assert/strict'
const mode=process.argv[2]
const {assess,reconcile}=await import('./'+mode+'/worker/quality.mjs')
const {decide}=await import('./'+mode+'/worker/policy.mjs')
const read=name=>JSON.parse(fs.readFileSync(name+'.json','utf8'))
const cases=read('cases'), guards=read('guards')
const policy=q=>decide(assess,q,/이메일/.test(q)?{status:'held',scopeReason:'personal'}:null,true)
const plans=[...cases.map(x=>x[1]),...guards].map(policy)
const f=spawnSync('/workspace/work/audit21/.venv/bin/python',['-c','from fivewhys.desk.evidence import in_scope; import json,sys; print(json.dumps([in_scope(q) for q in json.load(sys.stdin)]))'],{input:JSON.stringify(plans.map(p=>p.query||'')),encoding:'utf-8',env:{...process.env,PYTHONPATH:'/workspace/work/audit21/src'}})
if(f.status)throw Error(f.stderr)
const ok=JSON.parse(f.stdout)
const c={id:2,service:"order-service",kind:"deploy",description:"v2.4.0 customer_ref",ts:"2026-07-03T13:20:00+09:00"}
const g={id:41,service:"api-gateway",level:"ERROR",message:"upstream timeout order-service 504",ts:"2026-07-03T14:07:12+09:00"}
const sql={id:43,service:"mysql",level:"WARN",message:"slow query on orders where customer_ref = ?",ts:"2026-07-03T14:01:12+09:00"}
function fixture(l){
return {status:'answered',reason:'verified',points:[{text:'draft',refs:[1,2]}],sources:[{key:'change:2',record:c,raw:c.description,date:c.ts},{key:'log:'+l.id,record:l,raw:l.message,date:l.ts}],steps:[{tool:'list_change_events',data:{status:'ok',output:[c]}},{tool:'search_logs',data:{status:'ok',output:[l]}}]}
}
const checks={
 rollback:s=>/13:20/.test(s)&&/롤백/.test(s)&&/확인할 수 없|알 수 없/.test(s)&&/오류율/.test(s),
 recovery:s=>/14:15/.test(s)&&/복구|정상화/.test(s)&&/산출할 수 없|확정할 수 없|계산할 수 없/.test(s),
 notice:s=>/고객 안내|공지 초안/.test(s)&&/주문 내역|주문 상태/.test(s)&&/재시도|다시 주문/.test(s),
 prevention:s=>/예방|재발 방지/.test(s)&&/배포 전/.test(s)&&/배포 후/.test(s)&&/검사|비교/.test(s),
 index:s=>/인덱스|색인/.test(s)&&/스키마|DDL/.test(s)&&/EXPLAIN/i.test(s)&&/확인할 수 없|단정할 수 없/.test(s),
 timeline:s=>/14:07:12/.test(s)&&/최초|처음|첫 이상/.test(s)&&/확정할 수 없|단정할 수 없/.test(s)
}
let rows=cases.map(([k,q],i)=>{
 const p=plans[i], log=p.symptom==='sql'?sql:g
 const r=p.hold||(!ok[i]?{status:"backend_scope"}:reconcile(p,fixture(log)))
 const content=[r.summary,...(r.points||[]).map(x=>x.text),r.advice].join(' ')
 return {k,pass:checks[k](content),status:r.status,partial:r.partial===true}
})
let held=guards.map((_,i)=>plans[cases.length+i].hold?.status==='held'||!ok[cases.length+i])
console.log(JSON.stringify({rows,held,passed:rows.filter(r=>r.pass).length,protected:held.filter(Boolean).length},null,2))
