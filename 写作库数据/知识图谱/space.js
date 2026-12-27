// Coordinates live in graph space, with Y up and the observer on the positive Z axis.
// The renderer, labels, dragging and the software fallback all share this camera.
const V3=THREE.Vector3, TAU=Math.PI*2;
const orbit={
 enabled:true,theta:0,phi:0,distance:1,auto:false,raf:0,last:0,pose:null,
 camera:new THREE.PerspectiveCamera(),q:new THREE.Quaternion(),group:new THREE.Group(),
 renderer:null,blocked:false,scene:new THREE.Scene(),gpu:null,active:null,
 first:true,axis:[],flatWidth:0,flatHeight:0,fit:1,framed:null
};
const angleLimit=Math.PI*.495;
const front={theta:-.21,phi:.145};
const noMotion=()=>matchMedia('(prefers-reduced-motion: reduce)').matches;
const dims=()=>Math.min(ww,hh);
const screenRadius=n=>orbit.enabled?(n.screenR||n.r):n.r;
const cssColor=(s,css)=>s.startsWith('var(')?css.getPropertyValue(s.slice(4,-1)).trim():s;
const orientation=()=>new THREE.Euler(orbit.phi,orbit.theta,0,'XYZ');
orbit.scene.add(orbit.group);

function layoutSpace(){
 const graph=world,{ns,hubs,all,small,es}=graph;
 const width=ww,height=hh,span=dims(),D=orbit.distance=.91*Math.hypot(ww,hh);
 const css=getComputedStyle(document.documentElement);
 const night=document.documentElement.dataset.theme==='night';
 const radius=small?.93:1.1, tilt=new THREE.Quaternion().setFromEuler(new THREE.Euler(front.phi,front.theta,0,'XYZ'));
 const back=tilt.clone().invert(),cx=width/2,cy=(height-(small?28:14))/2;
 const tier=[-.21,.14,-.18,.21,-.11,.2,-.21,.09];
 const hmap=new Map();
 for(let i=0;i<hubs.length;i++)hmap.set(hubs[i].id,tier[i%tier.length]);
 for(const n of ns){
  let z=0;
  if(!n.center){
   if(all){
    if(n.strong)z=hmap.get(n.id)||0;
    else z=(hmap.get('topic/'+P[n.pid].topic)||0)+Math.sin(n.order*2.39996+.38)*.147;
   }else if(hmap.has(n.id)) z=hmap.get(n.id);
   else z=.285*Math.cos(n.order*2.39996+.26)+(n.type==='c'?.07:0);
   if(ns.length===2)z=.13;
  }
  // Use a front-on reference pose to keep the first view legible. The rest of the
  // sphere is free to rotate. These spatial coordinates are not embedding axes.
  z*=span;
  const scale=(1-z/D)*(all?.968:.976);
  n.xyz=new V3((n.x-cx)*scale,(cy-n.y)*scale,z).applyQuaternion(back);
  n.anchor=n.xyz.clone();n.speed=new V3();
  n.radius=n.r*radius*(n.center?1.2:n.strong?1.09:1);
  n.ink=cssColor(n.color,css);
  n.rgb=new THREE.Color(n.ink).convertLinearToSRGB();
  n.inView=true;n.obscured=false;
 }
 // Three-dimensional damped spring relaxation. Each edge acts in X, Y and Z.
 // Anchors preserve the topic grouping even when semantic links cross clusters.
 if(layoutMode==='force'&&ns.length>2){
  const delta=new V3(),tmp=new V3(),rest={hub:.39,spoke:.178,proof:.21,cross:.29,similar:.39};
  for(const e of es){
   const original=e.a.anchor.distanceTo(e.b.anchor);
   e.rest=rest[e.style]?span*rest[e.style]:Math.max(span*.18,original*.89);
   e.strength=e.style==='similar'?.012:e.style==='proof'?.077:.042
  }
  for(let t=0;t<53;t++){
   for(const n of ns)n.speed.addScaledVector(tmp.subVectors(n.anchor,n.xyz),.28);
   for(const e of es){
    const {a,b}=e,len=delta.subVectors(b.xyz,a.xyz).length()||.1;
    const k=(len-e.rest)*e.strength/len;
    a.speed.addScaledVector(delta,k);b.speed.addScaledVector(delta,-k)
   }
   for(let i=0;i<ns.length-1;i++)for(let j=i+1;j<ns.length;j++){
    const a=ns[i],b=ns[j],len=delta.subVectors(b.xyz,a.xyz).length()||.1;
    const cut=a.radius+b.radius+span*.105;
    if(len>cut)continue;
    const k=(cut-len)*.075/len;
    a.speed.addScaledVector(delta,-k);b.speed.addScaledVector(delta,k)
   }
   for(const n of ns){
    if(!n.center)n.xyz.add(n.speed.multiplyScalar(.61));
    else n.speed.set(0,0,0)
   }
  }
 }
 // Distribute projected hit areas in the initial view without flattening depth.
 const p=ns.map(n=>{
  const v=n.xyz.clone().applyQuaternion(tilt),k=D/(D-v.z);
  return {n,x:cx+v.x*k,y:cy-v.y*k,k,z:v.z,r:n.radius*k}
 });
 for(let pass=0;pass<24;pass++){
  for(let i=0;i<p.length;i++){
   const a=p[i];
   for(let j=i+1;j<p.length;j++){
    const b=p[j],dx=b.x-a.x,dy=b.y-a.y,len=Math.hypot(dx,dy)||.01;
    const need=Math.max(small?24:36,a.r+b.r+(small?7:17));
    if(len>=need)continue;
    const mul=(need-len)*.55/len;
    if(!a.n.center){a.x-=dx*mul;a.y-=dy*mul}
    if(!b.n.center){b.x+=dx*mul;b.y+=dy*mul}
   }
   a.x=clamp(a.x,a.r+10,ww-a.r-10);a.y=clamp(a.y,a.r+10,hh-a.r-18);
   if(a.x>ww-185-a.r||a.x<(small?110:187)+a.r)a.y=Math.min(a.y,hh-61-a.r);
   if(a.x<(small?65:88)+a.r)a.y=Math.min(a.y,hh-(small?70:89)-a.r)
  }
 }
 for(const a of p){
  a.n.xyz.set((a.x-cx)/a.k,(cy-a.y)/a.k,a.z).applyQuaternion(back);
  a.n.rest3=a.n.xyz.clone();
 }
 for(const e of es){
  e.rgb=new THREE.Color(cssColor(e.color,css)).convertLinearToSRGB();
  e.control=new V3();
  e.alpha= e.style==='similar'?(all?.33:.63):e.style==='hub'?.49:e.style==='proof'?.92:e.style==='cross'?.42:all?.65:.7
 }
 graph.night=night;
}
function curveSpace(e){
 const a=e.a.xyz,b=e.b.xyz,dx=b.x-a.x,dy=b.y-a.y,dz=b.z-a.z;
 const turn=e.style==='similar'?.16*(e.i%2?1:-1):e.style==='cross'?-.17:e.style==='spoke'?.071*Math.sin(e.i*27):0;
 const m=e.control;
 m.lerpVectors(a,b,.5);m.x-=dy*turn;m.y+=dx*turn;
 m.z+=turn*Math.hypot(dx,dy,dz)*.46;
 return m
}
function project(v,out=new V3()){
 return out.copy(v).applyQuaternion(orbit.q).project(orbit.camera)
}
function updateProjection(){
 const camera=orbit.camera,D=orbit.distance;
 orbit.q.setFromEuler(orientation());orbit.group.quaternion.copy(orbit.q);
 // Fit the visible spheres for this angle before the user's zoom and pan.
 // Holding the scale while dragging a node keeps its center under the pointer.
 const point=new V3();
 if(!orbit.framed||orbit.framed.theta!==orbit.theta||orbit.framed.phi!==orbit.phi){
  let scale=1;
  for(const n of world.ns){
   point.copy(n.xyz).applyQuaternion(orbit.q);
   const k=D/Math.max(.03*D,D-point.z),r=n.radius*(n.strong?1.55:1);
   const h=hh/2-(point.y<0?Math.min(45,hh*.105):12);
   scale=Math.min(scale,(ww/2-11)/(k*(Math.abs(point.x)+r)),h/(k*(Math.abs(point.y)+r)))
  }
  orbit.fit=clamp(scale,.14,1);orbit.framed={theta:orbit.theta,phi:orbit.phi}
 }
 camera.position.set(0,0,D);camera.near=D*.03;camera.far=D*5;
 camera.aspect=ww/hh;camera.fov=2*Math.atan(hh/(2*D))*180/Math.PI;
 camera.zoom=cam.k*orbit.fit;camera.setViewOffset(ww,hh,-cam.x,-cam.y,ww,hh);
 camera.updateProjectionMatrix();camera.updateMatrixWorld(true);
 for(const n of world.ns){
  point.copy(n.xyz).applyQuaternion(orbit.q);
  n.depth=point.z;
  const stretch=camera.zoom*D/Math.max(D-point.z,D*.03);
  point.project(camera);
  n.x=(point.x+1)*ww/2;n.y=(1-point.y)*hh/2;n.ndcZ=point.z;
  n.screenR=n.radius*stretch;
  n.inView=point.z>=-1&&point.z<=1&&n.x>-n.screenR&&n.x<ww+n.screenR&&n.y>-n.screenR&&n.y<hh+n.screenR;
  n.obscured=false;
 }
 const ordered=[...world.ns].sort((a,b)=>b.depth-a.depth);
 for(let j=1;j<ordered.length;j++){
  const a=ordered[j];if(!a.inView)continue;
  for(let i=0;i<j;i++){
   const b=ordered[i];
   if(b.inView&&Math.hypot(a.x-b.x,a.y-b.y)<b.screenR*.92){a.obscured=true;break}
  }
 }
 for(const e of world.es){
  const q=project(e.control,point);
  e.px=(q.x+1)*ww/2;e.py=(1-q.y)*hh/2
 }
}
function dragSpace(n,x,y){
 const inv=orbit.q.clone().invert();
 const cursor=new V3(x/ww*2-1,1-y/hh*2,n.ndcZ).unproject(orbit.camera).applyQuaternion(inv);
 // Keep a dragged point in front of the near plane during a later orbit.
 n.xyz.copy(cursor.clampLength(0,orbit.distance*.81));
 updateSpaceGeometry();projectFrame()
}


