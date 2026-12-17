import {chromium,firefox,webkit} from 'playwright'
import assert from 'node:assert/strict'
const origin='http://127.0.0.1:'+(process.env.POND_PORT||'8150')
export async function test(page){
 const errors=[]
 await page.route('**/api/site/order',r=>new URL(r.request().url()).origin===origin?r.continue():r.abort())
 page.on('pageerror',e=>errors.push(e.message))
 page.on('console',m=>{if(m.text().includes('Shader Error'))errors.push(m.text())})
 const visit=async path=>{
   const res=await page.goto(origin+path,{waitUntil:'domcontentloaded'})
   assert.equal(res.status(),200)
   assert.equal(await page.evaluate(()=>document.body.scrollWidth<=innerWidth),true,path)
 }
 const el=s=>page.locator(s).first()
 const mode=page.viewportSize().width
 await visit('/')
 await el('.journey.live canvas').waitFor({timeout:15000})
 await page.evaluate(()=>window.initialCanvas=document.querySelector('canvas'))
 const result=await page.evaluate(()=>({dom:performance.getEntriesByType('navigation')[0].domContentLoadedEventEnd,resources:performance.getEntriesByType('resource').filter(r=>r.name.includes('pond/')).map(r=>[r.name.split('/').pop(),r.transferSize])}))
 for(const pos of [0,.28,.52,.78,1,2,3,4,5,6,4,1,.48,0]){
   await page.evaluate(pos=>{const sections=document.querySelectorAll('.chapter'),k=Math.floor(pos);window.scrollTo(0,sections[k].offsetTop+sections[k].offsetHeight*(pos-k))},pos)
   await page.waitForTimeout(510)
   assert.ok(await page.evaluate(()=>document.querySelector('canvas')===window.initialCanvas))
 }
 for(const selector of ['#selection','#light']){
  const viewed=el(selector+' .slide:visible')
  const initial=await viewed.getAttribute('href')
  assert.ok(initial.startsWith('/product/'))
  await el(selector+' [data-step="1"]').click()
  assert.notEqual(await viewed.getAttribute('href'),initial)
  await el(selector+' [data-step="-1"]').click()
  assert.equal(await viewed.getAttribute('href'),initial)
 }
 await el('#light .lighting button:nth-of-type(2)').click()
 assert.equal(await el('#light .lighting [aria-pressed=true]').getAttribute('data-color'),'244 198 127')
 await el('#light .lighting input').press('End')
 assert.equal(await el('#light .lighting input').inputValue(),'100')
 for(const url of await page.locator('.slide,.focus-item').evaluateAll(a=>a.map(el=>el.href))){
  assert.equal(new URL(url).origin,origin)
  assert.equal((await page.request.get(url)).status(),200)
 }
 await page.emulateMedia({reducedMotion:'reduce'})
 await el('canvas').waitFor({state:'detached'})
 await page.reload({waitUntil:'domcontentloaded'})
 assert.equal(await page.locator('canvas').count(),0)
 assert.equal(await page.evaluate(()=>performance.getEntriesByType('resource').some(r=>r.name.includes('iris-profile.glb'))),false)
 await el('.opening .enter').click()
 await el('#search').fill('iPhone 17')
 await el('[name=cat]').selectOption({label:'Телефоны'})
 await el('[name=brand]').selectOption('Apple')
 await el('[name=available]').check()
 await el('.catalog-filters button').click()
 await page.waitForURL(/available=1/)
 assert.ok(page.url().includes('brand=Apple'))
 if(await el('.model-card').count()){
   assert.equal(await page.locator('.model-variants [data-price="0"]').count(),0)
 }
 await visit('/catalog/?q=iPhone+17&brand=Apple')
 await el('.quick summary').click()
 await el('.model-variants input').fill('sage 256')
 assert.ok((await el('.site-variant:not([hidden]) a').innerText()).includes('Sage'))
 await visit('/product/iphone-17-256gb-black-sim-esim/')
 const id=()=>el('.product-info .site-add').getAttribute('data-id')
 const first=await id()
 const photo=await el('#zoom img').getAttribute('src')
 await el('#zoom').click()
 await el('dialog button').click()
 for(const value of ['Sage','512GB','eSIM']){
   await page.getByRole('link',{name:value,exact:true}).click()
   assert.ok((await el('h1').innerText()).includes(value))
 }
 assert.notEqual(await id(),first)
 assert.notEqual(await el('#zoom img').getAttribute('src'),photo)
 const last=await id()
 await el('.site-add').click()
 await el('.vh__cart').click()
 await el('.site-cart-row input').fill('2')
 await el('.site-cart-row input').press('Tab')
 assert.equal(await el('#cart-count').innerText(),'2')
 for(const delivery of ['courier','taxi','pickup','cdek']){
   await page.locator('[value="'+delivery+'"] + span').click()
   assert.equal(await el('[name=delivery_address]').evaluate(e=>e.required),delivery!=='pickup')
 }
 await el('[name=customer_name]').fill('Тест витрины')
 await el('[name=customer_phone]').fill('+7 000 000 00 00')
 await el('[name=delivery_address]').fill('Тестовый адрес')
 assert.equal(new URL(page.url()).origin,origin)
 const response=page.waitForResponse(r=>r.url()===origin+'/api/site/order')
 await el('#site-order-form button').click()
 const res=await response
 const payload=res.request().postDataJSON()
 assert.equal(payload.items[0].id,+last);assert.equal(payload.items[0].quantity,2)
 const order=await res.json()
 assert.ok(order.ok)
 assert.equal((await (await page.request.post(origin+'/api/site/order',{data:payload})).json()).order_id,order.order_id)
 await page.getByText('Корзина пока пуста.').waitFor()
 for(const p of ['/about/','/delivery/','/contacts/','/catalog/','/catalog/?q=zzzzzzzzzzz'])await visit(p)
 await page.emulateMedia({reducedMotion:'no-preference'})
 await page.addInitScript(()=>{Object.defineProperty(window,'WebGL2RenderingContext',{value:undefined})})
 await visit('/')
 await page.waitForTimeout(500)
 assert.equal(await page.locator('canvas').count(),0)
 assert.ok(await el('.opening .enter').isVisible())
 assert.deepEqual(errors,[])
 return {mode,first,last,result,order}
}
for(const name of process.argv.slice(2)){
 const browser=await ({chromium,firefox,webkit})[name].launch(name==='chromium'?{channel:'chrome'}:{})
 try{
  for(const [width,height] of [[1366,800],[390,844]]){
   const page=await browser.newPage({viewport:{width,height}})
   try{console.log(name,JSON.stringify(await test(page)))}finally{await page.close()}
  }
 }finally{await browser.close()}
}
