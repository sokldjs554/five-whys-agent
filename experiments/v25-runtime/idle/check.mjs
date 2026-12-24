import assert from "node:assert/strict";
import fs from "node:fs";
import {execFileSync} from "node:child_process";
import {matchMenu,fromPack,runReplica} from "./v25/rescue.mjs";
import {rescuePack} from "./v25/rescue-data.mjs";
import {preflight} from "./preflight.mjs";
import {plan25,finish25} from "./v25/insight.mjs";

const snapshots=process.argv[2];
const read=file=>JSON.parse(fs.readFileSync(file,"utf8"));
const rows=structuredClone(rescuePack.rows);
const gpu=process.env.FW_REPLAY_GPU==="1";
const eligible=["gateway","pool","sql"];
let uses=0;
if(snapshots) for(const code of gpu ? eligible : Object.keys(rows)){
  const {route,result}=read(snapshots+"/"+code+".json");
  assert.equal(route,code);
  assert.equal(result.modelCalls,1);
  assert.equal(result.reason,"verified");
  for(const key of ["revision","sources","points","summary","advice"])
    assert.deepEqual(result[key],rows[code][key],code+" "+key);
  assert.deepEqual(result.steps[0].data.plan,rows[code].steps[0].data.plan);
  if(gpu){
    const payload=read(snapshots+"/"+code+".json");
    const plan=plan25(rescuePack.menu[code],null);
    const env={PUBLIC_ZEROGPU_ROUTES:eligible.join(",")};
    const original=globalThis.fetch;
    const event="a".repeat(32);
    let submitted=0,parsed;
    globalThis.fetch=async(url,options)=>{
      const endpoint="https://ghqrh-five-whys-investigator.hf.space/gradio_api/call/investigate";
      if(url===endpoint){
        assert.deepEqual(JSON.parse(options.body),{data:[code]});
        submitted++;
        return Response.json({event_id:event});
      }
      assert.equal(url,endpoint+"/"+event);
      const data="event: complete\ndata: "+JSON.stringify([payload])+"\n\n";
      return new Response(data,{headers:{"content-type":"text/event-stream"}});
    };
    // The write sink is a fixture. This check never contacts D1 or the Space.
    const sink={prepare(sql){return {bind(...args){return {run(){
      if(sql.includes("engine='replica'"))parsed=JSON.parse(args[2]);
      return {meta:{changes:1}};
    }}}}}};
    try{assert.equal(await runReplica(env,sink,"fixture",code,plan,rescuePack.source),true)}
    finally{globalThis.fetch=original}
    assert.equal(submitted,1);
    assert.equal(parsed.zeroGPU,true);
    assert.equal(parsed.gpuDevice,payload.device);
    console.log("verified GPU recording",code,payload.device,payload.wallSeconds);
  }
  rows[code]=result;
}
for(const name of ["cases","unseen","probe","fresh","challenge"]){
  const results=read(name+".json").map(([,question])=>{
    const plan=plan25(question,preflight(question));
    if(plan.hold)return plan.hold;
    const code=matchMenu({question,engine:"auto",service:"전체 서비스",period:"전체 기간"},plan,rescuePack.source);
    assert.ok(code);
    if(gpu && eligible.includes(code))uses++;
    const saved=fromPack(code,plan,rescuePack.source);
    const direct=finish25(plan,structuredClone(rows[code]));
    for(const field of ["summary","status","points","sources","advice","partial"])
      assert.deepEqual(saved[field],direct[field]);
    assert.equal(saved.modelCalls,0);
    return {...rows[code],modelCalls:0};
  });
  fs.writeFileSync(name+"-v25.raw",JSON.stringify(results));
  execFileSync(process.execPath,["evaluate.mjs","v25","score",name],{stdio:"inherit"});
  assert.ok(read(name+"-v25.scores.json").every(row=>row.pass));
}

if(gpu){assert.equal(uses,42);console.log("42 plans used one of three GPU recordings. New calls: 0")}
