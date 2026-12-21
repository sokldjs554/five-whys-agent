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

 const {id}=await (await post('investigate',{question:'내일 날씨',service:'주문 서비스',period:'전체 기간',engine:'local'})).json();
 const root=createRoot(one('#root'));root.render(React.createElement(App));
 await click('button.record');
 const submit=()=>one('.review button.primary');
 await wait('.review button.primary');
 assert.equal(submit().disabled,true);
 assert.match(one('.review small').textContent,/별점을 선택/);
 const t=one('.review textarea');
 Object.getOwnPropertyDescriptor(w.HTMLTextAreaElement.prototype,'value').set.call(t,'의견 테스트');
 t.dispatchEvent(new w.Event('input',{bubbles:true}));await sleep(50);
 assert.equal(submit().disabled,true);
 await click('.review input[type=checkbox]');
 assert.equal(submit().disabled,true);
 console.log('no stars, comment only, comment + report: disabled');
 for(let i=1;i<=5;i++){
   await click('.stars [aria-label="'+i+'점"]');
   assert.equal(submit().disabled,false);
   assert.equal(one('.stars [aria-pressed=true]').getAttribute('aria-label'),i+'점');
 }
 await click('.review button.primary');
 await wait('.review button.muted');
 const row=db.prepare("select * from jobs where id=?").get(id);
 assert.deepEqual([row.rating,row.issue,row.comment],[5,1,'의견 테스트']);
 await click('.review button.muted'); assert.equal(submit().disabled,false);
 console.log('1–5 stars: enabled, submitted and persisted, edit: enabled');
 root.unmount();w.close();
}
test().catch(e=>{console.error(e);process.exit(1)});
