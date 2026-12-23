// The app owns the D1 lease. Remote CPU replicas only see a public menu key.
import { finish25 } from "./insight.mjs";
import { rescuePack } from "./rescue-data.mjs";

export function matchMenu(b, plan, revision) {
  if (b.engine !== "auto" || b.refresh || !["주문 서비스","전체 서비스"].includes(b.service) || b.period!=="전체 기간" ||
      b.question.trim().startsWith("[AI 검토]") || plan.hold || plan.pending?.includes("identifier") ||
      plan.time?.times?.length || revision!==rescuePack.source) return;
  return selectEvidence(plan);
}

function selectEvidence(plan) {
  const exact=Object.keys(rescuePack.menu).find(k=>rescuePack.menu[k]===plan.query);
  if(exact)return exact;
  // Use the original scope decision. Never discard a time filter, unknown
  // identifier, cross-service hold or any unresolved subquestion.
  if(plan.kind!=="order" || !plan.intent || plan.hold || plan.time.times.length ||
     plan.pending?.includes("identifier"))return;
  if(["gateway","pool","sql"].includes(plan.symptom))return plan.symptom;
  if(plan.audience || plan.pending.includes("deploymentOutcome") ||
      (/주문|오더|order[- ]service/i.test(plan.query) &&
       /지연|느리|느려|오류|장애|배포|변경|릴리스|원인|문제/.test(plan.query)))return "demo1";
}

export function fromPack(code,plan,revision) {
  if(!code || rescuePack.source!==revision || selectEvidence(plan)!==code) return;
  const raw=structuredClone(rescuePack.rows[code]);
  if(!raw || raw.revision!==revision || raw.steps[0]?.data?.question!==rescuePack.menu[code] ||
      raw.reason!=="verified" || !raw.validatedCalls) return;
  const checked=finish25(plan,raw);
  if(checked.status!=="answered" || !checked.sources?.length || !checked.points?.length) return;
  // Never show offline model or tool activity as a new execution.
  const steps=checked.steps.filter(s=>["rank","scenario_index","verify"].includes(s.tool))
    .map(s=>({...s,ms:null,detail:s.tool==="verify"?"예제 원문과 인용 번호 확인":s.detail}));
  steps.unshift({tool:"verified_source",title:"검증된 예제 자료 사용",
    detail:"새 모델 호출 없이 저장된 검색 자료에서 질문과 근거를 대조했습니다.",
    data:{source:revision,origin:rescuePack.at,menu:code},ms:null});
  const {summary,advice,points,sources,partial,followUp}=checked;
  return {status:"answered",reason:"verified",steps,summary,advice,points,sources,partial,followUp,
    revision,model:"예제 근거 대조",modelVersion:"edge-v1",runnerVersion:"Sites",modelCalls:0,
    evidenceOnly:true,evidenceDate:rescuePack.at};
}

// A compare-and-set makes a real worker claim, timeout or cancellation win.
// No transition is allowed from a completed or retried job.
export async function saveEvidence(db,key,plan,code,revision,reason) {
  const r=fromPack(code,plan,revision);
  if (!r) return;
  r.connectionFailure=reason;
  return db.prepare(`UPDATE jobs SET status='answered',finished=?,model=?,engine='evidence',calls=0,result=?,progress=NULL
    WHERE id=? AND status='queued' AND engine='local' AND lease IS NULL AND attempts=0 AND release='V25'
      AND json_extract(result,'$.pendingMenu')=? AND NOT EXISTS(SELECT 1 FROM heartbeat WHERE id=1 AND seen>?)`)
    .bind(Date.now()/1000,r.model,JSON.stringify(r),key,code,Date.now()/1000-100).run();
}

// Only an operator-verified, explicitly configured public CPU Space is eligible.
// It receives a menu ID. It never receives the question, key, job, visitor or lease.
export async function runReplica(env,db,key,code,plan,revision) {
  const url=env.PUBLIC_CPU_ORIGIN;
  if(!/^https:\/\/[a-z0-9-]+\.hf\.space$/.test(url||"") || !code ||
    selectEvidence(plan)!==code || rescuePack.source!==revision) return false;
  const lease=crypto.randomUUID().replaceAll("-","");
  const lock=await db.prepare(`UPDATE jobs SET status='running',lease=?,claimed=?,attempts=1,progress=?
    WHERE id=? AND status='queued' AND release='V25' AND engine='local' AND attempts=0 AND lease IS NULL`)
    .bind(lease,Date.now()/1000,JSON.stringify([{title:"대체 Qwen 서버에 조사 요청",detail:"공개 예제의 조사 유형만 전송했습니다."}]),key).run();
  if(!lock.meta.changes)return false;
  try {
    return await executeReplica(db,key,lease,code,plan,revision,url);
  } finally {
    // A committed result has already consumed the lease. Only release our own pending claim.
    await db.prepare(`UPDATE jobs SET status='queued',lease=NULL,attempts=0,progress=NULL,claimed=NULL
      WHERE id=? AND status='running' AND lease=?`).bind(key,lease).run();
  }
}
async function executeReplica(db,key,lease,code,plan,revision,url){
  const res=await fetch(url+"/investigate/"+code,{method:"POST",redirect:"error",signal:AbortSignal.timeout(14000)});
  if(!res.ok) return false;
  const payload=await res.json();
  const raw=payload.result;
  if(payload.route!==code || raw?.status!=="answered" || raw.revision!==revision || raw.reason!=="verified" ||
      raw.modelCalls!==1 || raw.modelVersion!=="qwen2.5-0.5b-instruct" || raw.steps?.[0]?.data?.question!==rescuePack.menu[code]) return false;
  // Require the same synthetic records, call arguments, plan and claims as the vetted build.
  const saved=rescuePack.rows[code];
  for(const field of ["sources","points","summary","advice"]) {
    if(JSON.stringify(saved[field])!==JSON.stringify(raw[field]))return false;
  }
  if(JSON.stringify(raw.steps[0].data.plan)!==JSON.stringify(saved.steps[0].data.plan)) return false;
  const checked=finish25(plan,structuredClone(saved));
  if(checked.status!=="answered"||!checked.sources.length) return false;
  const r=finish25(plan,raw);
  if(r.status!=="answered"||JSON.stringify(r.points)!==JSON.stringify(checked.points)||
      JSON.stringify(r.sources)!==JSON.stringify(checked.sources)) return false;
  r.runnerVersion="V21 CPU Space";
  r.cpuSpace=true;
  const write=await db.prepare(`UPDATE jobs SET status='answered',finished=?,model=?,engine='replica',calls=1,result=?,progress=NULL,lease=NULL
    WHERE id=? AND status='running' AND engine='local' AND lease=? AND attempts=1 AND release='V25'`)
    .bind(Date.now()/1000,r.model,JSON.stringify(r),key,lease).run();
  return !!write.meta.changes;
}
