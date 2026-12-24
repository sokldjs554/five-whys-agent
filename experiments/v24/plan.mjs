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
fs.writeFileSync(mode+".plans",JSON.stringify(plans.slice(0,cases.length)))
