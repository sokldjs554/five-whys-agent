// The app owns the D1 lease. Remote replicas only see a public menu key.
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
export async function saveEvidence(db,key,plan,code,revision,reason,replicaCheck) {
  const r=fromPack(code,plan,revision);
  if (!r) return;
  r.connectionFailure=reason;
  if(replicaCheck)r.replicaCheck=replicaCheck;
  return db.prepare(`UPDATE jobs SET status='answered',finished=?,model=?,engine='evidence',calls=0,result=?,progress=NULL
    WHERE id=? AND status='queued' AND engine='local' AND lease IS NULL AND attempts=0 AND release='V25'
      AND json_extract(result,'$.pendingMenu')=? AND NOT EXISTS(SELECT 1 FROM heartbeat WHERE id=1 AND seen>?)`)
    .bind(Date.now()/1000,r.model,JSON.stringify(r),key,code,Date.now()/1000-100).run();
}

const gpuEndpoint="https://ghqrh-five-whys-investigator.hf.space/gradio_api/call/investigate";
const gpuWeights="7ae557604adf67be50417f59c2c2f167def9a775";
// Best-effort cooldown within a Worker instance. Never retry a GPU job
// on quota or transport errors. Render can still claim the same job.
const gpuCooling = new WeakMap();
export function gpuEligible(env,code){
  return (gpuCooling.get(env)||0)<=Date.now() && ["gateway","pool","sql"].includes(code) && Object.hasOwn(rescuePack.menu,code) &&
    (env.PUBLIC_ZEROGPU_ROUTES||"").split(",").includes(code);
}

// The Gradio queue returns an event id and then a finite SSE stream.
// Use a single deadline across both requests. Never forward client headers or text.
async function gpuResult(code,trace){
  trace.stage="submit";
  const signal=AbortSignal.timeout(10500);
  const options={redirect:"error",signal};
  const ticket=await fetch(gpuEndpoint,{...options,method:"POST",
    headers:{"Content-Type":"application/json"},body:JSON.stringify({data:[code]})});
  trace.ticket=ticket.status;
  if(!ticket.ok)return;
  trace.stage="ticket";
  const {event_id:id}=await ticket.json();
  if(typeof id!=="string" || !/^[0-9a-f]{32}$/.test(id))return;
  trace.stage="receive";
  const stream=await fetch(gpuEndpoint+"/"+id,options);
  trace.stream=stream.status;
  if(!stream.ok||!stream.body||!stream.headers.get("content-type")?.includes("text/event-stream"))return;
  trace.stage="event";
  const reader=stream.body.getReader(),decoder=new TextDecoder();
  let pending="",size=0;
  try{
    while(true){
      const {done,value}=await reader.read();
      if(done || (size+=value.byteLength)>131072)return;
      pending=(pending+decoder.decode(value,{stream:true})).replaceAll("\r\n","\n");
      let pos;
      while((pos=pending.indexOf("\n\n"))>=0){
        const frame=pending.slice(0,pos);
        pending=pending.slice(pos+2);
        const event=/^event: *(\w+)/m.exec(frame)?.[1];
        if(event==="error"){trace.stage="gradio_error";return;}
        if(event!=="complete")continue;
        const outputs=JSON.parse(frame.split("\n").filter(x=>x.startsWith("data:"))
          .map(x=>x.slice(5)).join("\n"));
        if(Array.isArray(outputs)&&outputs.length===1)return outputs[0];
        return;
      }
    }
  }finally{await reader.cancel().catch(()=>{});}
}

