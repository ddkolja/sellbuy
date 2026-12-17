import * as T from 'three'
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js'
import {HDRLoader} from 'three/addons/loaders/HDRLoader.js'
import {KTX2Loader} from 'three/addons/loaders/KTX2Loader.js'
import {MeshoptDecoder} from 'three/addons/libs/meshopt_decoder.module.js'
import {gsap} from 'gsap'
import {ScrollTrigger} from 'gsap/ScrollTrigger'
import {basin} from './water.js'
import {pavilion} from './pavilion.js'
const path='/static/pond/',{clamp,smoothstep:smooth,lerp}=T.MathUtils
gsap.registerPlugin(ScrollTrigger)
export async function mount(root){
 const host=root.querySelector('.habitat'),chapters=[...root.querySelectorAll('.chapter')]
 const canvas=document.createElement('canvas'),gl=canvas.getContext('webgl2',{alpha:true,antialias:true})
 if(!gl)throw Error('WebGL 2')
 const renderer=new T.WebGLRenderer({canvas,context:gl,alpha:true,antialias:true})
 const scene=new T.Scene(),camera=new T.OrthographicCamera(-1,1,1,-1,.1,10000)
 const ktx=new KTX2Loader().setTranscoderPath(path).detectSupport(renderer)
 const assets=await Promise.allSettled([
  new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).loadAsync(path+'iris-profile.glb'),
  new HDRLoader().loadAsync(path+'gallery.hdr'),ktx.loadAsync(path+'foil.ktx2'),
  new T.TextureLoader().loadAsync(path+'iris.webp')
 ])
 ktx.dispose()
 const [gltf,env,foil,paint]=assets.map(x=>x.value)
 if(!gltf||!paint){env?.dispose();foil?.dispose();paint?.dispose();renderer.dispose();throw assets.find(a=>a.reason)?.reason}
 if(env){env.mapping=T.EquirectangularReflectionMapping;scene.environment=env;scene.environmentIntensity=.8}
 paint.colorSpace=T.SRGBColorSpace
 paint.anisotropy=Math.min(4,renderer.capabilities.getMaxAnisotropy())
 const frog=gltf.scene;scene.add(frog)
 frog.traverse(m=>{
  if(!m.isMesh)return
  m.frustumCulled=false
  if(m.material.name==='Jade'){
   // Baked iridescent enamel, with a second layer of moving HDR highlights.
   m.material=new T.MeshPhysicalMaterial({color:0x757575,map:paint,emissive:0xffffff,
    emissiveMap:paint,emissiveIntensity:.84,metalness:.45,roughness:.36,clearcoat:.13,clearcoatRoughness:.24,
    envMapIntensity:.35,side:T.DoubleSide})
  }
 })
 const mixer=new T.AnimationMixer(frog)
 const actions=Object.fromEntries(gltf.animations.map(c=>[c.name,mixer.clipAction(c).play()]))
 const leap=actions.Leap;leap.paused=true;leap.setLoop(T.LoopOnce,1);leap.clampWhenFinished=true
 const eyes=['OpticNear','OpticFar'].map(name=>frog.getObjectByName(name))
 const head=frog.getObjectByName('Skull'),restHead=new T.Quaternion()
 const sun=new T.DirectionalLight(0xfffdf1,1.05),fill=new T.HemisphereLight(0xf6fff9,0xc0e5cc,.64)
 const bulb=new T.PointLight(0xbde4d1,0,1800)
 scene.add(sun,sun.target,fill,bulb)
 const water=basin(scene,paint),stages=[2,3].map(i=>pavilion(scene,foil,i))
 const shade=new T.Mesh(new T.PlaneGeometry(1,1),new T.ShaderMaterial({
  transparent:true,depthWrite:false,uniforms:{opacity:{value:1}},
  vertexShader:'varying vec2 v;void main(){v=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
  fragmentShader:'varying vec2 v;uniform float opacity;void main(){gl_FragColor=vec4(.008,.04,.026,opacity*pow(max(0.,1.-length(v*2.-1.)),1.6));}'
 }))
 shade.renderOrder=1;scene.add(shade)
 const cursor=new T.Vector2(),look=new T.Vector2()
 const ptr=e=>{if(e.pointerType==='mouse')cursor.set(e.clientX/innerWidth-.5,e.clientY/innerHeight-.5)}
 const state={at:0},modes=['Breathe','Stretch','Observe','Portrait','Touch','Observe','Rest']
 const names=new Set(modes)
 const focus=root.querySelector('.focus-item')
 const footer=document.querySelector('.vf')
 const handset=matchMedia('(max-aspect-ratio:4/5),(max-width:760px)')
 let width,height,mobile,ratio,active=true,dead=false,last=0,t=0,frame=0,raf,previous=0,slow=0,timeline,points,origin,turn=0
 const resize=()=>{
  width=host.clientWidth;height=host.clientHeight
  mobile=handset.matches
  Object.assign(camera,{left:0,right:width,top:0,bottom:-height})
  camera.updateProjectionMatrix();camera.position.z=4500
  ratio=Math.min(devicePixelRatio,mobile?1.45:1.75,Math.sqrt(2950000/(height*width)))
  renderer.setPixelRatio(ratio);renderer.setSize(width,height,false)
  water.target.setSize(Math.round(width*.44),Math.round(height*.44))
  const panel=root.querySelector('.plate')
  const s=Math.max(panel.offsetWidth/1672,panel.offsetHeight/941)
  const narrow=panel.offsetWidth>width,wide=width/height>=2
  const x=panel.offsetLeft+(panel.offsetWidth-1672*s)*(mobile?1:wide?.75:.92)
  const y=panel.offsetTop+(panel.offsetHeight-941*s)*(mobile?.5:wide?.42:.45)
  origin={x,y,s};water.plane.scale.set(1672*s,941*s,1);water.u.matte.value=+(mobile||narrow)
  points=chapters.map((el,k)=>{
   const top=el.offsetTop
   if(!k)return {top,x:x+1250*s,y:y+660*s,w:750*s}
   const world=el.querySelector('.world')
   if(world){
    const l=world.offsetWidth
    return {top,x:world.offsetLeft+l*([0,.565,0,0,.49,.59,.444][k]),y:top+world.offsetTop+l*([0,.79,0,0,.818,.747,.746][k]),w:l*([0,.58,0,0,.46,.54,.47][k])}
   }
   const r=el.offsetHeight
   return {top,x:width*(mobile?.762:k===2?.844:.411),y:top+r*(mobile?.843:.763),w:Math.min(width*(mobile?.37:.213),height*.47)}
  })
  timeline?.scrollTrigger?.kill();timeline?.kill()
  previous=-1; state.at=0
  timeline=gsap.timeline({scrollTrigger:{trigger:root,start:'top top',end:()=>'+='+points.at(-1).top,scrub:true,invalidateOnRefresh:true}})
  points.slice(1).forEach((p,i)=>timeline.to(state,{at:i+1,duration:p.top-points[i].top,ease:'none'}))
  ScrollTrigger.refresh()
 }
 const color=new T.Color(),light=chapters[3],selection=chapters[2]
 const lamp=light.querySelector('input')
 function animate(now){
  if(dead||!active||document.hidden)return
  raf=requestAnimationFrame(animate)
  const elapsed=now-last
  if(elapsed<(mobile?30:15))return
  const dt=Math.min(.07,elapsed/1000);last=now;t+=dt;frame++
  slow=elapsed>43?slow+1:Math.max(0,slow-1)
  if(slow>18&&ratio>.81){ratio=Math.max(.78,ratio*.8);renderer.setPixelRatio(ratio);slow=0}
  const a=clamp(state.at,0,6),i=Math.min(5,Math.floor(a)),f=a-i,j=i+1
  const p=points[i],q=points[j]
  // Contact follows the moving shelf, including the narrower mobile framing.
  const takeoff=.19, touchdown=clamp((q.y-q.top)/height+.074,.81,.975)
  const air=clamp((f-takeoff)/(touchdown-takeoff),0,1)
  let u=f<takeoff?.22*smooth(f,.025,takeoff):f<touchdown?.22+.59*air:.81+.19*smooth(f,touchdown,1)
  const flight=4*air*(1-air)
  const travel=smooth(air,0,1)
  const scroll=lerp(p.top,q.top,f)
  if(previous!==a||frame===1){
   if(focus){
    focus.style.opacity=1-smooth(a,.20,.43)
    focus.style.visibility=a>=.43?'hidden':''
   }
   for(let k=1;k<chapters.length;k++){
    const arrival=mobile?smooth(a-k,-.312,-.158):1
    const copy=chapters[k].querySelector('.copy')
    copy.style.setProperty('--arrival',arrival)
    copy.style.pointerEvents=arrival<.35?'none':''
    copy.style.setProperty('--rise',mobile?-Math.max(0,Math.min(.235,k-a-.055))*height+'px':'0px')
   }
  }
  camera.position.y=-scroll
  camera.updateMatrixWorld()
  const previousFrame=previous,towards=a>=previous
  let land=-1
  for(let k=0;k<6;k++){
   const next=points[k+1]
   const boundary=k+(towards?clamp((next.y-next.top)/height+.074,.81,.975):takeoff)
   if(previous>=0&&towards&&previous<boundary&&a>=boundary)land=k+1
   if(!towards&&previous>boundary&&a<=boundary)land=k
  }
  previous=a
  if(land>=0){
   const b=points[land]
   b.hit=t
   if(!land)water.u.hit.value.set((b.x-origin.x)/origin.s,(b.y-origin.y)/origin.s,t)
   const shelf=chapters[land].querySelector('.world')
   shelf?.animate([{translate:'0 0'},{translate:'0 7px',offset:.27},{translate:'0 -2px',offset:.65},{translate:'0 0'}],{duration:570,easing:'ease-out'})
  }
  function bob(point){const age=t-(point.hit??-10);return 9*Math.sin(age*10)*Math.exp(-age*4)}
  const baseline=lerp(p.y+bob(p),q.y+bob(q),travel)
  const w=lerp(p.w,q.w,travel)*(1-flight*(mobile?.53:.19))
  const lift=height*(mobile?.205:.18)+.05*w
  const arc=lerp(p.y+bob(p)-p.top-(q.top-p.top)*takeoff,
    q.y+bob(q)-p.top-(q.top-p.top)*touchdown,air)-lift*flight
  const screenY=f<=takeoff||f>=touchdown?baseline-scroll:arc
  const x=clamp(lerp(lerp(p.x,q.x,travel)-flight*width*.058,width*.79,mobile?flight*.88:0),.49*w,width-(.51+.46*flight)*w)
  frog.position.set(x,-scroll-screenY,400)
  frog.rotation.set(.04*flight,.115*flight+.041*look.x,.042*flight*(air*2-1))
  frog.scale.setScalar(w/3)
  // The last platform scrolls away with the page. Keep the same canvas in
  // viewport space for the launch, including when a tall footer fills the screen.
  const leaving=footer && a===6 && window.scrollY>q.top
  if(leaving){
   if(!canvas.style.position||canvas.style.height!==height+"px")canvas.style.cssText=`position:fixed;top:0;left:0;height:${height}px`
   const span=Math.max(1,document.documentElement.scrollHeight-innerHeight-q.top)
   const progress=clamp((window.scrollY-q.top)/span,0,1)
   const launch=clamp((baseline-q.top-.53*innerHeight)/span,.16,.32)
   const jump=clamp((progress-launch)/(1-launch),0,1)
   // Blend Rest into the existing compression and extension. Stop the clip
   // in flight, with the entire skeleton below the viewport.
   u=jump>0?.22+.46*jump:.22*smooth(progress,0,launch)
   const startY=baseline-q.top-launch*span
   const y=jump>0?lerp(startY,height+.78*w,jump*jump)-height*(mobile?.94:.64)*jump*(1-jump):baseline-q.top-progress*span
   frog.position.set(lerp(x,mobile?.085*width:-.38*w,jump),-scroll-y,400)
   frog.rotation.z=.12*Math.sin(Math.PI*jump)*(2*jump-1)
   frog.scale.multiplyScalar(1-.14*Math.sin(Math.PI*jump))
  }else if(canvas.style.position)canvas.style.cssText=''
  const mix=smooth(u,0,.14)*(1-smooth(u,.88,1))
  for(const name of names){
   const weight=lerp(+(modes[i]===name),+(modes[j]===name),travel)
   actions[name].setEffectiveWeight((1-mix)*weight)
  }
  leap.time=u;leap.setEffectiveWeight(mix)
  head.quaternion.copy(restHead);mixer.update(dt);restHead.copy(head.quaternion)
  look.lerp(cursor,1-Math.exp(-dt*5))
  head.rotateZ(look.y*.095);head.rotateY(look.x*.095)
  const blink=1-.92*Math.exp(-(((t%5.8-4.1)*12)**2))
  for(const eye of eyes)eye.scale.y=blink
  sun.target.position.copy(frog.position);sun.position.copy(frog.position).add(new T.Vector3(-300+look.x*800,620,450))
  const slot=+(selection.dataset.slide||0)
  turn=lerp(turn,slot*1.14,1-Math.exp(-dt*5))
  for(const [id,stage] of stages.entries()){
   const k=id+2,b=points[k],root=stage.root
   root.visible=Math.abs(a-k)<1
   if(!root.visible){if(id)bulb.intensity=0;continue}
   const power=id?(lamp?.value??65)/100:.4
   color.set(id?'rgb('+(light.style.getPropertyValue('--tint')||'136 210 182').split(' ').join(',')+')':['#86bda4','#a6c8e2','#e1bf87'][slot%3])
   root.position.set(width*(mobile?.5:id?.25:.688),-b.y-bob(b),-300)
   root.scale.setScalar(Math.min(width*(mobile?.96:.61),height*1.19))
   stage.handset(mobile)
   stage.update(t,look,color,power,id?Number(light.dataset.slide||0)*.06:turn)
   if(id){
    bulb.color.copy(color);bulb.position.set(root.position.x,-b.y+height*.31,200)
    bulb.intensity=power*220000*(1-smooth(Math.abs(a-k),.1,.65))
   }
  }
  shade.visible=mix<.99
  shade.material.uniforms.opacity.value=.57*(1-mix)
  shade.position.set(x,-baseline-.019*w+(leaving?window.scrollY-q.top:0),90);shade.scale.set(w*1.17,w*.19,1)
  water.plane.visible=a<.84
  water.u.opacity.value=1-smooth(a,.46,.815)
  if(water.plane.visible){
   const {x,y,s}=origin
   water.plane.position.set(x+s*836,-y-s*470.5-bob(p),-950)
   if(i===0&&previousFrame<takeoff&&f>=takeoff)water.u.hit.value.set((p.x-origin.x)/s,(p.y-origin.y)/s,t)
   water.u.clock.value=t;water.u.size.value.set(canvas.width,canvas.height)
   water.u.level.value=1-(y+755*s-scroll)/height
   if(frame%2||flight>.001)water.reflect(renderer,camera)
  }
  renderer.render(scene,camera)
  if(frame===1){host.append(canvas);root.classList.add('live')}
 }
 function wake(){cancelAnimationFrame(raf);if(active&&!document.hidden)raf=requestAnimationFrame(animate)}
 const visible=new Set()
 const observer=new IntersectionObserver(entries=>{
  for(const entry of entries){
   if(entry.isIntersecting)visible.add(entry.target)
   else visible.delete(entry.target)
  }
  active=visible.size>0;wake()
 })
 const size=new ResizeObserver(resize)
 function dispose(){
  if(dead)return
  dead=true;cancelAnimationFrame(raf);observer.disconnect();size.disconnect()
  window.removeEventListener('pointermove',ptr);document.removeEventListener('visibilitychange',wake)
  timeline?.scrollTrigger?.kill();timeline?.kill();mixer.stopAllAction();mixer.uncacheRoot(frog)
  const resources=new Set([env,foil,paint,water.target])
  scene.traverse(o=>{resources.add(o.geometry);resources.add(o.material);resources.add(o.skeleton)})
  resources.forEach(o=>o?.dispose());renderer.dispose()
  canvas.remove();root.classList.remove('live')
  if(focus)focus.removeAttribute('style')
  for(const copy of root.querySelectorAll('.copy')){
   copy.style.pointerEvents='';copy.style.removeProperty('--arrival');copy.style.removeProperty('--rise')
  }
 }
 canvas.addEventListener('webglcontextlost',dispose,{once:true})
 if(footer)observer.observe(footer)
 observer.observe(root);size.observe(host);size.observe(root);chapters.forEach(c=>size.observe(c))
 window.addEventListener('pointermove',ptr);document.addEventListener('visibilitychange',wake)
 resize();wake();return dispose
}
