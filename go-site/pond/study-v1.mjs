// Cyber Pond • articulated tree frog. +Z is the nose, Y is up. Bind pose in pond units.
import * as T from 'three'
import {mergeGeometries} from 'three/addons/utils/BufferGeometryUtils.js'
import {GLTFExporter} from 'three/addons/exporters/GLTFExporter.js'
import {NodeIO} from '@gltf-transform/core'
import {ALL_EXTENSIONS} from '@gltf-transform/extensions'
import {meshopt} from '@gltf-transform/functions'
import {MeshoptEncoder} from 'meshoptimizer'
globalThis.FileReader=class {async readAsArrayBuffer(b){this.result=await b.arrayBuffer();this.onloadend()}}
const V=(...a)=>new T.Vector3(...a), pi=Math.PI, bones=[], parts=new Map(),scene=new T.Scene()
function bone(name,parent,...p){
 const b=new T.Bone()
 b.name=name;b.world=V(...p);b.position.copy(b.world)
 if(parent)b.position.sub(parent.world)
 ;(parent||scene).add(b);bones.push(b);return b
}
function finish(name,color,metalness,roughness,emissive=0){
 const mat=new T.MeshStandardMaterial({name,color,metalness,roughness,emissive})
 parts.set(mat,[]);return mat
}
const jade=finish('Jade',0x096048,.79,.32),forest=finish('Ceramic',0x041c18,.54,.25),
 satin=finish('Porcelain',0x859e89,.66,.36),steel=finish('Titanium',0x849b98,.88,.29),
 gold=finish('Iris',0xd3a660,.71,.3),black=finish('Lens',0x020b0b,.22,.11),
 light=finish('Diode',0xabffcb,.25,.18,0x257255),glass=finish('Crystal',0x118369,.5,.18)
