import sharp from 'sharp'
import {copyFileSync,writeFileSync,mkdtempSync,rmSync,chmodSync} from 'node:fs'
import {tmpdir} from 'node:os'
import {execFileSync} from 'node:child_process'
const out='../static/pond/'
for(const ext of ['wasm','js'])copyFileSync('node_modules/three/examples/jsm/libs/basis/basis_transcoder.'+ext,out+'basis_transcoder.'+ext)
// Radiance RGBE environment. Studio light cards separated by deep green flags.
const W=384,H=W/2,hd=Buffer.alloc(W*H*4)
for(let y=0;y<H;y++)for(let x=0;x<W;x++){
 const a=x/W*6.283,b=(.5-y/H)*Math.PI
 const box=(c,d,w,h,p)=>p*Math.exp(-(((a-c)/w)**8+((b-d)/h)**8))
 const energy=.07+.46*Math.max(b,0)+box(1.6,.68,.59,.22,6)+box(3.12,.28,.165,.79,9)+box(5.31,.45,.32,.88,12)+box(4.26,.33,.41,.19,1.9)+box(2,-.68,1.9,.27,1.4)+box(4.95,-.31,.71,.043,2.1)
 const e=Math.ceil(Math.log2(energy)),v=Math.min(255,Math.round(energy*256/2**e))
 hd.set([v*(b>0?.98:.64),v,v*.94,e+128],(y*W+x)*4)
}
writeFileSync(out+'gallery.hdr',Buffer.concat([Buffer.from('#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y '+H+' +X '+W+'\n'),hd]))
// Etched radial foil for the platforms, linear roughness values.
const n=512,data=Buffer.alloc(n*n*3)
for(let y=0;y<n;y++)for(let x=0;x<n;x++){
 const r=Math.hypot(x-256,y-256),a=Math.atan2(y-256,x-256)
 let v=145+Math.cos(r*2.7)*25+Math.cos(a*80)*12
 if(Math.abs(Math.sin(a*16+.14*Math.sin(r*.07)))<.055||Math.abs(r%44-38)<1)v=240
 data.fill(v,(y*n+x)*3,(y*n+x+1)*3)
}
const dir=mkdtempSync(tmpdir()+'/pond-'),path=dir+'/foil.png'
await sharp(data,{raw:{width:n,height:n,channels:3}}).png().toFile(path)
const bin='node_modules/basisu/bin/'+process.platform+'/'+process.arch+'/basisu'
chmodSync(bin,0o755)
execFileSync(bin,['-ktx2','-linear','-mipmap','-file',path,'-output_file',out+'foil.ktx2'])
rmSync(dir,{recursive:true})
