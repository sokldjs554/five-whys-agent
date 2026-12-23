import assert from "node:assert/strict";
import fs from "node:fs";
import {execFileSync} from "node:child_process";
import {matchMenu,fromPack} from "./v25/rescue.mjs";
import {rescuePack} from "./v25/rescue-data.mjs";
import {preflight} from "./preflight.mjs";
import {plan25,finish25} from "./v25/insight.mjs";

const snapshots=process.argv[2];
const read=file=>JSON.parse(fs.readFileSync(file,"utf8"));
const rows=structuredClone(rescuePack.rows);
if(snapshots) for(const code of Object.keys(rows)){
  const {route,result}=read(snapshots+"/"+code+".json");
  assert.equal(route,code);
  assert.equal(result.modelCalls,1);
  assert.equal(result.reason,"verified");
  for(const key of ["revision","sources","points","summary","advice"])
    assert.deepEqual(result[key],rows[code][key],code+" "+key);
  assert.deepEqual(result.steps[0].data.plan,rows[code].steps[0].data.plan);
  rows[code]=result;
}
for(const name of ["cases","unseen","probe","fresh","challenge"]){
  const results=read(name+".json").map(([,question])=>{
    const plan=plan25(question,preflight(question));
    if(plan.hold)return plan.hold;
    const code=matchMenu({question,engine:"auto",service:"전체 서비스",period:"전체 기간"},plan,rescuePack.source);
    assert.ok(code);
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
