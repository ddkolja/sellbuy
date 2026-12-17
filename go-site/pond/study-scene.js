import * as T from 'three'
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js'
import {HDRLoader} from 'three/addons/loaders/HDRLoader.js'
import {KTX2Loader} from 'three/addons/loaders/KTX2Loader.js'
import {MeshoptDecoder} from 'three/addons/libs/meshopt_decoder.module.js'
import {gsap} from 'gsap'
import {ScrollTrigger} from 'gsap/ScrollTrigger'
import {garden} from './garden.js'
import {basin} from './water.js'
const V=(...a)=>new T.Vector3(...a),path='/static/pond/',clamp=T.MathUtils.clamp,smooth=T.MathUtils.smoothstep,lerp=T.MathUtils.lerp
gsap.registerPlugin(ScrollTrigger)
export async function mount(root){
 const host=root.querySelector('.habitat'),chapters=[...root.querySelectorAll('.chapter')],phone=root.querySelector('.flagship')
 const small=matchMedia('(max-width:760px)').matches
 const canvas=document.createElement('canvas'),gl=canvas.getContext('webgl2',{alpha:true,antialias:!small})
 if(!gl)throw Error('WebGL 2')
 const renderer=new T.WebGLRenderer({canvas,context:gl,alpha:true,antialias:!small})
 renderer.shadowMap.enabled=true;renderer.shadowMap.type=T.PCFSoftShadowMap
 renderer.toneMapping=T.ACESFilmicToneMapping;renderer.toneMappingExposure=.92
 const ktx=new KTX2Loader().setTranscoderPath(path).detectSupport(renderer)
 const scene=new T.Scene(),camera=new T.PerspectiveCamera(32,1,.1,45)
 const assets=await Promise.allSettled([
  new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).loadAsync(path+'iris.glb?v=7'),
  new HDRLoader().loadAsync(path+'gallery.hdr'),ktx.loadAsync(path+'foil.ktx2')
 ])
 ktx.dispose()
 const [gltf,env,foil]=assets.map(x=>x.value)
 if(!gltf){env?.dispose();foil?.dispose();renderer.dispose();throw assets[0].reason}
 if(env){env.mapping=T.EquirectangularReflectionMapping;scene.environment=env;scene.environmentIntensity=.71}
 const frog=gltf.scene;scene.add(frog)
 frog.traverse(m=>{
  if(!m.isMesh)return
  m.castShadow=true;m.receiveShadow=true;m.frustumCulled=false
  if(m.material.name==='Crystal'){m.material.transparent=true;m.material.opacity=.8}
 })
 const mixer=new T.AnimationMixer(frog)
 const actions=Object.fromEntries(gltf.animations.map(c=>[c.name,mixer.clipAction(c).play()]))
 if(!actions.Breathe||!actions.Leap){renderer.dispose();throw Error('Missing rig clips')}
 actions.Touch ||= mixer.clipAction(actions.Breathe.getClip().clone()).play()
 actions.Portrait ||= mixer.clipAction(actions.Observe.getClip().clone()).play()
 const leap=actions.Leap;leap.paused=true;leap.setLoop(T.LoopOnce,1);leap.clampWhenFinished=true
 const eyes=['OpticL','OpticR'].map(name=>frog.getObjectByName(name))
 const head=frog.getObjectByName('Skull')
 const sun=new T.DirectionalLight(0xfffdf1,2.72)
 sun.castShadow=true;sun.shadow.mapSize.setScalar(small?512:1024)
 Object.assign(sun.shadow.camera,{left:-3,right:3,bottom:-3,top:3,near:.1,far:16});sun.shadow.camera.updateProjectionMatrix()
 sun.shadow.normalBias=.018;sun.shadow.bias=-.0002
 scene.add(sun,sun.target,new T.HemisphereLight(0xf6fff9,0xc0e5cc,.64))
 const points=chapters.map((_,i)=>V(i%2?-1.93:1.93,0,-5.7*i))
 const water=basin(scene,small),gardenScene=garden(scene,foil,points,small)
 const {pads,satellite}=gardenScene
 const aim=V(),rig=V(),cursor=new T.Vector2(),look=new T.Vector2(),projection=V()
 const ptr=e=>{if(e.pointerType==='mouse')cursor.set(e.clientX/innerWidth-.5,e.clientY/innerHeight-.5)}
 const state={at:0}
 let width,height,mobile,ratio,active=true,dead=false,last=0,t=0,frame=0,raf,previous=0,slow=0
 const restHead=new T.Quaternion()
 let timeline
 let firstHeight
 const resize=()=>{
  firstHeight=chapters[0].offsetHeight
  width=host.clientWidth;height=host.clientHeight
  mobile=width<=760
  camera.aspect=width/height;camera.updateProjectionMatrix()
  ratio=Math.min(devicePixelRatio,mobile?1.35:1.7,Math.sqrt(2950000/(height*width)))
  renderer.setPixelRatio(ratio);renderer.setSize(width,height,false)
  water.target.setSize(Math.round(width*(mobile?.37:.55)),Math.round(height*(mobile?.37:.55)))
  timeline?.scrollTrigger?.kill();timeline?.kill()
  timeline=gsap.timeline({scrollTrigger:{trigger:root,start:'top top+='+document.querySelector('.vh').offsetHeight,end:()=>'+='+(chapters.at(-1).offsetTop-chapters[0].offsetTop),scrub:.38,invalidateOnRefresh:true}})
  state.at=0
  chapters.slice(1).forEach((el,i)=>timeline.to(state,{at:i+1,duration:el.offsetTop-chapters[i].offsetTop,ease:'none'}))
  ScrollTrigger.refresh()
 }
 const modes=['Breathe','Observe','Portrait','Observe','Breathe','Touch','Rest']
 const spans=[4.65,5.8,5.12,5.76,5.55,4.96,4.65]
 const angles=[-1.11,1.08,-1.02,.69,-1.18,.24,-.68]
 function animate(now){
  if(dead||!active||document.hidden)return
  raf=requestAnimationFrame(animate)
  const elapsed=now-last
  if(elapsed<(mobile?31:15))return
  const dt=Math.min(.07,elapsed/1000);last=now;t+=dt;frame++
  slow=elapsed>43?slow+1:Math.max(0,slow-1)
  if(slow>18&&ratio>.81){ratio=Math.max(.78,ratio*.8);renderer.setPixelRatio(ratio);slow=0}
  const a=clamp(state.at,0,6),i=Math.min(5,Math.floor(a)),f=a-i,j=i+1
  const u=smooth(f,.12,.92),air=clamp((u-.22)/.56,0,1),flight=4*air*(1-air),mix=smooth(u,0,.14)*(1-smooth(u,.88,1))
  const travel=smooth(air,0,1)
  const fade=smooth(f,.24,.52)*(1-smooth(f,.53,.76))
  host.style.opacity=1-.12*fade
  for(const [idx,c] of chapters.entries()){
   const delta=Math.abs(idx-a)
   const weight=mobile?1:1-smooth(delta,.3,.475)
   c.style.setProperty('--fade',weight)
   c.style.pointerEvents=weight<.25?'none':''
  }
  rig.lerpVectors(points[i],points[j],travel)
  const towards=a>=previous
  let land=-1
  for(let k=0;k<6;k++){
   const boundary=k+(towards?.678:.362)
   if(towards&&previous<boundary&&a>=boundary)land=k+1
   if(!towards&&previous>boundary&&a<=boundary)land=k
  }
  previous=a
  if(land>=0){
   const p=points[land]
   water.u.hit.value.set(p.x,p.z,t)
   pads[land].userData.landed=t
  }
  for(const [idx,pad] of pads.entries()){
   const age=t-(pad.userData.landed??-10)
   pad.position.y=.018*Math.sin(t*1.6+idx)-.105*Math.sin(age*12)*Math.exp(-age*5)
  }
  frog.position.copy(rig);frog.position.y=.212+lerp(pads[i].position.y,pads[j].position.y,travel)+flight*(mobile?.8:1.44)
  const dir=i%2?1:-1
  frog.rotation.set(-.085*flight,lerp(angles[i],angles[j],travel)+dir*.37*flight,.046*dir*flight)
  for(const name of ['Breathe','Observe','Rest','Portrait','Touch']){
   const w=lerp(+(modes[i]===name),+(modes[j]===name),travel)
   actions[name].setEffectiveWeight((1-mix)*w)
  }
  leap.time=u;leap.setEffectiveWeight(mix)
  head.quaternion.copy(restHead)
  mixer.update(dt)
  restHead.copy(head.quaternion)
  look.lerp(cursor,1-Math.exp(-dt*5))
  head.rotateY(look.x*.32);head.rotateX(look.y*.19)
  const blink=1-.93*Math.exp(-(((t%5.8-4.1)*12)**2))
  for(const eye of eyes){eye.scale.y=blink;eye.rotation.set(look.y*.28,look.x*.4+.042*Math.sin(t*1.9),0)}

  sun.target.position.copy(rig);sun.position.copy(rig).add(V(-3+look.x*2,6,3))
  water.u.clock.value=t;water.u.pad.value.set(rig.x,rig.z)
  const opening=1-smooth(a,.22,.59),hero=1-smooth(a,.16,.48)
  const span=lerp(mobile?Math.max(6.7,5.7/camera.aspect):Math.max(lerp(spans[i],spans[j],travel),8.65/camera.aspect),mobile?Math.max(7,4.55/camera.aspect):Math.max(6.25,8.7/camera.aspect),opening)
  const wide=span*camera.aspect,scale=lerp(.86,Math.min(.78,wide*.087),opening)
  frog.scale.set(scale,scale*.86,scale)
  frog.position.y-=.03
  gardenScene.update(t,a,rig,flight,smooth(actions.Touch.time,0,1.35)*(1-smooth(actions.Touch.time,2.1,3.8)),wide,hero,scale)
  const distance=span/(2*Math.tan(16*Math.PI/180))
  aim.copy(rig)
  aim.x+=lerp(mobile?0:wide*.246*dir*(1-2*travel),-wide*.232,opening)
  aim.y=lerp(mobile?.99+span*.235:1.04,span*(mobile?.205:.253)+.345,opening)+flight*(mobile?.94:.44)
  const pitch=lerp(.34+.096*Math.sin(a*1.41),.245,opening)
  camera.position.set(aim.x+look.x*.23,aim.y+Math.sin(pitch)*distance,aim.z+Math.cos(pitch)*distance)
  camera.lookAt(aim);camera.updateMatrixWorld()
  const width3=Math.min(3.92,wide*.423)
  satellite.position.set(points[0].x-wide*(mobile?.354:.28),.018+.016*Math.sin(t*1.17),-.46)
  satellite.visible=hero>.001
  satellite.scale.set(.535*width3*hero,.92*hero,.39*width3*hero)
  if(hero>0){
   projection.copy(satellite.position);projection.y+=.21;projection.project(camera)
   phone.style.left=(projection.x+1)*width/2+'px'
   phone.style.top=(1-projection.y)*height/2+firstHeight*a+'px'
   phone.style.width=height/span*width3+'px'
   phone.style.opacity=hero
  }
  phone.style.visibility=hero===0?'hidden':''
  if(frame%2||flight>.001)water.reflect(renderer,camera,aim)
  renderer.render(scene,camera)
  if(frame===1){host.append(canvas);root.classList.add('live');resize()}
 }
 function wake(){cancelAnimationFrame(raf);if(active&&!document.hidden)raf=requestAnimationFrame(animate)}
 const observer=new IntersectionObserver(([entry])=>{active=entry.isIntersecting;wake()})
 const size=new ResizeObserver(resize)
 function dispose(){
  if(dead)return
  dead=true;cancelAnimationFrame(raf);observer.disconnect();size.disconnect()
  window.removeEventListener('pointermove',ptr);document.removeEventListener('visibilitychange',wake)
  timeline?.scrollTrigger?.kill();timeline?.kill();mixer.stopAllAction();mixer.uncacheRoot(frog)
  const resources=new Set([env,foil,water.target,sun.shadow])
  scene.traverse(o=>{resources.add(o.geometry);resources.add(o.material);resources.add(o.skeleton);if(o.isInstancedMesh)resources.add(o)})
  resources.forEach(o=>o?.dispose());renderer.dispose()
  for(const c of chapters){c.style.removeProperty("--fade");c.style.pointerEvents=""}host.style.opacity="";canvas.remove();phone.removeAttribute('style');root.classList.remove('live')
 }
 canvas.addEventListener('webglcontextlost',dispose,{once:true})
 observer.observe(root);size.observe(host);size.observe(root)
 window.addEventListener('pointermove',ptr);document.addEventListener('visibilitychange',wake)
 resize();wake();return dispose
}
