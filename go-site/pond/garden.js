import * as T from 'three'
import {mergeGeometries} from 'three/addons/utils/BufferGeometryUtils.js'
const V=(...a)=>new T.Vector3(...a),pi=Math.PI
export function garden(scene,foil,points,mobile){
 const enamel=new T.MeshStandardMaterial({color:0x0b4433,metalness:.19,roughness:.77,roughnessMap:foil,side:T.DoubleSide})
 const nickel=new T.MeshStandardMaterial({color:0x779777,metalness:.91,roughness:.24})
 const lamp=new T.MeshStandardMaterial({color:0xc2ffe1,emissive:0x70d6b3})
 const edge=new T.MeshStandardMaterial({color:0x064436,roughness:.19,metalness:.5})
 function put(parent,g,m){const mesh=new T.Mesh(g,m);parent.add(mesh);mesh.receiveShadow=true;return mesh}
 const pad=new T.Group()
 const arc=2*pi-.38,angle=-1.05
 const sheet=new T.PlaneGeometry(1,1,160,20),verts=sheet.attributes.position
 function blade(a,r){
  const d=r*(1+.043*Math.sin(5*a)+.019*Math.cos(9*a))
  return V(Math.sin(a)*d,.182+.011*r*Math.sin(45*a)+(.1+.1*Math.sin(5*a)+.062*Math.sin(9*a))*(r/1.82)**7,Math.cos(a)*d*.92)
 }
 for(let i=0;i<verts.count;i++)verts.setXYZ(i,...blade(angle+arc*(.5+verts.getX(i)),1.82*(.5+verts.getY(i))).toArray())
 sheet.computeVertexNormals();put(pad,sheet,enamel)
 const filaments=[]
 for(let i=0;i<28;i++){
  const path=Array.from({length:10},(_,k)=>blade(angle+arc*(i+.48+.12*Math.sin(k*.65))/28,.04+k*.195).add(V(0,.009,0)))
  filaments.push(new T.TubeGeometry(new T.CatmullRomCurve3(path),14,.004,3))
 }
 filaments.push(new T.TubeGeometry(new T.CatmullRomCurve3(Array.from({length:140},(_,i)=>blade(angle+arc*i/139,1.82))),165,.01,4))
 put(pad,mergeGeometries(filaments),nickel)
 filaments.forEach(g=>g.dispose())
 const pads=points.map((p,i)=>{const a=pad.clone();scene.add(a);a.position.copy(p);a.rotation.y=-.12+i*.57;return a})
 // Folded blades grown from a quadratic spine, with a raised conductive midrib.
 const leafMats=[0x043728,0x386f51,0x76a689].map(color=>new T.MeshPhysicalMaterial({
 color,metalness:.12,roughness:.44,clearcoat:.17,side:T.DoubleSide}))
 const leaf=new T.PlaneGeometry(1,1,12,28),pos=leaf.attributes.position
 const shape=(u,t)=>[u*.215*Math.pow(Math.sin(pi*t),.77),2.1*t,.73*t*t+.17*u*u*Math.sin(t*pi)+.065*Math.sin(pi*t*2)+.007*Math.cos(u*29)*Math.sin(t*pi)]
 for(let i=0;i<pos.count;i++)pos.setXYZ(i,...shape(pos.getX(i)*2,pos.getY(i)+.5))
 leaf.computeVertexNormals()
 const wire=new T.TubeGeometry(new T.CatmullRomCurve3(Array.from({length:18},(_,i)=>V(...shape(0,i/17)))),22,.004,5)
 const plants=[]
 points.forEach((p,i)=>{
  const group=new T.Group();scene.add(group);plants.push(group)
  const dir=i%2?-1:1
  group.position.copy(p);group.position.x+=dir*1.83;group.position.z-=1.29
  for(let k=0;k<(mobile?4:7);k++){
   const piece=new T.Group();group.add(piece)
   put(piece,leaf,leafMats[k%3]);put(piece,wire,nickel)
   piece.rotation.set(-.35+.3*Math.sin(k*4),dir*(k*.78-1),dir*(k*.285-1.15))
   piece.scale.setScalar([1,1.25,1.34,.66,.88,.84,.72][k])
   piece.position.x+=dir*(.42-.104*k)
  }
 })
 const satellite=pad.clone();satellite.scale.setScalar(.49);satellite.rotation.y=1.96;scene.add(satellite)
 const bead=new T.SphereGeometry(1,10,8)
 // The blossom grows beside the right hand at the shop-history stop.
 const blossom=new T.Group()
 const pearl=new T.MeshPhysicalMaterial({color:0xe6fff2,roughness:.24,metalness:.24,clearcoat:.6,side:T.DoubleSide})
 const stalk=new T.TubeGeometry(new T.CatmullRomCurve3([V(0,0,0),V(.15,.38,0),V(.02,.85,0)]),15,.02,6)
 put(blossom,stalk,nickel)
 for(let i=0;i<14;i++){
   const petal=put(blossom,leaf,i%2?pearl:leafMats[2])
   petal.position.set(.02,.82,0);petal.rotation.order='YXZ'
   petal.rotation.y=2*pi*i/14;petal.rotation.x=i%2?.52:1.04
   petal.scale.set(.32,i%2?.22:.29,.23)
 }
 put(blossom,bead,lamp).scale.setScalar(.091)
 blossom.children.at(-1).position.set(.02,1.04,0)
 pads[5].add(blossom);pads[5].rotation.y=0
 blossom.position.set(1.34,.19,.56)
 const shore=new T.Group();scene.add(shore)
 const flower=new T.Group(),petals=[],pollen=[]
 for(let i=0;i<33;i++){
  const k=Math.floor(i/11),petal=new T.PlaneGeometry(1,1,8,14),p=petal.attributes.position
  for(let n=0;n<p.count;n++){
   const u=p.getX(n)*2,t=p.getY(n)+.5,w=Math.sin(pi*t)**.77
   p.setXYZ(n,u*.23*w,(.14+.24*k)*t+.19*t*t+.115*w*u*u,(.92-.18*k)*t+.085*Math.sin(pi*t))
  }
  petal.computeVertexNormals();petals.push(petal.rotateY(i*2*pi/11+k*.27))
  pollen.push(new T.SphereGeometry(.023,6,6).scale(1,4,1).translate(.13*Math.sin(i*2.4),.21+i*.003,.13*Math.cos(i*2.4)))
 }
 put(flower,mergeGeometries(petals),pearl)
 put(flower,mergeGeometries(pollen),new T.MeshStandardMaterial({color:0xc89b45}))
 for(const g of [...pollen,...petals])g.dispose()
 for(const [x,z,r,b,f] of [[-.46,-1.7,1,1.24,0],[-.335,.5,.75,0,1.2],[-.5,2.8,1,1.1,0],[.49,-1.85,.85,.82,0],[.44,2.15,.84,0,1.15],[-.215,-2,.44,0,0],[.16,-3,.41,0,1.1],[-.21,3.2,.43,0,0]]){
   const g=new T.Group();shore.add(g);g.userData={x,z,r}
   put(g,sheet,enamel).rotation.y=x*13
   if(f){const a=flower.clone();g.add(a);a.position.y=.185;a.scale.setScalar(f)}
   if(b){const a=plants[2].clone();g.add(a);a.position.set(0,0,-.87);a.scale.setScalar(b)}
 }
 const shade=new T.ShaderMaterial({transparent:true,depthWrite:false,
  vertexShader:'varying vec2 v;void main(){v=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
  fragmentShader:'varying vec2 v;void main(){gl_FragColor=vec4(.012,.097,.063,.53*(1.-smoothstep(.0,.5,distance(v,vec2(.5)))));}'})
 const shadow=new T.Mesh(new T.PlaneGeometry(2.6,2.2).rotateX(-pi/2),shade)
 scene.add(shadow)
 const mist=new T.InstancedMesh(bead,new T.MeshPhysicalMaterial({color:0xc4f3df,roughness:.09,metalness:.68,transparent:true,opacity:.77}),mobile?10:22)
 scene.add(mist)
 const tmp=new T.Object3D()
 return {pads,satellite,update(t,at,focal,flight,touch,wide,hero,scale){
  shore.position.set(points[0].x-wide*.232,0,0);shore.visible=hero>.001
  for(const g of shore.children){
   const {x,z,r}=g.userData
   g.position.set(x*wide,.012*Math.cos(t+x*33)-.056,z*(mobile?.7:1))
   g.scale.setScalar(r*hero*(mobile?.54:1));g.rotation.z=.025*Math.sin(t*.51+z)
  }
  shadow.scale.setScalar(scale)
 
  shadow.position.copy(focal);shadow.position.y=.233+pads[Math.round(at)].position.y
  shadow.visible=flight<.22
  blossom.rotation.z=-.29*touch+.04*Math.cos(t*1.6)
 
  for(let i=0;i<points.length;i++){
   pads[i].visible=plants[i].visible=Math.abs(at-i)<.84
   const grow=1-T.MathUtils.smoothstep(Math.abs(at-i),.41,.84)
   const h=i===0?grow*scale:grow; pads[i].scale.set(h,grow,h);plants[i].scale.setScalar(h*[1,.81,1.06,.78,1.15,.84,1.08][i])
   plants[i].rotation.z=.055*Math.sin(t*.61+i)+.27*Math.sin(i*3.67)+.12*Math.exp(-3*(t-(pads[i].userData.landed??-10)))
  }
  for(let j=0;j<mist.count;j++){
   const a=j*7.314+.06*t,r=1.88+j%6*.34
   tmp.position.set(focal.x+Math.sin(a)*r,.07+Math.pow(.5+.5*Math.cos(t*.32+j*18.31),3)*(j%4),focal.z+Math.cos(a)*r*.58)
   tmp.scale.setScalar(.008+Math.pow(j%7/7,4)*.078);tmp.updateMatrix();mist.setMatrixAt(j,tmp.matrix)
  }
  mist.instanceMatrix.needsUpdate=true;mist.frustumCulled=false
 }}
}
