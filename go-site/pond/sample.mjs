// Local QA input only. Read public, paginated catalog HTML, never send a request form.
import {chromium} from 'playwright'
import {writeFileSync} from 'node:fs'
const browser=await chromium.launch({channel:'chrome'})
try{
const page=await browser.newPage()
const base='https://verandaby.shop'
await page.route('**/*',r=>r.request().resourceType()==='document'&&r.request().url().startsWith(base+'/')?r.continue():r.abort())
const visit=async path=>{const r=await page.goto(base+path,{waitUntil:'domcontentloaded'});if(!r.ok())throw Error(path)}
const items=[],pages=[]
for(let i=1;i<=100;i++){
  await visit(i===1?'/catalog/':'/catalog/?catalog_page='+i)
  const rows=await page.locator('.model-card').evaluateAll(cards=>cards.flatMap(c=>{
    const [category]=[c.closest('section').querySelector('h2').textContent]
    const model=c.querySelector('strong').textContent,brand=c.querySelector('small').textContent.split(' · ')[0]
    return [...c.querySelectorAll('.site-variant')].map((v,i)=>{
      const {id,name,price}=v.querySelector('button').dataset
      return {id:+id,title:name,category,brand,model,price:+price,slug:v.querySelector('a').pathname.split('/')[2],photos:i===0&&c.querySelector('img')?[c.querySelector('img').src]:[]}
    })
  }))
  items.push(...rows)
  console.log(i,items.length)
  if(!await page.locator('.catalog-load-more').count())break
}
for(const slug of ['about','delivery','contacts']){
  await visit('/'+slug+'/')
  pages.push({slug,title:(await page.title()).split(' — ')[0],html:await page.locator('main').evaluate(el=>el.outerHTML)})
}
await visit('/')
const featured=await page.locator('.hm-card[href^="/product/"]').evaluateAll(list=>list.map(x=>x.pathname.split('/')[2]))
for(const item of items.filter(x=>featured.includes(x.slug)||x.model==='iPhone 17')){
  await visit('/product/'+item.slug+'/')
  item.description=await page.locator('.site-product__description').innerHTML()
  item.photos=await page.locator('.site-product__image img').evaluateAll(a=>a.map(x=>x.src))
}
writeFileSync('.sample.json',JSON.stringify({items,pages,at:Math.floor(Date.now()/1000)}))
}finally{await browser.close()}