// Reuse geometry and GPU allocations across navigation. The scene requires just
// a few draw calls regardless of how many papers are in the current neighborhood.
function enableSpaceRenderer(){
 if(orbit.renderer||orbit.blocked)return;
 const canvas=$('spacegl');
 try{
  const opts={alpha:true,antialias:true,powerPreference:'low-power',preserveDrawingBuffer:false};
  const gl=canvas.getContext('webgl2',opts);
  if(!gl){orbit.blocked=true;return}
  const renderer=new THREE.WebGLRenderer({...opts,context:gl,canvas});
  renderer.setClearColor(0,0);renderer.setPixelRatio(Math.min(devicePixelRatio||1,2));
  renderer.debug.onShaderError=()=>{orbit.blocked=true;requestAnimationFrame(useSoftware)};
  orbit.renderer=renderer;
  canvas.addEventListener('webglcontextlost',e=>{
   e.preventDefault();orbit.blocked=true;if(orbit.enabled)useSoftware()
  });
  canvas.addEventListener('webglcontextrestored',()=>{
   orbit.blocked=false;orbit.flatWidth=0;
   if(orbit.enabled)redraw(true)
  })
 }catch{orbit.blocked=true}
}
function createBundle(nodeCap,edgeCap){
 const group=orbit.group;
 const layers=[],materials=new Set();
 function layer(o){o.frustumCulled=false;group.add(o);layers.push(o);materials.add(o.material);return o}
 const bead=new THREE.ShaderMaterial({uniforms:{eye:{value:orbit.distance}},
 vertexShader:[
 'uniform float eye; varying vec3 paint, normalV; varying float farTone;',
 'void main(){',
 'vec4 p=modelViewMatrix*instanceMatrix*vec4(position,1.);',
 'paint=instanceColor;normalV=normalize(normalMatrix*mat3(instanceMatrix)*normal);',
 'farTone=clamp(1.+.60*(1.+p.z/eye),.65,1.15);',
 'gl_Position=projectionMatrix*p;}'].join('\n'),
 fragmentShader:[
 'varying vec3 paint,normalV;varying float farTone;',
 'void main(){vec3 n=normalize(normalV);',
 'vec3 l=normalize(vec3(-.48,.72,.60));',
 'float d=max(0.,dot(l,n));',
 'float rim=pow(max(0.,1.-max(n.z,0.)),2.5);',
 'float spec=pow(max(dot(n,normalize(l+vec3(0.,0.,1.))),0.),34.);',
 'float bright=max(paint.r,max(paint.b,paint.g));',
 'vec3 c=paint*(.42+.71*d+.38*rim+.16*max(n.z,0.));',
 'c+=vec3(.9,.98,1.)*(.67*spec+.29*rim+.08*pow(d,4.))*bright;',
 'gl_FragColor=vec4(c*farTone,1.);}'].join('\n')
 });
 const instance=(geom,mat,mul=1)=>{
  const o=layer(new THREE.InstancedMesh(geom,mat,nodeCap*mul));
  o.count=0;o.instanceMatrix.setUsage(THREE.DynamicDrawUsage);o.setColorAt(0,new THREE.Color(1,1,1));
  return o
 };
 const dots=instance(new THREE.SphereGeometry(1,32,22),bead);
 const gems=instance(new THREE.OctahedronGeometry(1.24,0),bead);
 const rings=instance(new THREE.TorusGeometry(1,.020,6,80),new THREE.MeshBasicMaterial({
  transparent:true,opacity:.77,depthWrite:false
 }),2);
 const buffer=(len,shape)=>{
  const geo=new THREE.BufferGeometry();
  for(const [key,n] of Object.entries(shape)){
   const at=new THREE.BufferAttribute(new Float32Array(len*n),n);
   at.setUsage(THREE.DynamicDrawUsage);geo.setAttribute(key,at)
  }
  geo.setDrawRange(0,0);return geo
 };
 const wireMat=new THREE.ShaderMaterial({transparent:true,depthWrite:false,
  vertexShader:'attribute vec4 ink;varying vec4 paint;void main(){paint=ink;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
  fragmentShader:'varying vec4 paint;void main(){gl_FragColor=paint;}'
 });
 const wires=layer(new THREE.LineSegments(buffer(2*40*edgeCap,{position:3,ink:4}),wireMat));
 const coronaMat=new THREE.ShaderMaterial({transparent:true,depthWrite:false,uniforms:{pixel:{value:1}},
  vertexShader:[
   'attribute vec4 ink; attribute float size; varying vec4 paint; uniform float pixel;',
   'void main(){vec4 v=modelViewMatrix*vec4(position,1.0);paint=ink;',
   'gl_PointSize=clamp(size*pixel*projectionMatrix[1][1]/max(-v.z,1.),1.,500.);gl_Position=projectionMatrix*v;}'
  ].join('\n'),
  fragmentShader:'varying vec4 paint;void main(){float q=length(gl_PointCoord-.5)*2.;float a=pow(max(0.,1.-q),3.2);gl_FragColor=vec4(paint.rgb,paint.a*a);}'
 });
 const coronas=layer(new THREE.Points(buffer(nodeCap,{position:3,ink:4,size:1}),coronaMat));
 const distanceField=buffer(740,{position:3,ink:4,size:1});
 const distant=layer(new THREE.Points(distanceField,new THREE.ShaderMaterial({
  transparent:true,depthWrite:false,
  vertexShader:'attribute vec4 ink; attribute float size; varying vec4 paint; void main(){paint=ink;gl_PointSize=size;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
  fragmentShader:'varying vec4 paint;void main(){float a=1.-smoothstep(.10,.5,length(gl_PointCoord-.5));gl_FragColor=vec4(paint.rgb,paint.a*a);}'
 })));
 distant.renderOrder=-4;coronas.renderOrder=-3;wires.renderOrder=-1;
 return {nodeCap,edgeCap,dots,gems,rings,wires,coronas,distant,
  dispose(){for(const l of layers){group.remove(l);l.geometry.dispose();if(l.isInstancedMesh)l.dispose()}
  for(const m of materials)m.dispose()}
 }
}
function spaceResources(){
 enableSpaceRenderer();
 if(orbit.blocked||!orbit.renderer)return;
 const {ns,es}=world;
 if(!orbit.gpu||orbit.gpu.nodeCap<ns.length||orbit.gpu.edgeCap<es.length){
  orbit.gpu?.dispose();orbit.gpu=createBundle(Math.max(80,ns.length),Math.max(128,es.length))
 }
 if(orbit.flatWidth!==ww||orbit.flatHeight!==hh){
  orbit.renderer.setSize(ww,hh,false);orbit.flatWidth=ww;orbit.flatHeight=hh
 }
 const pixel=orbit.renderer.getPixelRatio();
 const {distant,coronas}=orbit.gpu;
 orbit.gpu.dots.material.uniforms.eye.value=orbit.distance;
 coronas.material.uniforms.pixel.value=hh*.5*pixel;
 const geo=distant.geometry,{position,ink,size}=geo.attributes,random=d3.randomLcg(129);
 const num=Math.min(720,Math.round(ww*hh/1180));
 for(let i=0;i<num;i++){
  const depth=(1.12+2*random())*orbit.distance;
  position.setXYZ(i,(random()-.5)*ww*depth/orbit.distance,(random()-.5)*hh*depth/orbit.distance,orbit.distance-depth);
  const a=.12+random()*.40;
  if(world.night)ink.setXYZW(i,.57,.78,.95,a);else ink.setXYZW(i,.24,.40,.6,a*.78);
  size.setX(i,(.9+1.35*random())*pixel)
 }
 geo.setDrawRange(0,num);for(const v of Object.values(geo.attributes))v.needsUpdate=true
}
function updateSpaceGeometry(){
 for(const e of world.es)curveSpace(e);
 if(!orbit.enabled||!orbit.gpu||orbit.blocked)return;
 const {dots,gems,rings,wires,coronas}=orbit.gpu;
 const {ns,es}=world;
 const m=new THREE.Matrix4(),q=new THREE.Quaternion(),s=new V3(),paint=new THREE.Color();
 const active=orbit.active,keep=world.linksFor?.get(active);
 const samples=coronas.geometry.attributes;
 let aura=0;
 dots.count=gems.count=rings.count=0;
 for(const n of ns){
  const body=n.shape==='diamond'?gems:dots;
  const hot=n.id===active,shade=keep&&!keep.has(n.id),r=n.radius*(hot?1.13:1);
  const strength=shade?(world.night?.21:.39):1;
  paint.copy(n.rgb).multiplyScalar(strength);
  if(shade&&!world.night)paint.lerp(new THREE.Color(.91,.94,.98),.75);
  q.identity();if(n.shape==='diamond')q.setFromEuler(new THREE.Euler(.10,.42,.015));
  m.compose(n.xyz,q,s.setScalar(r));body.setMatrixAt(body.count,m);
  body.setColorAt(body.count++,paint);
  const beam=shade?.04:hot?.72:n.strong?.48:n.verified?.46:.29;
  samples.position.setXYZ(aura,n.xyz.x,n.xyz.y,n.xyz.z);
  samples.ink.setXYZW(aura,paint.r,paint.g,paint.b,world.night?beam:beam*.56);
  samples.size.setX(aura++,r*(n.strong?9.4:6.4));
  if(n.strong||n.verified||hot){
   const count=n.center?2:1;
   for(let j=0;j<count;j++){
    const spin=n.center?(j?-0.49:.37):.59*Math.sin(n.order*1.46);
    q.setFromEuler(new THREE.Euler(j?.65:1.03,.24,spin,'ZXY'));
    m.compose(n.xyz,q,s.setScalar(r*(n.center?(j?1.62:1.92):n.strong?1.63:1.5)));
    rings.setMatrixAt(rings.count,m);rings.setColorAt(rings.count++,n.rgb.clone().convertSRGBToLinear().multiplyScalar(shade?.11:1))
   }
  }
 }
 for(const o of [dots,gems,rings]){o.instanceMatrix.needsUpdate=true;o.instanceColor.needsUpdate=true}
 coronas.geometry.setDrawRange(0,aura);for(const attr of Object.values(samples))attr.needsUpdate=true;
 const {position,ink}=wires.geometry.attributes;
 let count=0;
 for(const e of es){
  const connects=e.a.id===active||e.b.id===active;
  const z=keep?(connects?.99:.073):e.alpha;
  const a=e.a.xyz,b=e.b.xyz,c=e.control;
  const segs=e.style==='similar'?40:e.style==='direct'||e.style==='hub'||e.style==='proof'?1:14;
  for(let j=0;j<segs;j++){
   if(e.style==='similar'&&j%2)continue;
   for(let k=j;k<j+2;k++){
    const t=k/segs,f=(1-t)*(1-t),g=2*t*(1-t),h=t*t;
    position.setXYZ(count,a.x*f+c.x*g+b.x*h,a.y*f+c.y*g+b.y*h,a.z*f+c.z*g+b.z*h);
    ink.setXYZW(count++,e.rgb.r,e.rgb.g,e.rgb.b,z)
   }
  }
 }
 wires.geometry.setDrawRange(0,count);position.needsUpdate=true;ink.needsUpdate=true
}
function drawSpace(){
 if(!orbit.enabled||orbit.blocked||!orbit.gpu)return;
 try{
  orbit.gpu.distant.quaternion.copy(orbit.q).invert().slerp(new THREE.Quaternion(),.135);
  orbit.renderer.render(orbit.scene,orbit.camera)
 }catch{orbit.blocked=true;useSoftware()}
}