function checkGpuTrace(payload,saved){
  const {device,revision,result:r}=payload;
  const usage=r?.steps?.[0]?.data?.model_usage;
  if(revision!==gpuWeights || typeof device!=="string" ||
     !/^NVIDIA [A-Za-z0-9 ._()\/-]{1,80}$/.test(device) || usage?.device!==device ||
     usage.backend!=="transformers" || usage.model!==r.modelVersion ||
     usage.completion_tokens!==3 || !/^[LDR][0-3][01]$/.test(usage.choice) ||
     !Number.isFinite(r.timings?.inferenceMs) || r.timings.inferenceMs<=0 ||
     r.runnerVersion!=="V21 Gradio" || r.graph!=="langgraph+mcp-memory" ||
     r.validatedCalls!==saved.validatedCalls || r.steps.length!==saved.steps.length)return false;
  // Check MCP tool inputs and outputs, including the original citation text.
  return r.steps.every((step,i)=>{
    const ref=saved.steps[i];
    if(step.tool!==ref.tool)return false;
    if(!i)return true;
    if(step.tool==="verify")return ["reason","answer","citations"].every(
      k=>JSON.stringify(step.data[k])===JSON.stringify(ref.data[k]));
    return JSON.stringify(step.data)===JSON.stringify(ref.data);
  });
}

// Only explicitly enabled public routes are eligible.
// It receives a menu ID. It never receives the question, key, job, visitor or lease.
export async function runReplica(env,db,key,code,plan,revision,trace={}) {
  const gpu=gpuEligible(env,code);
  const url=gpu ? "https://ghqrh-five-whys-investigator.hf.space" : env.PUBLIC_CPU_ORIGIN;
  if(!/^https:\/\/[a-z0-9-]+\.hf\.space$/.test(url||"") || !code ||
    selectEvidence(plan)!==code || rescuePack.source!==revision) return false;
  trace.stage="lease";
  const lease=crypto.randomUUID().replaceAll("-","");
  const lock=await db.prepare(`UPDATE jobs SET status='running',lease=?,claimed=?,attempts=1,progress=?
    WHERE id=? AND status='queued' AND release='V25' AND engine='local' AND attempts=0 AND lease IS NULL`)
    .bind(lease,Date.now()/1000,JSON.stringify([{title:gpu?"ZeroGPU에 Qwen 조사 요청":"대체 Qwen 서버에 조사 요청",detail:"공개 예제의 조사 유형만 전송했습니다."}]),key).run();
  if(!lock.meta.changes)return false;
  try {
    const start=Date.now();
    let ok=false;
    try{
      ok=await executeReplica(db,key,lease,code,plan,revision,url,gpu,trace);
      return ok;
    } catch(error) {
      trace.error=["TimeoutError","AbortError","TypeError","SyntaxError"].includes(error.name)?error.name:"request_error";
      return false;
    } finally {
      if(gpu){
        trace.ms=Date.now()-start;
        if(!ok)gpuCooling.set(env,Date.now()+60000);
        console.info("fw-zerogpu",ok?"verified":"fallback",Date.now()-start);
      }
    }
  } finally {
    // A committed result has already consumed the lease. Only release our own pending claim.
    await db.prepare(`UPDATE jobs SET status='queued',lease=NULL,attempts=0,progress=NULL,claimed=NULL
      WHERE id=? AND status='running' AND lease=?`).bind(key,lease).run();
  }
}
async function executeReplica(db,key,lease,code,plan,revision,url,gpu,trace){
  let payload;
  if(gpu){
    payload=await gpuResult(code,trace);
    if(!payload)return false;
    trace.stage="trace_check";
    if(!checkGpuTrace(payload,rescuePack.rows[code]))return false;
  }else{
    const res=await fetch(url+"/investigate/"+code,{method:"POST",redirect:"error",signal:AbortSignal.timeout(14000)});
    if(!res.ok) return false;
    payload=await res.json();
  }
  trace.stage="evidence_check";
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
  if(gpu){
    r.runnerVersion="V21 ZeroGPU";
    r.zeroGPU=true;
    r.gpuDevice=payload.device;
    r.weightsRevision=gpuWeights;
  }else{
    r.runnerVersion="V21 CPU Space";
    r.cpuSpace=true;
  }
  trace.stage="save";
  const write=await db.prepare(`UPDATE jobs SET status='answered',finished=?,model=?,engine='replica',calls=1,result=?,progress=NULL,lease=NULL
    WHERE id=? AND status='running' AND engine='local' AND lease=? AND attempts=1 AND release='V25'`)
    .bind(Date.now()/1000,r.model,JSON.stringify(r),key,lease).run();
  return !!write.meta.changes;
}
