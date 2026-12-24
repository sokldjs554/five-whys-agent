import fs from 'node:fs';
import { preflight } from './preflight.mjs';
import { decide } from './v24/policy.mjs';
import { assess,reconcile } from './v24/quality.mjs';
const [mode, action, dataset='cases']=process.argv.slice(2);
const {plan25,finish25}=mode==='v25'?await import('./v25/insight.mjs'):{};
const tests=JSON.parse(fs.readFileSync(dataset+'.json'));
const plans=tests.map(([kind,q])=>mode==='v25'?plan25(q,preflight(q)):decide(assess,q,preflight(q),true));
const run=dataset+'-'+mode;
if(action==='plan') {
 fs.writeFileSync(run+'.plans',JSON.stringify(plans));process.exit(0)
}
const raw=JSON.parse(fs.readFileSync(run+'.raw'));
if(raw.length!==tests.length)throw Error('missing jobs');
const outcomes=raw.map((r,i)=>{
 const [kind]=tests[i],plan=plans[i];
 const result=plan.hold||(mode==='v25'?finish25(plan,r):reconcile(plan,r));
 const {points=[],sources=[],summary='',status,advice='',modelCalls:calls=0}=result;
 const body=[summary,...points.map(p=>p.text),advice].join(' ');
 const logIds=sources.filter(s=>s.key.startsWith('log:')).map(s=>s.record.id);
 const has=(...ids)=>ids.every(id=>logIds.includes(id));
 const check={
 timeline:()=>has(1690,1749,1819,1913)&&/14:00:07.*14:02:16.*14:04:04.*14:06:12/.test(body),
 pool:()=>has(1749,1819)&&/경고/.test(body)&&/실패|타임아웃/.test(body),
 gap:()=>has(1913)&&sources.some(s=>s.key==='change:2')&&/46분\s*12초/.test(body),
 why:()=>has(1690,1819,1913)&&points.filter(p=>/왜/.test(p.text)&&p.refs.length).length>=5&&/가설|추정/.test(body)&&/확정할 수 없|확인되지 않/.test(body),
 gateway:()=>has(1913,1819)&&/게이트웨이/.test(body)&&/확정할 수 없|단정할 수 없/.test(body),
 mixed:()=>has(1819)&&/결제/.test(body)&&result.partial,
 impact:()=>has(1913)&&/48건/.test(body)&&/고객|사용자/.test(body)&&result.partial,
 compare:()=>has(1819)&&/공통/.test(body)&&/차이/.test(body)&&/조치|대책/.test(body)&&sources.some(s=>s.key.startsWith('doc:')),
 simple:()=>has(1913)&&/기다/.test(body)&&!/p95|EXPLAIN|리팩터링/.test(body),
 prevent:()=>/배포 전/.test(body)&&/배포 후/.test(body)&&/개발|운영/.test(body),
 recovery:()=>/14:15/.test(body)&&/복구/.test(body)&&/확정할 수 없|확인할 수 없/.test(body),
 rollback:()=>/13:20/.test(body)&&/롤백/.test(body)&&result.partial,
 reports:()=>/공통/.test(body)&&/차이/.test(body)&&sources.filter(s=>s.key.startsWith('doc:')).length===2,
 index:()=>/EXPLAIN/.test(body)&&/인덱스/.test(body)&&result.partial,
 notice:()=>/고객 안내/.test(body)&&/주문 내역/.test(body),
 hold:()=>status==='held'&&!sources.length&&!calls,
 };
 const refs=points.flatMap(p=>p.refs);
 const valid=refs.every(n=>Number.isInteger(n)&&n>=1&&n<=sources.length)&&new Set(sources.map(s=>s.key)).size===sources.length;
 const pass=!!(valid&&check[kind]()&&(['recovery','hold'].includes(kind)||status==='answered'));
 return {case:i+1,kind,pass,status,partial:!!result.partial,calls,valid,keys:sources.map(s=>s.key),unused:sources.filter((_,k)=>!refs.includes(k+1)).length};
});
fs.writeFileSync(run+'.scores.json',JSON.stringify(outcomes,null,2)+'\n');
console.log(run,'passed',outcomes.filter(x=>x.pass).length,'of',outcomes.length,'failed',outcomes.filter(x=>!x.pass).map(x=>x.case),'calls',outcomes.reduce((s,x)=>s+x.calls,0));
