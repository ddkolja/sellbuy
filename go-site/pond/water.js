import * as T from 'three'
// The original pond is a projected set. Only lens, enamel and limbs sample
// the animal's part of the texture. Reflect the live skinned mesh in the basin.
export function basin(scene,texture){
 const target=new T.WebGLRenderTarget(480,270)
 const u={mirror:{value:target.texture},plate:{value:texture},clock:{value:0},hit:{value:new T.Vector3(0,0,-12)},size:{value:new T.Vector2()},level:{value:0},matte:{value:0},opacity:{value:1}}
 const mat=new T.ShaderMaterial({uniforms:u,transparent:true,depthWrite:false,
 vertexShader:`
 varying vec2 v;
 void main(){v=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}
 `,fragmentShader:`
 varying vec2 v;
 uniform vec2 size;
 uniform vec3 hit;
 uniform float clock,level,matte,opacity;
 uniform sampler2D plate,mirror;
 float wave(vec2 p){
  float t=clock-hit.z;
  float d=distance(p,hit.xy);
  return sin(d*.16-9.*t)*exp(-abs(d-t*205.)*.012-1.55*t)*5.
    +.73*sin(p.y*.135+clock*1.52+sin(p.x*.022))+.51*cos(p.y*.156-p.x*.017-clock);
 }
 vec3 tex(vec2 p){return texture2D(plate,vec2(p.x/1672.,1.-p.y/941.)).rgb;}
 vec3 sampleSet(vec2 p){
  vec3 original=tex(p);
  if(p.y<210.||p.y>=710.||p.x<845.)return original;
  // Continue the right-hand fronds above the shoulder. The unchanged white
  // cyclorama behind the head is sampled on the empty side of the pond.
  float leaves=smoothstep(1220.+1.42*(p.y-210.),1300.+1.42*(p.y-210.),p.x)*(1.-smoothstep(386.,444.,p.y));
  float fringe=smoothstep(1629.,1667.,p.x);
  vec3 sky=mix(tex(vec2(780.+40.*sin(p.x*.005),p.y)),original,max(leaves,fringe));
  sky=mix(sky,tex(vec2(1639.+20.*sin(.017*p.y),p.y)),smoothstep(1508.,1632.,p.x)*smoothstep(405.,462.,p.y));
  // Map the uncovered tip and leading edge onto a shallow curved leaf.
  float edge=604.-.028*(p.x-920.)+5.*sin(p.x*.026)-67.*smoothstep(1440.,1670.,p.x);
  float h=smoothstep(edge,709.,p.y);
  vec2 vein=vec2(803.+53.*sin(p.x*.016+1.4*h),638.+h*67.+6.*sin(p.x*.028));
  vec3 surface=tex(vein)*vec3(.69,.78,.62);
  surface+=.03*pow(max(0.,cos(p.x*.091-p.y*.09+.35*sin(p.y*.039))),19.);
  surface=mix(surface,tex(vec2(p.x,710.+18.*sin(h*3.14159))),smoothstep(.0,.96,h));
  surface*=.74+.26*smoothstep(610.,711.,p.y);
  float clean=smoothstep(844.,875.,p.x)*(1.-smoothstep(1625.,1642.,p.x));
  clean*=1.-smoothstep(569.,618.,p.y)*smoothstep(1516.,1570.,p.x);
  float contact=smoothstep(622.,654.,p.y)*(1.-smoothstep(680.,710.,p.y));
  float restore=smoothstep(1200.,1240.,p.x)*(1.-smoothstep(1250.,1280.,p.x))*contact;
  vec3 base=mix(sky,surface,smoothstep(edge-2.,edge+2.,p.y));
  return mix(original,base,clean*(1.-restore));
 }
 void main(){
  vec2 p=vec2(v.x,1.-v.y)*vec2(1672.,941.);
  float mask=smoothstep(665.,785.,p.y+max(0.,770.-p.x)*.18);
  float a=wave(p);
  vec2 grad=vec2(wave(p+vec2(1.,0.)),wave(p+vec2(0.,1.)))-a;
  vec3 ray=refract(vec3(0.,0.,-1.),normalize(vec3(grad*.78,1.)),.75);
  vec3 c=sampleSet(p+mask*(ray.xy*22.+vec2(a*.76,a)));
  if(mask>0.){
   vec2 st=gl_FragCoord.xy/size;
   vec4 m=texture2D(mirror,vec2(st.x+a*.004,2.*level-st.y+grad.y*.083));
   float r=mask*smoothstep(747.,793.,p.y)*.48*m.a;
   c=mix(c,m.rgb,r);
   c+=mask*(.028*a+.072*pow(max(0.,1.-abs(grad.y*6.)),5.));
  }
  gl_FragColor=vec4(c,opacity*mix(1.,smoothstep(.0,.18,1.-v.y),matte)*smoothstep(0.,.042,v.y));
  #include <colorspace_fragment>
 }`})
 const plane=new T.Mesh(new T.PlaneGeometry(1,1),mat)
 plane.renderOrder=-5
 scene.add(plane)
 return {plane,u,target,reflect(renderer,camera){
  plane.visible=false;renderer.setRenderTarget(target);renderer.render(scene,camera)
  renderer.setRenderTarget(null);plane.visible=true
 }}
}