function add(b,m,g,blend){
 const n=g.attributes.position.count,i=new Uint16Array(n*4),w=new Float32Array(n*4)
 for(let k=0;k<n;k++){
  const t=blend?blend(g.attributes.position.getY(k)):0
  i[4*k]=bones.indexOf(b);w[4*k]=1-t
  if(t){i[4*k+1]=bones.indexOf(b.parent);w[4*k+1]=t}
 }
 g.setAttribute('skinIndex',new T.BufferAttribute(i,4));g.setAttribute('skinWeight',new T.BufferAttribute(w,4))
 parts.get(m).push(g)
}
function oval(b,m,p,s,rot=[0,0,0],n=20,warp,blend){
 const g=new T.SphereGeometry(1,n,n*.65|0)
 if(warp){let a=g.attributes.position;for(let i=0;i<a.count;i++)a.setXYZ(i,...warp(a.getX(i),a.getY(i),a.getZ(i)));g.computeVertexNormals()}
 g.scale(...s).applyQuaternion(new T.Quaternion().setFromEuler(new T.Euler(...rot))).translate(...p);add(b,m,g,blend)
}
function ring(b,m,p,r,t,rot=[0,0,0]){
 add(b,m,new T.TorusGeometry(r,t,8,36).applyQuaternion(new T.Quaternion().setFromEuler(new T.Euler(...rot))).translate(...p))
}
function line(b,m,p,r){
 add(b,m,new T.TubeGeometry(new T.CatmullRomCurve3(p.map(v=>V(...v))),p.length*3,r,7,false))
}
function limb(b,m,p,q,w,d=w){
 const dir=V(...q).sub(V(...p)),len=dir.length()
 const g=new T.SphereGeometry(1,20,16),a=g.attributes.position
 for(let k=0;k<a.count;k++){const y=a.getY(k);a.setXYZ(k,a.getX(k)*(1-.23*y),y,a.getZ(k)*(1-.23*y))}
 g.computeVertexNormals()
 g.scale(w,len*.56,d).applyQuaternion(new T.Quaternion().setFromUnitVectors(V(0,1,0),dir.normalize())).translate(...V(...q).lerp(V(...p),.5).toArray());add(b,m,g)
}
const body=bone('Spine',null,0,.54,-.27),head=bone('Skull',body,0,1.05,.17)
oval(body,forest,[0,.73,-.22],[.74,.61,1.04],[-.38,0,0],36)
oval(body,jade,[0,.86,-.37],[.72,.53,.98],[-.47,0,0],36)
oval(head,satin,[0,.81,.39],[.62,.49,.45],[-.22,0,0],36,null,y=>T.MathUtils.clamp((1.12-y)*1.4,0,1))
oval(head,satin,[0,1.06,.53],[.85,.263,.69],[0,0,0],40)
oval(head,forest,[0,1.16,.52],[.943,.26,.78],[0,0,0],40)
oval(head,jade,[0,1.34,.48],[.96,.412,.85],[0,0,0],48,(x,y,z)=>[x*(1-.12*y),y<0?y*.56:y,z*(1-.06*y)])
// Split upper lip and tapered muzzle
const smile=Array.from({length:29},(_,i)=>{let a=(i/28-.5)*2.65;return [.925*Math.sin(a),1.155+.071*Math.sin(a)**2,.496+.805*Math.cos(a)]})
line(head,black,smile,.019)
line(head,steel,smile.map(([x,y,z])=>[x,y-.027,z-.005]),.008)
for(const s of [-1,1]){
 const key=s>0?'R':'L',x=.563*s
 oval(head,forest,[s*.207,1.455,1.253],[.049,.025,.024],[-.42,0,-s*.4],16)
 oval(head,jade,[x,1.525,.46],[.38,.331,.465],[.05,0,-s*.21],32)
 const center=[.66*s,1.567,.733],yaw=.69*s
 const axis=t=>[center[0]+t*Math.sin(yaw),center[1],center[2]+t*Math.cos(yaw)]
 oval(head,forest,center,[.277,.265,.213],[0,yaw,0],32)
 ring(head,steel,axis(.105),.228,.015,[0,yaw,0])
 ring(head,gold,axis(.118),.208,.006,[0,yaw,0])
 const eye=bone('Optic'+key,head,...axis(.12))
 oval(eye,black,axis(.121),[.209,.208,.124],[0,yaw,0],32)
 ring(eye,gold,axis(.2),.147,.017,[0,yaw,0])
 ring(eye,light,axis(.209),.129,.003,[0,yaw,0])
 oval(eye,black,axis(.231),[.122,.095,.044],[0,yaw,0],28)
 for(let i=0;i<30;i++){
  const a=i*pi/15,p=axis(.213);p[0]+=.16*Math.cos(a)*Math.cos(yaw);p[1]+=.16*Math.sin(a);p[2]-=.16*Math.cos(a)*Math.sin(yaw)
  oval(eye,i%5?steel:light,p,[.004,.004,.004],undefined,8)
 }
 // Inset spine rails and slotted side plates.
 for(let k=0;k<4;k++){
   const x=s*(.43+.06*k)
   line(body,k===0?gold:forest,[[x,1.245-.052*k,-.215],[x+s*.065,1.057-.057*k,-.576],[x+s*.02,.81-.05*k,-.861]],.012)
 }
 for(let k=0;k<5;k++) oval(head,forest,[s*(.866-k*.023),1.302+.009*k,.72+.051*k],[.014,.055,.012],[.52,.62*s,.09*s],12)
 const temple=[s*.915,1.28,.306]
 oval(head,forest,temple,[.088,.187,.187])
 ring(head,steel,[s*.99,1.28,.306],.123,.013,[0,pi/2,0])
 ring(head,light,[s*1.003,1.28,.306],.076,.007,[0,pi/2,0])
 line(head,steel,[[s*.34,1.66,.76],[s*.31,1.707,.49],[s*.4,1.58,.02],[s*.69,1.41,.03],[s*.76,1.22,.025]],.012)
 for(let j=0;j<3;j++)line(body,j?forest:steel,[[s*(.22+j*.1),1.31,-.27],[s*(.35+j*.094),1.075,-.71],[s*(.39+j*.048),.75,-1.013]],.017)
 function hub(b,p,r){
  oval(b,forest,p,[r,r,r])
  const side=[p[0]+s*r*.77,p[1],p[2]]
  ring(b,steel,side,r*.62,r*.085,[0,pi/2,0])
  oval(b,black,side,[r*.32,r*.53,r*.53])
  ring(b,light,[side[0]+s*r*.29,...p.slice(1)],r*.25,r*.04,[0,pi/2,0])
 }
 for(const rear of [true,false]){
  const id=(rear?'Rear':'Front')+key
  const p=rear?[s*.51,.51,-.71]:[s*.55,1,.28],q=rear?[s*1.03,.64,.04]:[s*.865,.481,.174],r=rear?[s*.98,.136,-.87]:[s*.74,.139,.895]
  const upper=bone(id,body,...p),lower=bone(id+'Shank',upper,...q),foot=bone(id+'Foot',lower,...r)
  hub(upper,p,.206);limb(upper,jade,p,q,rear?.362:.148,rear?.413:.151)
  hub(lower,q,rear?.23:.165)
  limb(lower,forest,q,r,rear?.173:.123)
  const l=V(...q).lerp(V(...r),.22).toArray(),h=V(...q).lerp(V(...r),.88).toArray()
  limb(lower,jade,l,h,rear?.194:.135)
  line(lower,steel,[l,[(q[0]+r[0])*.5+s*(rear?.194:.15),(q[1]+r[1])*.5,(q[2]+r[2])*.5],h],.017)
  hub(foot,r,.103)
  if(rear)limb(foot,jade,r,[s*1.236,.079,-.25],.087)
  for(let j=-1;j<=2;j++){
   const a=rear?[s*1.225,.083,-.3]:r,f=j-.5,end=[a[0]+s*(.13+f*.174),.059,a[2]+.437-.085*f*f]
   const knuckle=[a[0]+s*(.043+f*.11),.089,a[2]+.18]
   limb(foot,forest,a,knuckle,.049)
   oval(foot,steel,knuckle,[.046,.044,.048],undefined,10)
   line(foot,jade,[knuckle,[(knuckle[0]+end[0])*.5,.076,(knuckle[2]+end[2])*.5],end],.033)
   oval(foot,glass,end,[.063,.044,.088],undefined,12)
  }
 }
}
scene.updateMatrixWorld(true)
const rig=new T.Skeleton(bones)
for(const [mat,list] of parts){
 const geo=mergeGeometries(list);geo.normalizeNormals()
 const mesh=new T.SkinnedMesh(geo,mat);mesh.name=mat.name+'Shell';mesh.bind(rig);scene.add(mesh)
}
const clips=[]
function clip(name,times,poses){
 const tracks=[]
 function rot(b,values){tracks.push(new T.QuaternionKeyframeTrack(b+'.quaternion',times,values.flatMap(a=>new T.Quaternion().setFromEuler(new T.Euler(...a)).toArray())))}
 rot('Spine',poses.map(p=>[p[1],0,p[8]||0]))
 rot('Skull',poses.map(p=>[p[2],p[3],-(p[3]||0)*.28]))
 tracks.push(new T.VectorKeyframeTrack('Spine.position',times,poses.flatMap(p=>[0,.54+p[0],-.27])))
 for(const k of ['L','R']){
  for(const [i,n] of ['Rear','Rear_Shank','Front','Front_Shank'].entries())rot(n.includes('_')?n.replace('_',k):n+k,poses.map(p=>[p[i+4]+(k==='R'&&i===3?(p[9]||0):0),0,k==='R'&&i===2?(p[10]||0):0]))
  for(const n of ['Rear','Front'])rot(n+k+'Foot',poses.map(p=>[-p[1]-p[n==='Rear'?4:6]-p[n==='Rear'?5:7],0,0]))
 }
 clips.push(new T.AnimationClip(name,-1,tracks))
}
const sit=[0,0,0,0,0,0,0,0],breathe=[.014,-.012,-.018,.04,.025,.001,-.017,.054]
clip('Breathe',[0,1.8,3.8],[sit,breathe,sit])
clip('Observe',[0,2,4],[[.04,-.055,.052,-.31,.04,.04,-.08,.14],[.054,-.07,.064,-.38,.05,.05,-.09,.171],[.04,-.055,.052,-.31,.04,.04,-.08,.14]])
clip('Rest',[0,2,4],[[-.053,.066,-.03,.13,-.04,-.03,.086,-.14],[-.04,.05,-.03,.18,-.03,-.02,.08,-.13],[-.053,.066,-.03,.13,-.04,-.03,.086,-.14]])
// Right wrist follows the flexible flower stem during the close-up.
const reach=[.025,-.04,.21,.32,.03,.01,-.04,.07,-.04,-.58,.16]
clip('Touch',[0,1.35,2.1,3.8],[sit,reach,reach,sit])
clip('Portrait',[0,1.9,3.8],[[.04,-.03,-.05,-.28,.02,.02,-.05,.08],[.06,-.05,-.09,-.34,.04,.05,-.08,.12],[.04,-.03,-.05,-.28,.02,.02,-.05,.08]])
clip('Leap',[0,.14,.245,.47,.66,.78,.855,1],[sit,
 [-.11,.1,-.09,0,-.08,-.05,.13,-.27],
 [.04,-.31,.12,.08,.91,-1.11,-.39,.24],
 [.06,-.13,.14,.06,2.38,-2.61,-1.19,.67,.085],
 [.02,.12,-.06,0,1.42,-1.36,-.84,.85,-.055],
 sit,[-.12,.087,-.065,0,-.1,-.04,.13,-.263],sit])
const raw=await new GLTFExporter().parseAsync(scene,{binary:true,animations:clips})
await MeshoptEncoder.ready
const io=new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({'meshopt.encoder':MeshoptEncoder})
const doc=await io.readBinary(new Uint8Array(raw))
await doc.transform(meshopt({encoder:MeshoptEncoder,level:'medium',quantizePosition:15}))
await io.write('../static/pond/iris.glb',doc)
console.log(bones.length,'bones',clips.length,'clips')