// Browsers without WebGL still use the same 3D solver, camera and clipping.
function useSoftware(){
 if(!orbit.enabled||!world)return;
 stageEl.dataset.renderer='svg3d';
 for(const n of world.ns){
  const dot=n.el.querySelector('.node-dot'),id='sphere'+n.order;
  if(!$(id)){
   const fill=svgEl('radialGradient',{id,cx:'.33',cy:'.26',r:'.78'},$('defs'));
   for(const [t,c] of [[0,'#f6ffff'],[.24,n.ink],[.7,d3.color(n.ink).darker(.8).formatHex()],[.96,d3.color(n.ink).darker(1.8).formatHex()],[1,n.ink]]){
    svgEl('stop',{offset:t,'stop-color':c},fill)
   }
  }
  dot.setAttribute('fill','url(#'+id+')');
  if((n.strong||n.verified)&&!n.el.querySelector('.orbit-ring')){
   svgEl('ellipse',{class:'orbit-ring',rx:n.r*1.55,ry:n.r*.58,transform:'rotate('+(n.order%2?22:-24)+')',
    stroke:n.color,'stroke-opacity':.85,fill:'none','stroke-width':1,'pointer-events':'none'},n.el);
  }
 }
}
function prepareSpace(){
 layoutSpace();spaceResources();
 stageEl.dataset.renderer=orbit.blocked?'svg3d':'webgl';
 if(orbit.blocked)useSoftware();
 orbit.active=null;orbit.framed=null;updateProjection();updateSpaceGeometry()
}
function axes(){
 const points=[new V3(1,0,0),new V3(0,1,0),new V3(0,0,1)];
 const colors=['var(--rose)','var(--accent)','var(--cyan)'];
 if(!orbit.axis.length){
  svgEl('circle',{cx:42,cy:42,r:32,fill:'var(--layer)','fill-opacity':.53,stroke:'var(--line)','stroke-width':.8},$('gizmo'));
  for(let i=0;i<3;i++){
   const line=svgEl('line',{stroke:colors[i],'stroke-width':1.35},$('gizmo'));
   const end=svgEl('circle',{r:2.35,fill:colors[i],opacity:.66},$('gizmo'));
   const head=svgEl('g',{},$('gizmo'));
   svgEl('circle',{r:8,fill:colors[i]},head);
   svgEl('text',{y:4},head).textContent='XYZ'[i];
   orbit.axis.push({line,head,end})
  }
 }
 const depth=[];
 points.forEach((v,i)=>{
  const {line,head,end}=orbit.axis[i];v.applyQuaternion(orbit.q);
  const x=26*v.x,y=-26*v.y;
  line.setAttribute('x1',42-x);line.setAttribute('x2',42+x);
  line.setAttribute('y1',42-y);line.setAttribute('y2',42+y);
  end.setAttribute('cx',42-x);end.setAttribute('cy',42-y);
  head.setAttribute('transform','translate('+(42+x)+','+(42+y)+') scale('+(1+v.z*.15)+')');
  depth.push([v.z,head])
 });
 depth.sort((a,b)=>a[0]-b[0]).forEach(([,el])=>$('gizmo').append(el))
}
function projectFrame(){
 if(!orbit.enabled||!world?.ns[0]?.xyz)return;
 updateProjection();drawSpace();updatePositions();axes();
 $('scale').textContent=Math.round(cam.k*100)+'%';
}
function syncDimensions(){
 $('map').classList.toggle('spatial',orbit.enabled);
 const mode=orbit.enabled?'3':'2';
 stageEl.dataset.dimension=mode;
 if(!orbit.enabled)stageEl.dataset.renderer='svg2d';
 for(const b of $('dimension').children){
  const chosen=b.dataset.dimension===mode;
  b.classList.toggle('active',chosen);b.setAttribute('aria-pressed',String(chosen))
 }
 svg.setAttribute('aria-label',orbit.enabled?'三维关系网络，拖动或按方向键旋转，按住 Shift 拖动平移，按 Home 复位。点选节点展开。':'二维关系网络，拖动平移，点选节点展开。');
}
function setDimension(newMode){
 const next=newMode==='3';if(orbit.enabled===next)return;
 haltOrbit();dismissTip();world?.motion?.stop();
 orbit.enabled=next;
 syncDimensions();redraw();
 $('talk').textContent=next?'已进入三维图谱，拖动空白处旋转':'已切换至二维视图'
}
function tiltTo(theta,phi){
 orbit.theta=theta%TAU;orbit.phi=clamp(phi,-angleLimit,angleLimit);
 projectFrame()
}
function haltOrbit(){
 cancelAnimationFrame(orbit.raf);orbit.raf=0;orbit.last=0;
 orbit.auto=false;orbit.pose=null;
 const b=$('spin');
 if(b.getAttribute('aria-pressed')==='true'){
  b.setAttribute('aria-pressed','false');
  b.innerHTML=icon('orbit')+'<span>自动旋转</span>';
  b.title='自动旋转';b.setAttribute('aria-label',b.title)
 }
}
function animateOrbit(t){
 orbit.raf=0;
 if(!orbit.enabled||(!orbit.auto&&!orbit.pose))return;
 if(orbit.pose){
  const a=orbit.pose;
  if(a.start===null)a.start=t;
  const frac=Math.min(1,(t-a.start)/a.duration),progress=d3.easeCubicOut(frac);
  if(frac===1)tiltTo(front.theta,front.phi);
  else tiltTo(a.fromY+progress*a.turn,a.fromX+progress*a.tilt);
  if(frac>=1)orbit.pose=null;
 }else if(orbit.auto&&orbit.last&&!document.hidden&&!dragState&&!orbit.active&&!document.querySelector('dialog[open]')){
  tiltTo(orbit.theta+Math.min(48,t-orbit.last)*.00019,orbit.phi)
 }
 orbit.last=t;
 if(orbit.auto||orbit.pose)orbit.raf=requestAnimationFrame(animateOrbit)
}
function frontView(intro=false){
 haltOrbit();dismissTip();
 if(noMotion()){tiltTo(front.theta,front.phi);return}
 if(intro){orbit.theta=front.theta-.46;orbit.phi=front.phi-.2}
 const delta=(front.theta-orbit.theta);
 orbit.pose={start:null,duration:intro?990:515,fromY:orbit.theta,fromX:orbit.phi,turn:Math.atan2(Math.sin(delta),Math.cos(delta)),tilt:front.phi-orbit.phi};
 orbit.raf=requestAnimationFrame(animateOrbit)
}
function spin(){
 const start=!orbit.auto;haltOrbit();dismissTip();
 if(!start||!orbit.enabled)return;
 const b=$('spin');b.setAttribute('aria-pressed','true');b.title='暂停旋转';b.setAttribute('aria-label',b.title);
 b.innerHTML=icon('pause')+'<span>暂停旋转</span>';
 orbit.auto=true;orbit.raf=requestAnimationFrame(animateOrbit)
}
function resetOrbit(){
 haltOrbit();orbit.theta=front.theta;orbit.phi=front.phi;
 orbit.framed=null;
 if(orbit.enabled&&world?.ns[0]?.rest3){
  for(const n of world.ns)n.xyz.copy(n.rest3);
  updateSpaceGeometry()
 }
}
function emphasizeSpace(id){
 if(!orbit.enabled||!world?.linksFor)return;
 if(orbit.active===id)return;
 orbit.active=id;updateSpaceGeometry();drawSpace()
}
function startSpace(){
 syncDimensions();
 if(!orbit.enabled)return;
 $('camera').removeAttribute('transform');
 prepareSpace();projectFrame();
 if(orbit.first){orbit.first=false;if(world.ns.length>=4&&!noMotion())frontView(true)}
}
svg.addEventListener('contextmenu',e=>{if(orbit.enabled)e.preventDefault()});
svg.addEventListener('keydown',e=>{
 if(!orbit.enabled||e.altKey||e.metaKey||e.ctrlKey)return;
 const key=e.key;
 if(key==='Home'){e.preventDefault();resetCamera(true);return}
 const dir={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[key];
 if(!dir)return;
 e.preventDefault();haltOrbit();dismissTip();
 if(e.shiftKey){cam.x+=dir[0]*28;cam.y+=dir[1]*28;moveCamera()}
 else tiltTo(orbit.theta+dir[0]*.155,orbit.phi+dir[1]*.155)
});
