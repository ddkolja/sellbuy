import * as T from 'three'
// Layered rings of opal glass, with an offset spiral of metal around the light.
export function pavilion(scene,foil,index){
 const root=new T.Group()
 scene.add(root)
 const metal=new T.MeshStandardMaterial({color:0xe9f3ea,metalness:.93,roughness:.17,roughnessMap:foil||null,side:T.DoubleSide})
 const jade=new T.MeshPhysicalMaterial({color:0x86bda4,metalness:.34,roughness:.17,clearcoat:1,transparent:true,opacity:.87,side:T.DoubleSide})
 const lit=new T.MeshStandardMaterial({color:0xe5f3ec,metalness:.24,roughness:.27,emissive:0x86bda4})
 function mount(g,m,x,y,z){
  const o=new T.Mesh(g,m);root.add(o);o.position.set(x,y,z);return o
 }
 const turn=new T.Group()
 root.add(turn)
 const arcs=[],fins=[]
 turn.position.set(0,.27,-.5)
 for(let k=0;k<(index===2?6:1);k++){
  const r=.45-k*.017
  const mesh=mount(new T.TorusGeometry(r,k===0?.011:.004,12,100),k===0?jade:k===2?lit:metal,0,-.013*k,0)
  mesh.rotation.x=1.37+.043*k
  arcs.push(mesh)
 }
 const disc=mount(new T.CylinderGeometry(.445,.427,.012,96),jade,0,0,-.1)
 disc.rotation.x=.18
 const glass=new T.MeshPhysicalMaterial({metalness:.48,roughness:.08,clearcoat:1,color:0xdbede5})
 const drop=new T.SphereGeometry(1,16,12)
 const drops=[]
 for(let i=0;i<18;i++){
  const a=i*2.4,r=.32+.1*Math.sin(i*15)
  const d=mount(drop,i%4?glass:metal,(i%2?-1:1)*r,.04+.58*((i*13)%19)/19,-.4)
  d.scale.setScalar(.004+.022*(.5+.5*Math.sin(i*14))**4)
  drops.push([d,d.position.y])
 }
 if(index===2)for(let k=0;k<3;k++){
  const g=new T.TorusGeometry(.426+k*.009,.005,8,128,Math.PI*1.64)
  const arc=mount(g,k%3===0?metal:jade,0,0,0)
  arc.rotation.set(.63+k*.077,.135*k,.85+k*.35)
  turn.add(arc)
 }
 // The lighting stage is a fluted luminous shell, open around the device.
 if(index===3){
  const blade=new T.SphereGeometry(1,16,12)
  for(const s of [-1,1]) for(let i=0;i<16;i++){
   const h=i/15
   const fin=mount(blade,i%5===0?metal:i%3===0?lit:jade,
    s*(.324+.101*h),.125+.069*Math.sin(h*Math.PI),-.31-.14*h)
   fins.push(fin)
   fin.scale.set(.009,.17+.14*Math.sin(h*Math.PI),.043)
   fin.rotation.set(.38,.47,s*(-.07-h*.67))
  }
  disc.material=lit
  for(let k=0;k<3;k++){
   const rim=mount(new T.CylinderGeometry(.4-k*.051,.378-k*.04,.025,80),k===1?lit:metal,0,-.041-k*.036,-.1)
   rim.rotation.x=.18
  }
 }
 return {root,handset(small){
  turn.position.y=small?.43:.27
  turn.scale.setScalar(small?.97:1)
  for(const blade of fins)blade.visible=!small||blade.position.x>0
  for(const [d] of drops)d.visible=!small||d.position.x>0
 },update(t,look,color,power,change){
  turn.rotation.set(.035*Math.cos(t*.43),look.x*.3,change+Math.sin(t*.27)*.11)
  lit.emissive.copy(color);lit.emissiveIntensity=.02+power*1.28
  lit.color.copy(color).multiplyScalar(.29+power*.65)
  jade.color.copy(color)
  arcs.forEach((o,k)=>{o.rotation.z=change*.33+.08*k*Math.sin(t*.55+k*.24);o.position.y=-.013*k+.007*Math.sin(t+k*.8)})
  for(const [d,y] of drops)d.position.y=y+.022*Math.sin(t*1.05+9*y)+look.y*.05
 }}
}
