const root=document.querySelector('.journey')
const motion=matchMedia('(prefers-reduced-motion: reduce)')
let stop,loading=false,hidden=false
const count=document.querySelector('#cart-count')
const updateCount=()=>{count.hidden=count.textContent==='0'}
new MutationObserver(updateCount).observe(count,{childList:true})
updateCount()
const nav=()=>root.classList.toggle('away',scrollY>34)
window.addEventListener('scroll',nav,{passive:true})
nav()
root.classList.add('enhanced')
for(const section of root.querySelectorAll('.showcase')){
 const slides=[...section.querySelectorAll('.slide')]
 if(!slides.length)continue
 let current=0
 const controls=section.querySelector('.controls')
 function select(i,step){
  current=(i+slides.length)%slides.length
  section.dataset.slide=current
  section.style.setProperty('--tone',['191 220 202','177 206 222','221 213 182'][current%3])
  slides.forEach((s,j)=>{s.hidden=j!==current})
  const active=slides[current]
  if(step&&!motion.matches){
   const ease={duration:680,easing:'cubic-bezier(.16,.76,.25,1)'}
   active.querySelector('img').animate([{opacity:0,transform:'perspective(800px) translateX('+step*50+'%) rotateY('+step*68+'deg) scale(.5)'},{opacity:1,offset:.46},{}],ease)
   active.querySelector('.model').animate([{opacity:0,transform:'translateY(14px)'},{}],ease)
   if(section.id==='selection'){
    const wipe=document.createElement('i')
    wipe.className='wash'
    section.prepend(wipe)
    wipe.animate([{clipPath:'circle(0% at 70% 55%)',opacity:1},{clipPath:'circle(72% at 70% 55%)',opacity:0}],ease).onfinish=()=>wipe.remove()
   }
  }
 }
 select(0,0)
 if(controls){
  controls.hidden=false
  for(const button of controls.children)button.onclick=()=>select(current+(+button.dataset.step),+button.dataset.step)
  section.onkeydown=e=>{
   if(e.target.matches('input')||!['ArrowRight','ArrowLeft'].includes(e.key))return
   const focused=e.target.closest('.slide'),step=e.key==='ArrowRight'?1:-1
   select(current+step,step)
   if(focused)slides[current].focus({preventScroll:true})
  }
 }
 let startX,startY
 section.addEventListener('touchstart',e=>{startX=e.target.closest('.device')?e.touches[0].clientX:null;startY=e.touches[0].clientY},{passive:true})
 section.addEventListener('touchend',e=>{
  if(startX==null||slides.length<2)return
  const dx=startX-e.changedTouches[0].clientX
  if(Math.abs(dx)>Math.max(45,Math.abs(startY-e.changedTouches[0].clientY)*1.5))select(current+Math.sign(dx),Math.sign(dx))
  startX=null
 },{passive:true})
 section.onpointermove=e=>{
  if(motion.matches||e.pointerType!=='mouse')return
  const r=section.getBoundingClientRect()
  section.style.setProperty('--ry',((e.clientX-r.left)/r.width-.5)*23+'deg')
  section.style.setProperty('--rx',(.5-(e.clientY-r.top)/r.height)*16+'deg')
 }
 const lamp=section.querySelector('.lighting')
 if(lamp){
  lamp.hidden=false
  const slider=lamp.querySelector('input')
  slider.oninput=()=>section.style.setProperty('--power',slider.value/100)
  for(const btn of lamp.querySelectorAll('button')){
   btn.style.setProperty('--chip',btn.dataset.color)
   btn.onclick=()=>{
    section.style.setProperty('--tint',btn.dataset.color)
    lamp.querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',String(b===btn)))
   }
  }
 }
}
async function start(){
 if(hidden||motion.matches||loading||stop||!window.WebGL2RenderingContext)return
 loading=true
 try{
  const module=await import('./scene.js?v=14')
  if(!hidden&&!motion.matches)stop=await module.mount(root)
  if(hidden||motion.matches)finish()
 }catch(error){console.warn('Режим без 3D',error)}
 finally{loading=false}
}
function finish(){stop?.();stop=null;root.classList.remove('live')}
motion.addEventListener('change',()=>motion.matches?finish():start())
window.addEventListener('pagehide',()=>{hidden=true;finish()})
window.addEventListener('pageshow',()=>{hidden=false;start()})
start()
