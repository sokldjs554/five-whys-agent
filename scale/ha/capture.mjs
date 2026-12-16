// Public pages only, in a new anonymous context. No requests to the model, admin or participants.
import {chromium} from 'playwright'
import assert from 'node:assert/strict'
const origin='https://five-whys-ai.ykh13571.chatgpt.site'
const browser=await chromium.launch()
try {
 for(const width of [390,1440]){
  const ctx=await browser.newContext({viewport:{width,height:width===390?844:1040},locale:'ko-KR',serviceWorkers:'block',extraHTTPHeaders:{'x-fw-traffic':'automation'}})
  const page=await ctx.newPage()
  const errors=[]
  page.on('pageerror',err=>errors.push(err.name))
  await page.route('**/*',async route=>{
    const req=route.request(),url=new URL(req.url())
    if(req.method()!=='GET'||url.origin!==origin||
       (url.pathname.startsWith('/api/')&&!['/api/config','/api/session','/api/availability','/api/study','/api/examples/qwen-after-reply-0'].includes(url.pathname)))return route.abort()
    return route.continue()
  })
  for(const [tag,path,selector] of [['home','/','.learnNav'],['intro','/participate','.studygo'],['practice','/practice','#hypothesis'],['record','/#examples/qwen-after-reply-0','text=customer_ref']]){
   const r=await page.goto(origin+path)
   assert.equal(r.status(),200)
   await page.locator(selector).first().waitFor({timeout:12000})
   await page.evaluate(()=>document.fonts.ready)
   if(tag==='practice'){
    await page.fill('#hypothesis','배포 이후 조회 시간이 늘었는지 확인해 보겠습니다.')
    await page.locator('.practice .studygo').click()
    await page.locator('.compare').waitFor()
   }
   assert.equal(await page.locator('.pass').count(),0)
   const layout=await page.evaluate(()=>[document.body.scrollWidth,innerWidth])
   console.log(tag,width,layout)
   await page.screenshot({path:'screens/'+tag+'-'+width+'.png',fullPage:tag!=='record'})
   assert.ok(layout[0]<=layout[1]+1)
  }
  assert.deepEqual(errors,[])
  await ctx.close()
 }
}finally{await browser.close()}
