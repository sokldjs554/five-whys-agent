// Run from this site directory after installing its UI dependencies and jsdom.
const ts=require("typescript"), {JSDOM}=require("jsdom"), fs=require("fs"), assert=require("node:assert/strict");
const w=new JSDOM("<div id='root'></div>",{url:"https://example.org/"}).window;
Object.assign(global,{window:w,document:w.document,location:w.location,localStorage:w.localStorage,history:w.history,requestAnimationFrame:f=>setTimeout(f,0)});
w.scrollTo=()=>{};w.matchMedia=()=>({matches:true});global.matchMedia=w.matchMedia;
for(const ext of [".ts",".tsx"])require.extensions[ext]=(m,p)=>m._compile(ts.transpileModule(fs.readFileSync(p,'utf8'),{fileName:p,compilerOptions:{jsx:ts.JsxEmit.ReactJSX,module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022,esModuleInterop:true}}).outputText,p);
const React=require('react'),{createRoot}=require('react-dom/client');
const main=process.cwd()+"/ui/app/";
require.cache[require.resolve(main+'Waves.tsx')]={exports:{__esModule:true,default:()=>null},loaded:true};
const App=require(main+'page.tsx').default;
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
async function until(test){for(let i=0;i<200;i++){if(test())return;await sleep(25)}throw Error('UI timeout')}
async function check(mode){
 const root=createRoot(document.querySelector('#root'));
 const requests=[];
 global.fetch=async(path,opt={})=>{
  if(path==='/api/config')return Response.json({auto:true,local:true,model:'0.5'});
  assert.equal(path,'/api/investigate');
  requests.push([JSON.parse(opt.body).requestId,performance.now()]);
  if(mode==='network' && requests.length===1)throw new Error('offline');
  return Response.json({cause:mode==='rate'?'rate':'queue'},{status:429,headers:{'Retry-After':mode==='long'?'11':'1'}});
 };
 root.render(React.createElement(App));
 const el=s=>document.querySelector(s);
 await until(()=>el('textarea'));
 const t=el('textarea');
 Object.getOwnPropertyDescriptor(w.HTMLTextAreaElement.prototype,'value').set.call(t,'주문 504 조사');
 t.dispatchEvent(new w.Event('input',{bubbles:true}));
 await sleep(80);
 el('form').dispatchEvent(new w.Event('submit',{bubbles:true,cancelable:true}));
 await until(()=>el('[role=alert]'));
 assert.equal(requests.length,['long','rate'].includes(mode)?1:2);
 assert.equal(new Set(requests.map(x=>x[0])).size,1);
 if(requests.length===2)assert.ok(requests[1][1]-requests[0][1]>=980);
 assert.match(el('[role=alert]').textContent,/초 후 다시 시도/);
 root.unmount();
 console.log(mode,requests.length,'OK');
}
(async()=>{for(const mode of ['queue','rate','long','network'])await check(mode);w.close()})().catch(e=>{console.error(e);process.exit(1)});
