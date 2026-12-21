const ts=require("typescript"),{JSDOM}=require("jsdom"),fs=require("fs"),assert=require("assert/strict"),{DatabaseSync}=require("node:sqlite");
const w=new JSDOM("<div id='root'></div>",{url:"https://example.org/#history"}).window;
Object.assign(global,{window:w,document:w.document,location:w.location,localStorage:w.localStorage,history:w.history,requestAnimationFrame:f=>setTimeout(f,0)});
w.scrollTo=()=>{};w.matchMedia=()=>({matches:true});global.matchMedia=w.matchMedia;
w.HTMLDialogElement.prototype.showModal=function(){this.open=true};
w.HTMLDialogElement.prototype.close=function(){this.open=false};
for(const ext of [".ts",".tsx"])require.extensions[ext]=(m,p)=>m._compile(ts.transpileModule(fs.readFileSync(p,'utf8'),{fileName:p,compilerOptions:{jsx:ts.JsxEmit.ReactJSX,module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022,esModuleInterop:true}}).outputText,p);
const React=require('react'),{createRoot}=require('react-dom/client');
const main=process.cwd()+"/ui/app/";
require.cache[require.resolve(main+'Waves.tsx')]={exports:{__esModule:true,default:()=>null},loaded:true};
const App=require(main+'page.tsx').default;
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const one=s=>document.querySelector(s);
async function wait(s){for(let i=0;i<100;i++){if(one(s))return one(s);await sleep(20)}throw Error(s+' absent: '+document.body.textContent.slice(-360))}
async function click(s){(await wait(s)).click();await sleep(70)}
async function test(){
 const worker=(await import('file://'+process.cwd()+'/dist/server/index.js')).default;
 const db=new DatabaseSync(':memory:');
 for(const f of fs.readdirSync('drizzle').filter(x=>x.endsWith('.sql')).sort())db.exec(fs.readFileSync('drizzle/'+f,'utf8'));
 const prepare=sql=>{const stmt=db.prepare(sql);let a=[];return {bind(...args){a=args;return this},first(){return stmt.get(...a)},all(){return {results:stmt.all(...a)}},run(){return {meta:stmt.run(...a)}}}};
 const env={OWNER_EMAIL:"owner@example.org",DB:{prepare,batch:items=>items.map(i=>i.all())}};
 let cookie='',sent=[];
 global.fetch=async(path,opt={})=>{
  assert.ok(path.startsWith('/api/'));
  const res=await worker.fetch(new Request('https://example.org'+path,{...opt,headers:{cookie,...opt.headers,'oai-authenticated-user-id':'one','oai-authenticated-user-email':env.OWNER_EMAIL}}),env);
  if(res.headers.get('set-cookie'))cookie=res.headers.get('set-cookie').split(';')[0];
  if(path.endsWith('delete'))sent.push([path,res.status]);
  return res;
 };
 await fetch('/api/config');
 const post=(url,data)=>fetch('/api/'+url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
 const admin=require(main+'RecheckAdmin.tsx').default,Invite=require(main+'recheck/page.tsx').default;
 const orig="e".repeat(32);
 db.prepare("INSERT INTO jobs(id,visitor,created,question,service,period,engine,status,finished,rating,comment,result,release) VALUES(?,?,1,?,?,?,'scope','held',2,1,'PRIVATE','{}','V10')").run(orig,"same","추천 상품 지연","주문 서비스","전체 기간");
 global.confirm=()=>true;
 const root=createRoot(one('#root'));const render=async C=>{root.render(React.createElement(C));await sleep(150)};
 await render(admin);await click('.surveyAdmin summary');await wait('.participant');
 assert.equal(document.querySelectorAll('.participant').length,10);await click('.participant summary');
 const sel=one('.participant select');sel.value=orig;sel.dispatchEvent(new w.Event('change',{bubbles:true}));await sleep(80);
 await click('.participant > button.outline');await sleep(100);
 const item=db.prepare("SELECT * FROM recheck_invite WHERE slot=1").get();
 assert.equal(item.original,orig);history.replaceState(null,'','/recheck#'+item.code);
 await render(Invite);
 assert.equal(location.hash,'');assert.equal(one('input').value,item.code);
 await click('.retest .primary');await click('.retest .primary');
 await wait('.survey');assert.doesNotMatch(document.body.textContent,/PRIVATE/);
 assert.equal(one('.survey .primary').disabled,true);
 for(const node of document.querySelectorAll('.survey fieldset')){node.querySelectorAll('button')[3].click();await sleep(10)}
 assert.equal(one('.survey .primary').disabled,false);
 await click('.survey .primary');assert.match(document.body.textContent,/재평가 제출 완료/);
 await click('.survey .outline');await click('.survey .stars button');await click('.survey .primary');
 assert.equal(db.prepare("SELECT count(*) n FROM recheck_score").get().n,2);
 await render(admin);await click('.surveyAdmin summary');await wait('.participant');
 assert.match(document.body.textContent,/유지 1/);assert.match(document.body.textContent,/수정 1회/);root.unmount();
 console.log("React admin confirm → fragment cleared → hidden old feedback → five ratings → edit → paired comparison passed");
}
test().catch(e=>{console.error(e);process.exit(1)});
