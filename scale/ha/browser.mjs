import {createRequire} from 'node:module'
const {chromium}=createRequire(import.meta.url)('playwright')
const browser=await chromium.launch()
try{
 for(const width of [390,1440]){
  const context=await browser.newContext({viewport:{width,height:width===390?844:1024},serviceWorkers:'block',locale:'ko-KR'})
  const page=await context.newPage()
  const errors=[]
  page.on('pageerror',e=>errors.push(e.message.slice(0,180)))
  let cookie=''
  await page.route('**/*',async route=>{
    const req=route.request()
    const url=new URL(req.url())
    if(url.origin!=='https://lab.invalid')return route.abort()
    const headers={'content-type':'application/json',cookie}
    if(url.pathname.startsWith('/api/admin/')||url.pathname==='/api/metrics'){
      headers['oai-authenticated-user-email']=env.OWNER_EMAIL
      headers['oai-authenticated-user-id']='synthetic'
    }
    const res=await worker.fetch(new Request(url,{headers,method:req.method(),body:req.postData()||undefined}),env,{waitUntil(){}})
    if(res.headers.has('set-cookie'))cookie=res.headers.get('set-cookie').split(';')[0]
    const responseHeaders=Object.fromEntries(res.headers)
    delete responseHeaders['set-cookie']
    await route.fulfill({status:res.status,headers:responseHeaders,body:Buffer.from(await res.arrayBuffer())})
  })
  page.setDefaultTimeout(15000)
  const noScroll=async()=>{const spill=await page.evaluate(()=>[document.body.scrollWidth,innerWidth,...Array.from(document.querySelectorAll("*")).filter(el=>el.getBoundingClientRect().right>innerWidth+1&&el.clientWidth).filter(el=>el.checkVisibility()).slice(0,45).map(el=>[el.tagName,el.className,el.parentElement.className,el.getBoundingClientRect().right,el.clientWidth])]);console.log("layout",JSON.stringify(spill));assert.ok(spill[0]<=spill[1]+1)}
  try{
    await page.goto('https://lab.invalid/practice')
    await page.locator('.practice .levels').waitFor()
    await page.evaluate(()=>document.fonts.ready)
    await noScroll()
    await page.locator('#hypothesis').fill('배포 이후 느려진 조회가 원인인지 비교합니다.')
    await page.locator('.practice .studygo').click()
    await page.locator('.practice .compare').waitFor()
    assert.match(await page.locator('.practice .compare a').first().getAttribute('href'),/examples\/qwen-after-reply-0/)
    await noScroll()
    await page.screenshot({path:process.env.SHOTS+'/practice-'+width+'.png',fullPage:true})
    await page.locator('.practice .compare .studygo').click()
    await page.getByText(/다른 시작점/).waitFor()
    await page.reload()
    await page.getByText(/완료 1건/).waitFor()
    assert.equal(await page.locator('#hypothesis').inputValue(),'')
    await page.goto('https://lab.invalid/participate')
    await page.locator('.studygo').waitFor()
    await page.evaluate(()=>document.fonts.ready)
    await noScroll()
    assert.equal(await page.locator('.studygo').isDisabled(),true)
    await page.screenshot({path:process.env.SHOTS+'/invite-'+width+'.png',fullPage:true})
    await page.locator('input[type=checkbox]').check()
    await page.locator('.studygo').click()
    await page.locator('.pass').waitFor()
    await page.reload()
    await page.locator('.pass').waitFor()
    await page.locator('.studygo').click()
    await page.locator('.enrolled').waitFor()
    await page.locator('textarea').first().fill('추천 모델 지연 원인은?')
    await page.locator('textarea').first().press('Enter')
    await page.waitForURL('**/#run/*')
    await page.goto('https://lab.invalid/?admin=1')
    await page.locator('.fieldPanel .fscores').waitFor()
    await page.evaluate(()=>document.fonts.ready)
    await noScroll()
    assert.ok((await page.locator('.fieldPanel .fscores').innerText()).includes('접수한 질문'))
    await page.locator('.fieldPanel').evaluate(el=>{const b=document.createElement('p');b.innerText='격리 화면 검사 · 합성 데이터 · SQLite';b.style='color:#a4baff;margin:0 0 15px';el.prepend(b)})
    await page.locator('.fieldPanel').screenshot({path:process.env.SHOTS+'/panel-'+width+'.png'})
    await page.getByLabel('관측 출처').selectOption('concurrent')
    await page.locator('.fieldzero').waitFor()
    await page.goto('https://lab.invalid/participate')
    await page.locator('button.endstudy').click()
    await page.getByRole('status').waitFor()
    await page.goto('https://lab.invalid/participate?group=1')
    await page.getByText(/동시 접속 실험/).first().waitFor()
    assert.deepEqual(errors,[])
    console.log('Verified participation through dashboard',width)
  }catch(e){console.error('Stage',page.url().split('#')[0],errors);throw e}
  finally{await context.close()}
 }
}finally{await browser.close()}
