// Iris. Model-space sections measured in pixels of the approved 1672 × 941 side elevation.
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
const shell=finish('Jade',0xffffff,.48,.32),hinge=finish('Iris',0x907238,.89,.24)
const P=(x,y,z=0)=>[(x-1250)/250,(660-y)/250,z/250]
const joint=(name,parent,...p)=>bone(name,parent,...P(...p))
const body=joint('Spine',null,1360,515),head=joint('Skull',body,1110,345)
// Each slice is a closed elliptical contour with depth. Use the same enamel on the two flanks.
function loft(b,sections,angle=0,blend=null,material=shell){
 const pos=[],uv=[],indices=[],weights=[],faces=[],n=32
 for(let k=0;k<sections.length;k++){
  const [x,y,z,r,d]=sections[k]
  for(let j=0;j<n;j++){
   const a=j*2*pi/n,h=r*Math.cos(a),X=x-h*Math.sin(angle),Y=y+h*Math.cos(angle)
   pos.push(...P(X,Y,z+d*Math.sin(a)))
   uv.push(X/1672,1-Y/941)
   let w=blend?blend(X,Y):0
   indices.push(bones.indexOf(b),w?bones.indexOf(b.parent):0,0,0)
   weights.push(1-w,w,0,0)
   if(k){let i=(k-1)*n+j,l=(k-1)*n+(j+1)%n;faces.push(i,i+n,l,l,i+n,l+n)}
  }
 }
 const g=new T.BufferGeometry()
 for(const [name,arr,size] of [['position',pos,3],['uv',uv,2],['skinWeight',weights,4]])g.setAttribute(name,new T.Float32BufferAttribute(arr,size))
 g.setAttribute('skinIndex',new T.Uint16BufferAttribute(indices,4))
 g.setIndex(faces);g.computeVertexNormals();parts.get(material).push(g)
}
// Cranium, throat and shoulder flow into one continuous torso.
loft(head,[
 [893,249,258,1],[899,241,269,24],[913,233,285,45],[938,228,309,67],[969,231,342,83],
 [991,231,365,90],[1016,222,397,95],[1035,220,417,103],[1058,224,438,110],[1089,235,457,112],
 [1110,244,471,116],[1142,262,493,119],[1176,285,515,120],[1204,300,532,125],
 [1239,311,548,126],[1270,315,555,123],[1302,316,560,119],[1328,322,565,109],
 [1354,333,569,99],[1386,353,567,81],[1425,396,546,63],[1453,432,528,43],[1475,476,480,1]
].map(([x,t,b,d])=>[x,(t+b)/2,0,(b-t)/2,d]),0,x=>T.MathUtils.smoothstep(x,1020,1190))
function segment(b,p,q,z,r,profile=[.04,.8,1,.85,.67,.68,.03]){
 const [x,y]=p,dx=q[0]-x,dy=q[1]-y
 loft(b,profile.map((f,i)=>{
  const t=i/(profile.length-1)
  return [x+t*dx,y+t*dy,z,r*f,r*f*.91]
 }),Math.atan2(dy,dx))
}
function bearing(b,x,y,z,r){
 const g=new T.TorusGeometry(r/250,.005,6,40).translate(...P(x,y,z))
 const count=g.attributes.position.count,i=new Uint16Array(count*4),w=new Float32Array(count*4)
 for(let k=0;k<count;k++){i[k*4]=bones.indexOf(b);w[k*4]=1}
 g.setAttribute('skinIndex',new T.BufferAttribute(i,4));g.setAttribute('skinWeight',new T.BufferAttribute(w,4))
 parts.get(hinge).push(g)
}
for(const side of ['Near','Far']){
 const front=side==='Near',s=front?1:-1,z=s*128
 const eye=joint('Optic'+side,head,1037,253,s*95)
 segment(eye,[994,242],[1073,265],s*104,19,[0,.78,1,.98,.79,.51,0])
 for(const rear of [false,true]){
  const key=(rear?'Hind':'Arm')+side
  const [a,k,w,f]=rear?(front?[[1452,491],[1361,538],[1600,475],[1520,590]]:[[1412,479],[1329,527],[1565,483],[1465,570]]):
    (front?[[1135,403],[1226,514],[1135,646],[1112,657]]:[[1077,398],[1077,494],[1005,597],[995,607]])
  const upper=joint(key,body,...a,z),lower=joint('Lower'+key,upper,...k,z),foot=joint('Foot'+key,lower,...w,z)
  const toes=joint('Tips'+key,foot,...f,z)
  if(rear){
   segment(upper,[1556,485],[1328,553],z,65,[.01,.54,.79,1,1,.88,.62,.01])
   segment(lower,[1328,547],[1627,461],s*172,53,[.03,.86,1,1,.9,.8,.68,.62,.55,.01])
   segment(foot,front?[1615,467]:[1575,474],front?[1514,598]:[1450,583],s*143,20)
   segment(toes,front?[1534,585]:[1465,570],front?[1391,605]:[1345,584],s*146,11)
   if(!front)segment(toes,[1470,573],[1335,580],s*140,17)
   bearing(lower,...k,s*205,20)
  }else{
   segment(upper,front?[1117,383]:a,front?[1239,527]:[1075,511],z,front?22:17)
   segment(lower,front?[1237,502]:[1083,484],front?[1122,660]:[998,607],z,front?20:14,[.06,.87,.96,1,.83,.68,.62,.06])
   segment(foot,w,front?[1093,665]:[985,607],z,12)
   bearing(upper,...a,s*145,19)
  }
  const ends=rear?(front?[[1281,635],[1302,649],[1378,638]]:[[1200,599],[1240,604],[1283,613]]):
   (front?[[1026,645],[984,665],[993,690],[1086,696]]:[[914,606],[885,628],[944,635],[1032,625]])
  for(const [j,end] of ends.entries()){
   const start=rear?(front?[1410,603]:[1360,577]):f
   const middle=[(start[0]+end[0])*.5,(start[1]+end[1])*.5-5]
   const depth=z+j*s*5
   segment(toes,start,middle,depth,6,[.4,1,.8,.8])
   segment(toes,middle,end,depth,4.7,[1,.83,.9,1])
   segment(toes,[end[0]-10,end[1]+3],[end[0]+11,end[1]-3],depth,7)
  }
 }
}
scene.updateMatrixWorld(true)
const rig=new T.Skeleton(bones)
for(const [mat,list] of parts){
 const geo=mergeGeometries(list);geo.normalizeNormals()
 const mesh=new T.SkinnedMesh(geo,mat);mesh.name=mat.name+'Shell';mesh.bind(rig);scene.add(mesh)
}
// Pose channels: vertical pelvis, torso pitch, gaze, shoulder, elbow, hip, knee, ankle, reach.
const clips=[]
function clip(name,times,poses){
 const tracks=[]
 function rot(b,fn){tracks.push(new T.QuaternionKeyframeTrack(b+'.quaternion',times,poses.flatMap(p=>new T.Quaternion().setFromEuler(new T.Euler(...fn(p))).toArray())))}
 rot('Spine',p=>[0,0,p[1]])
 rot('Skull',p=>[0,p[8]||0,p[2]])
 tracks.push(new T.VectorKeyframeTrack('Spine.position',times,poses.flatMap(p=>[.44,.58+p[0],0])))
 for(const side of ['Near','Far']){
  const s=side==='Near'?1:-1
  rot('Arm'+side,p=>[0,s*p[3]*.12,p[3]])
  rot('LowerArm'+side,p=>[0,0,p[4]])
  rot('FootArm'+side,p=>[0,0,-p[3]-p[4]-p[1]])
  rot('Hind'+side,p=>[0,-s*p[5]*.06,p[5]])
  rot('LowerHind'+side,p=>[0,0,p[6]])
  rot('FootHind'+side,p=>[0,0,p[7]])
  rot('TipsHind'+side,p=>[0,0,.62*p[5]-p[6]-p[7]-p[1]])
 }
 clips.push(new T.AnimationClip(name,-1,tracks))
}
const sit=[0,0,0,0,0,0,0,0]
for(const [name,p] of Object.entries({
 Breathe:sit,Observe:[0,.048,.12,.064,-.077,-.032,.04,0,.08],
 Portrait:[0,-.045,-.104,-.055,.073,.02,-.023,0,.11],
 Touch:[0,.062,.15,-.15,-.16,-.05,.05,0,.06],
 Rest:[-.044,.09,.04,.13,-.17,-.065,.077,-.03],
 Stretch:[.02,-.075,-.12,-.09,.12,.03,-.05,.015]
})){
 const q=p.slice();q[2]-=.027;q[8]=(p[8]||0)+.025
 clip(name,[0,1.8,3.8],[p,q,p])
}
const compress=[-.09,.13,-.038,.205,-.31,-.098,.15,-.075]
clip('Leap',[0,.14,.245,.44,.60,.735,.81,.875,1],[sit,compress,
 [0,-.075,-.08,-.13,-.28,.45,-.52,.46],
 [0,-.13,.14,-1.34,.04,1.97,-2.14,1.5],
 [0,.025,.11,-1.58,.29,1.85,-1.86,1.31],
 [0,.1,.1,-.54,.21,.53,-.57,.42],sit,compress,sit])
const raw=await new GLTFExporter().parseAsync(scene,{binary:true,animations:clips})
await MeshoptEncoder.ready
const io=new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({'meshopt.encoder':MeshoptEncoder})
const doc=await io.readBinary(new Uint8Array(raw))
await doc.transform(meshopt({encoder:MeshoptEncoder,level:'medium',quantizePosition:15}))
await io.write('../static/pond/iris-profile.glb',doc)
console.log(bones.length,'bones',clips.length,'clips')
