import * as T from 'three'
const waves=`
uniform float clock;
uniform vec3 hit;
uniform vec2 pad;
float heightAt(vec2 x){
 float d=distance(x,hit.xy),t=clock-hit.z;
 float wake=exp(-pow(abs(d-2.7*t)*1.6,2.))*sin(19.*d-44.*t)*exp(-t*1.04);
 float r=distance(pad,x);
 return .036*wake+.006*sin(21.*r-2.1*clock)*exp(-abs(r-2.2)*.79)
       +.003*sin(x.x*2.+x.y*12.+clock)+.002*cos(x.y*17.-clock*.7+x.x*2.2);
}
`
export function basin(scene,small){
 const target=new T.WebGLRenderTarget(512,320,{type:T.UnsignedByteType})
 const reflected=new T.PerspectiveCamera()
 const u={mirror:{value:target.texture},clock:{value:0},hit:{value:new T.Vector3(0,0,-12)},pad:{value:new T.Vector2()},vp:{value:new T.Matrix4()}}
 const material=new T.ShaderMaterial({uniforms:u,transparent:true,depthWrite:false,toneMapped:false,
 vertexShader:waves+`
 varying vec3 world;
 varying vec4 projected;
 uniform mat4 vp;
 void main(){
  world=(modelMatrix*vec4(position,1.)).xyz;
  world.y+=heightAt(world.xz);
  projected=vp*vec4(world,1.);
  gl_Position=projectionMatrix*viewMatrix*vec4(world,1.);
 }`,
 fragmentShader:waves+`
 varying vec3 world;
 varying vec4 projected;
 uniform sampler2D mirror;
 float web(vec2 p){
  float t=clock*.3;
  p+=.26*sin(2.6*p.yx+t)+.085*cos(6.*p.yx-t);
  return pow(1.-abs(.49*(sin(4.4*p.x+t)+cos(4.8*p.y-t))),9.);
 }
 void main(){
  vec2 p=world.xz;
  float h=heightAt(p);
  vec3 n=normalize(vec3(h-heightAt(p+vec2(.02,0.)),.02,h-heightAt(p+vec2(0.,.02))));
  vec3 v=normalize(cameraPosition-world);
  vec3 ray=refract(-v,n,.7502);
  vec2 floorUV=p-.55*ray.xz/ray.y;
  float caustic=web(floorUV)*.63+web(floorUV*.86+.2)*.37;
  float r=length((p-pad)*vec2(.9,1.));
  vec3 base=mix(vec3(.17,.39,.33),vec3(.68,.855,.793),smoothstep(.55,4.,r));
  base+=caustic*.118;
  vec2 uv=projected.xy/projected.w*.5+.5+n.xz*vec2(.031,.064);
  vec3 reflection=texture2D(mirror,uv).rgb;
  float fresnel=pow(1.-clamp(dot(n,v),0.,1.),3.);
  vec3 shade=mix(base,reflection,.44+.39*fresnel);
  float glint=pow(max(0.,dot(reflect(-v,n),normalize(vec3(-.14,.35,-1.)))),138.);
  shade+=vec3(.64)*glint;
  gl_FragColor=vec4(shade,(1.-smoothstep(-.25,4.9,pad.y-p.y))*.96);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
 }`})
 const plane=new T.Mesh(new T.PlaneGeometry(36,24,small?64:140,small?64:140).rotateX(-Math.PI/2),material)
 scene.add(plane)
 return {target,u,reflect(renderer,camera,aim){
  plane.position.set(aim.x,0,aim.z)
  reflected.copy(camera)
  reflected.position.y*=-1;reflected.up.set(0,-1,0);reflected.lookAt(aim.x,-aim.y,aim.z)
  reflected.updateMatrixWorld()
  u.vp.value.multiplyMatrices(reflected.projectionMatrix,reflected.matrixWorldInverse)
  plane.visible=false;renderer.setClearColor(0xffffff,1);renderer.setRenderTarget(target);renderer.render(scene,reflected);renderer.setRenderTarget(null);renderer.setClearColor(0,0);plane.visible=true
 }}
}
