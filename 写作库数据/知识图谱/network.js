let world, state=['home'], cam={x:0,y:0,k:1}, semantic=true,labels=true,dragState=null;
let ww=920,hh=640;
const svg=$('net'), stageEl=$('stage');
const clamp=(v,l,r)=>Math.max(l,Math.min(r,v));
const pairKey=(a,b)=>[a,b].sort().join('|');
const wordColors={p:'var(--paper)',t:'var(--table)',f:'var(--fig)',c:'var(--claim)',s:'var(--para)',u:'var(--para)',n:'var(--note)'};
const senses={p:'论文',t:'表格',f:'插图',c:'主张',s:'章节',u:'正文',n:'笔记'};
function makeGraph(){
 let ns=[],es=[],seen=new Set(),by=new Map(),hubs=[],edgeSet=new Set();
 const [kind,ref,key,sub]=state,all=kind==='home'||(kind==='papers'&&paperGroup==='all'),small=ww<560;
 function node(id,title,type,full,color,r,tip='',extra={}){
  if(by.has(id))return by.get(id);
  const d={id,title,type,full:full||title,color,r,tip,order:ns.length,x:0,y:0,...extra};
  ns.push(d);by.set(id,d);return d
 }
 function edge(a,b,meaning,style='direct',color=''){
  if(!a||!b||a===b||!by.has(a)||!by.has(b))return;
  const id=pairKey(a,b);
  if(edgeSet.has(id))return;
  es.push({a:by.get(a),b:by.get(b),meaning,style,color:color||by.get(b).color,i:es.length});edgeSet.add(id)
 }
 const get=id=>by.get(id);
 const root=(id,label,full,color,type='center')=>node(id,label,type,full,color,small?15:19,'',{strong:true,center:true});
 function paper(id){
  const d=P[id];return node('paper/'+id,d.short,'p',d.title,colors(id),all?(small?4:6)+Math.min(4,Math.sqrt(Math.max(0,Object.keys(d.targets).length-2))*.86):10,
   pshort(id)+' · '+d.author+' · '+Object.keys(d.targets).length+' 个图表',{pid:id});
 }
 function target(id,k){
  const v=P[id].targets[k],c=tc(k);
  return node('item/'+id+'/'+k,k,k.startsWith('图')?'f':'t',k+' · '+targetTitle(v),c,v.claims.length?11:8,'PDF 第 '+dot(v)+' 页 · 正文提及 '+v.mentions.length+' 处',{verified:!!v.claims.length});
 }
 function claim(id){
  const c=C[id];return node('claim/'+id,id+' · '+c.relation,'c',c.question,lbl(c.relation),10,c.relation+' · '+pshort(c.paper)+' '+c.target,{shape:'diamond'});
 }
 function unit(id){
  const d=R[id],orig=d.kind==='原文',title=orig?'原文 '+id.split('-').pop():d.kind+' · '+d.section;
  return node('unit/'+id,title,orig?'u':'n',cut(d.text,92),orig?wordColors.u:wordColors.n,8,d.section+' · PDF 第 '+dot(d)+' 页');
 }
 function mention(pid,k,j){
  const e=P[pid].targets[k].mentions[j],same=P[pid].targets[k].mentions.filter(t=>t.page===e.page);
  return node('mention/'+pid+'/'+k+'/'+j,'第 '+e.page+' 页'+(same.length>1?' · 行 '+(same.indexOf(e)+1):''),'u',e.line,wordColors.u,9,'正文提及 · '+k);
 }
 function section(pid,s){return node('section/'+pid+'/'+s,s,'s',s+' · '+bySec[pid][s].length+' 条原文',wordColors.s,8,'章节 · '+P[pid].short)}
 function similarity(){
  if(!semantic)return;
  for(const [a,b,v] of pairs)edge('paper/'+a,'paper/'+b,'相似 '+v.toFixed(3),'similar','var(--muted)');
 }
 function group(id){
  let t=G[id];return node('topic/'+id,t.name,'topic',t.name,tone(id),small?12:16,t.members.length+' 篇 · 题名归类',{strong:true,topic:id});
 }
 const pid='paper/'+ref;
 if(all){
  root(kind,'研究论文',T.papers+' 篇研究型论文','var(--accent)');
  for(const t of groups){
   const g=group(t.code);hubs.push(g);
   for(const id of t.members){paper(id);edge(g.id,'paper/'+id,'主题归类','spoke')}
   edge(kind,g.id,'导航','hub',g.color)
  }
  similarity();
 }else if(kind==='find'){
  const data=groupedHits(ref,key,sub),name=(sub?pshort(sub)+' · ':'')+cut(ref,10);
  const r=root(state.join('/'),name,ref+' · '+data.count+' 项文字匹配','var(--accent)');
  if(!sub){
   for(const [id,rows] of data.rows){
    const radius=6+Math.min(10,Math.sqrt(rows.length)*1.65);
    const dest=findPath(ref,key,id),label=P[id].short+' · '+rows.length;
    const n=node(dest,label,'p',P[id].title,colors(id),radius,pshort(id)+' · '+rows.length+' 项文字匹配',{pid:id});
    edge(r.id,n.id,'命中')
   }
  }else{
   edge(r.id,paper(sub).id,'所属论文');
   for(const hit of data.local.slice(page*10,page*10+10)){
    const [t,i,j]=hit.path.split('/');
    const n=t==='section'?section(i,j):t==='item'?target(i,j):t==='claim'?claim(i):t==='unit'?unit(i):paper(i);
    if(t==='unit'){n.full=hitText(hit,ref);n.tip=hit.desc}
    edge(r.id,n.id,'命中')
   }
  }
 }else if(kind==='topic'||kind==='papers'){
  const code=kind==='topic'?ref:paperGroup;
  const t=G[code],r=group(code);r.center=true;r.r=18;
  for(const id of t.members){paper(id);edge(r.id,'paper/'+id,'归类')}
  similarity()
 }else if(kind==='paper'){
  const d=P[ref],n=paper(ref);n.center=n.strong=true;n.r=19;
  const keys=Object.keys(d.targets);
  for(const k of keys)edge(pid,target(ref,k).id,'收录');
  for(const cid of d.claims){
    const cc=claim(cid);
    edge('item/'+ref+'/'+C[cid].target,cc.id,C[cid].relation,'proof',cc.color);
    cc.bind='item/'+ref+'/'+C[cid].target
  }
  for(const s of secs(ref))edge(pid,section(ref,s).id,'章节');
  if(semantic)for(const [id,val] of d.neighbours)edge(pid,paper(id).id,'相似 '+val.toFixed(3),'similar','var(--muted)');
 }else if(kind==='item'){
  const d=P[ref].targets[key],n=target(ref,key);n.center=n.strong=true;n.r=18;
  edge(n.id,paper(ref).id,'所属论文');
  for(let j=0;j<d.mentions.length;j++)edge(n.id,mention(ref,key,j).id,'正文提及');
  for(const cid of d.claims)edge(n.id,claim(cid).id,C[cid].relation,'proof');
  for(const uid of d.linked||[])edge(n.id,unit(uid).id,'登记关联');
  if(R[d.note])edge(n.id,unit(d.note).id,'解读');
  for(const cid of d.claims)for(const uid of C[cid].refs)edge('claim/'+cid,'unit/'+uid,'已核来源','cross',lbl(C[cid].relation));
 }else if(kind==='claim'){
  const c=C[ref],n=claim(ref);n.center=n.strong=true;n.r=17;
  edge(n.id,target(c.paper,c.target).id,c.relation,'proof');
  for(const uid of c.refs)edge(n.id,unit(uid).id,'已核来源');
  edge(n.id,paper(c.paper).id,'所属论文');
 }else if(kind==='mention'){
  const n=mention(ref,key,Number(sub)),e=P[ref].targets[key].mentions[sub];n.center=n.strong=true;n.r=17;
  edge(n.id,target(ref,key).id,'提及');edge(n.id,paper(ref).id,'所属论文');
  for(const uid of parentRefs[ref+'/'+e.parent]||[])edge(n.id,unit(uid).id,'同一段落');
 }else if(kind==='section'){
  const n=section(ref,key);n.center=n.strong=true;n.r=17;
  edge(n.id,paper(ref).id,'所属论文');
  for(const uid of bySec[ref][key].slice(page*10,page*10+10))edge(n.id,unit(uid).id,'原文');
 }else if(kind==='unit'){
  const d=R[ref],n=unit(ref);n.center=n.strong=true;n.r=17;
  edge(n.id,paper(d.paper).id,'所属论文');
  if(d.kind==='原文')edge(n.id,section(d.paper,d.section).id,'所在章节');
  for(const uid of d.refs||[])edge(n.id,unit(uid).id,'关联原文');
  for(const uid of backNotes[ref]||[])edge(n.id,unit(uid).id,'写作笔记');
  for(const [path,label] of associations[ref]||[]){
   const [type,code,k]=path.split('/');
   if(type==='claim')edge(n.id,claim(code).id,'已核来源');
   else edge(n.id,target(code,k).id,label.endsWith('所在段')?'同一段落':'关联图表');
  }
 }else if(kind==='claims'||kind==='missing'||kind==='targets'){
  const isC=kind==='claims',items=isC?concepts.filter(id=>relFilter==='全部'||C[id].relation===relFilter):kind==='targets'?visibleFigures().slice(page*10,page*10+10):missing;
  const mainLabel=kind==='targets'?(items.length?'图表目录':'暂无匹配'):isC?'核对记录':'待核图表';
  const center=root(kind,mainLabel,mainLabel,isC?'var(--claim)':kind==='targets'?'var(--fig)':'var(--yellow)');
  let cluster=new Map();
  for(const val of items){
   const id=isC?C[val].paper:val[0],paperNode=paper(id);
   const n=isC?claim(val):target(id,val[1]);
   if(!isC)n.title=pshort(id)+' · '+val[1];
   if(!cluster.has(id))cluster.set(id,[]);
   cluster.get(id).push(n);
   edge(center.id,paperNode.id,'论文');edge(paperNode.id,n.id,isC?C[val].relation:kind==='targets'?'收录':'待核');
  }
  for(const [id,children] of cluster){let pn=get('paper/'+id);pn.children=children;hubs.push(pn)}
 }
 for(const e of es){seen.add(e.a.type);seen.add(e.b.type)}
 return {kind,ns,es,by,hubs,seen,all,small};
}
function position(){
 const {ns,kind,by,hubs,all,small}=world;
 const center=ns.find(n=>n.center),W=ww,H=hh-(small?27:18),cx=W/2,cy=H/2;
 const place=(n,x,y)=>{n.x=x;n.y=y};
 place(center,cx,cy);
 if(all){
  const slots=[[.184,.235],[.49,.164],[.807,.225],[.846,.505],[.788,.793],[.493,.831],[.195,.78],[.151,.489]];
  const radiusX=Math.min(136,W*.123),radiusY=Math.min(110,H*.129);
  for(let i=0;i<hubs.length;i++){
   const g=hubs[i],d=G[g.topic],num=d.members.length;
   const step=2*Math.PI/hubs.length;
   let [x,y]=hubs.length===8?slots[i]:[.5+.34*Math.cos(i*step+3.91),.5+.345*Math.sin(i*step+3.91)];
   if(W<480&&hubs.length===8)[x,y]=[[.185,.2],[.51,.145],[.805,.21],[.8,.492],[.796,.78],[.49,.828],[.174,.779],[.182,.491]][i];
   place(g,x*W,y*H);
   g.area=Math.min(radiusX*1.8,radiusY*2.2);
   for(let j=0;j<num;j++){
    const n=by.get('paper/'+d.members[j]);
    const ang=(j/num)*Math.PI*2+i*.8+.33+(j%2===0?.065:-.065);
    const m=.83+.17*Math.sin((i+3)*(j+2)*1.55);
    place(n,g.x+Math.cos(ang)*radiusX*m,g.y+Math.sin(ang)*radiusY*(.91+.14*Math.sin(ang*3)));
   }
  }
 }else if(kind==='claims'||kind==='missing'||kind==='targets'){
  let total=hubs.reduce((a,b)=>a+Math.max(b.children.length,1.2),0),offset=0;
  for(const g of hubs){
   const n=g.children.length,weight=Math.max(n,1.2),a=((offset+weight/2)/total-.25)*2*Math.PI;
   place(g,cx+Math.cos(a)*W*.245,cy+Math.sin(a)*H*.252);
   g.children.forEach((c,i)=>{
    let b=((offset+(i+.5)*weight/n)/total-.25)*2*Math.PI;
    place(c,cx+Math.cos(b)*W*.406,cy+Math.sin(b)*H*.41)
   });offset+=weight;
  }
 }else{
  let leaves=ns.filter(n=>!n.center&&!n.bind);
  const len=leaves.length;
  let total=leaves.reduce((v,n)=>v+(n.type==='p'?1.48:1)+ns.filter(x=>x.bind===n.id).length*.4,0);
  let cur=0;
  const many=len>16;
  for(let i=0;i<len;i++){
   const n=leaves[i],children=ns.filter(x=>x.bind===n.id);
   let weight=(n.type==='p'?1.48:1)+children.length*.4;
   let a=(cur+weight/2)/total*2*Math.PI-Math.PI/2-.2;
   if(len<=2)a=(i*2+1)*Math.PI/2;
   if(len===3)a=(-.5+i*2/3)*Math.PI;
   const r=children.length?.275:many&&i%2?.302:many?.419:len>8?.365:.34;
   const rx=Math.min(W*r,H*r*1.35),ry=Math.min(H*r,W*r*1.26);
   place(n,cx+Math.cos(a)*rx,cy+Math.sin(a)*ry);
   children.forEach((ch,j)=>{
    const b=a+(j-(children.length-1)/2)*.192;
    place(ch,cx+Math.cos(b)*W*.445,cy+Math.sin(b)*H*.445)
   });
   cur+=weight;
  }
 }
 if(layoutMode==='force')solveForces(world,W,H);
 // Separate colliding hit areas deterministically without running a perpetual simulation.
 for(let it=0;it<44;it++){
  for(let i=0;i<ns.length;i++){
   const a=ns[i];
   for(let j=i+1;j<ns.length;j++){
    const b=ns[j],dx=b.x-a.x,dy=b.y-a.y,len=Math.hypot(dx,dy)||.01;
    const margin=Math.max(a.r+b.r+(small?8:14),small?25:33);
    if(len>=margin)continue;
    const coeff=(margin-len)/len*.53;
    if(!a.center){a.x-=dx*coeff;a.y-=dy*coeff}
    if(!b.center){b.x+=dx*coeff;b.y+=dy*coeff}
   }
   a.x=clamp(a.x,17,W-17);a.y=clamp(a.y,16,H-16);
   if(a.x>W-174-a.r&&a.y>hh-56-a.r)a.y=hh-56-a.r;
  }
 }
 for(const n of ns){n.x0=n.x;n.y0=n.y}
}
const svgEl=(name,attrs,container)=>{
 let element=document.createElementNS('http://www.w3.org/2000/svg',name);
 for(let [k,v] of Object.entries(attrs))element.setAttribute(k,String(v));
 if(container)container.appendChild(element);return element
};
const labelCanvas=document.createElement('canvas').getContext('2d');
function nodeFace(n,dimensions,area){
 let {r,color,shape}=n;
 const g=svgEl('g',{class:'vertex','data-node':n.id,role:'button',tabindex:0,'aria-label':n.full+' '+n.tip},area);
 n.el=g;
 svgEl('circle',{r:Math.max(r+8,dimensions?15:13),fill:'transparent'},g);
 if(n.strong||n.verified)svgEl('circle',{r:r+5,fill:color,'fill-opacity':.1,stroke:color,'stroke-width':.9,'stroke-opacity':.4},g);
 svgEl('circle',{r:r+4,fill:'none',class:'halo',opacity:0,stroke:color},g);
 if(shape==='diamond'){
  svgEl('rect',{x:-r*.79,y:-r*.79,width:r*1.58,height:r*1.58,transform:'rotate(45)',rx:r*.21,fill:color,class:'node-dot'},g);
 }else{
  svgEl('circle',{r,fill:color,class:'node-dot'},g);
 }
 if(n.strong){
  let iconName=n.center?(world.kind==='find'?'search':n.type==='p'?'doc':n.type==='topic'?'book':n.type==='t'?'table':n.type==='f'?'fig':n.type==='c'?'check':n.type==='u'||n.type==='n'?'doc':'graph'):'book';
  let ic=svgEl('g',{color:'var(--bg)',fill:'none',stroke:'currentColor','stroke-linecap':'round','stroke-linejoin':'round','stroke-width':2,transform:'scale('+(r/20+.065)+') translate(-12 -12)'},g);
  ic.innerHTML=icons[iconName];
 }
}
function startDraw(){
 const {small,ns,es,hubs,kind,all}=world;
 for(const id of ['nodes','captions','links','clouds','edgeText','defs'])$(id).replaceChildren();
 const bg=$('clouds');
 for(const n of ns.filter(d=>d.strong)){
  const id='orb'+n.order;
  const radial=svgEl('radialGradient',{id},$('defs'));
  svgEl('stop',{offset:0,'stop-color':n.color,'stop-opacity':n.center?.145:.125},radial);
  svgEl('stop',{offset:1,'stop-color':n.color,'stop-opacity':0},radial);
  n.glow=svgEl('circle',{r:n.area||Math.min(ww,hh)*.37,fill:'url(#'+id+')'},bg);
 }
 for(const e of es){
  const sim=e.style==='similar',cross=e.style==='cross';
  let weight=e.style==='hub'?1.35:sim?1.05:e.style==='proof'?1.95:1.32;
  const op=sim?(all?.38:.63):cross?.4:e.style==='hub'?.34:all?.53:.61;
  e.el=svgEl('path',{class:'edge',stroke:e.color,'stroke-opacity':1,'stroke-width':weight,opacity:op,fill:'none','stroke-dasharray':sim?'4 5':'none','stroke-linecap':'round'},$('links'));
  if(!all&&!['claims','missing','find'].includes(kind)&&e.meaning!=='归类'&&!cross&&ns.length<= (small?7:14)){
   e.tag=svgEl('text',{'text-anchor':'middle',class:'edge-label'},$('edgeText'));e.tag.textContent=e.meaning
  }
 }
 for(const n of ns){nodeFace(n,small,$('nodes'))}
 const linksFor=new Map(ns.map(n=>[n.id,new Set([n.id])]));
 for(const e of es){linksFor.get(e.a.id).add(e.b.id);linksFor.get(e.b.id).add(e.a.id)}
 world.linksFor=linksFor;
 drawLegend();startSpace();
 if(!orbit.enabled){updatePositions();moveCamera()}
}
function updatePositions(){
 for(const n of world.ns){
  const scale=orbit.enabled?n.screenR/n.r:1;
  n.el.setAttribute('transform','translate('+n.x+','+n.y+')'+(orbit.enabled?' scale('+scale+')':''));
  if(orbit.enabled){
   n.el.style.visibility=n.inView&&!n.obscured?'':'hidden';
   n.el.setAttribute('data-depth',n.depth.toFixed(3));
   n.el.setAttribute('data-xyz',n.xyz.toArray().map(x=>x.toFixed(2)).join(','));
   const hit=n.el.firstElementChild;
   hit.setAttribute('r',Math.max(n.r+2.5,(world.small?13:11)/scale));
  }
  if(n.glow){n.glow.setAttribute('cx',n.x);n.glow.setAttribute('cy',n.y)}
 }
 for(const e of world.es){
  const {a,b}=e,dx=b.x-a.x,dy=b.y-a.y,span=Math.hypot(dx,dy);
  const curve=e.style==='similar'?.165*Math.sign((e.i%2)-.5):e.style==='cross'?-.16:e.style==='spoke'?.064*Math.sin(e.i*27):0;
  const x=orbit.enabled?e.px:(a.x+b.x)/2-curve*dy,y=orbit.enabled?e.py:(a.y+b.y)/2+curve*dx;
  e.el.setAttribute('d','M'+a.x+','+a.y+'Q'+x+','+y+' '+b.x+','+b.y);
  if(e.tag){
   e.tagX=(a.x+b.x+2*x)/4;e.tagY=(a.y+b.y+2*y)/4;
   e.tag.setAttribute('x',e.tagX);e.tag.setAttribute('y',e.tagY+4);
  }
 }
 placeLabels();
}
function placeLabels(){
 const {ns,es,all,small}=world,Q=$('captions');Q.replaceChildren();
 const obs=ns.map(n=>{const r=screenRadius(n)+3;return [n.x-r,n.y-r,n.x+r,n.y+r]});
 if(ww>195)obs.push([ww-184,hh-47,ww+1,hh]);
 if(orbit.enabled)obs.push([0,hh-(small?72:94),small?72:94,hh],[0,hh-48,small?112:192,hh]);
 const overlaps=([l,t,r,b],gap=1)=>obs.some(o=>l<o[2]+gap&&r>o[0]-gap&&b>o[1]-gap&&t<o[3]+gap);
 const sorted=[...ns].sort((a,b)=>Number(!!b.strong)-Number(!!a.strong)||Number(b.pid==='R23'||b.pid==='R07')-Number(a.pid==='R23'||a.pid==='R07')||b.r-a.r||a.order-b.order);
 const textsize=small?11:ww>970?12.5:11.8;
 const limits={};
 const quota=cam.k>=1.55?100:small?1:ww>920?3:2;
 for(let n of sorted){
  n.caption=null;
  if(orbit.enabled&&(!n.inView||n.obscured||n.x<0||n.x>ww||n.y<0||n.y>hh))continue;
  let strong=!!n.strong;
  if(!labels&&!strong)continue;
  if(!strong&&all&&(limits[P[n.pid].topic]||0)>=quota)continue;
  const size=(strong?(small?12.2:ww>970?14.6:13.5):textsize);
  const title=n.title,weight=strong?640:500;
  labelCanvas.font=weight+' '+size+'px "Segoe UI","Microsoft YaHei UI",sans-serif';
  let w=labelCanvas.measureText(title).width+4+title.length*.2, height=size+3;
  let gap=screenRadius(n)+(strong?(orbit.enabled?13:9):7);
  const sx=n.x>ww*.5?1:-1,sy=n.y>hh*.5?1:-1;
  let opts=strong?[[0,1],[0,-1],[1,0],[-1,0],[.4,1],[-.4,1],[.4,-1],[-.4,-1],[.7,1],[-.7,1],[.7,-1],[-.7,-1]]:[[sx,0],[0,sy],[0,-sy],[-sx,0],[sx,sy],[-sx,-sy],[sx,-sy],[-sx,sy]];
  let pick=null;
  for(const [dx,dy] of opts){
   let x=n.x+dx*(gap*(dy?.68:1)+w/2),y=n.y+dy*(gap*(dx&&!strong?.68:1)+height/2);
   let box=[x-w/2,y-height/2,x+w/2,y+height/2];
   if(box[0]<5||box[2]>ww-5||box[1]<1||box[3]>hh-1||overlaps(box,strong?0:2.5))continue;
   pick={x,y,box};break
  }
  if(!pick){
   if(!strong)continue;
   if(orbit.enabled&&!n.center&&(Math.abs(orbit.theta-front.theta)>.05||Math.abs(orbit.phi-front.phi)>.05||cam.k!==1))continue;
   if(small&&all&&!n.center){
    for(const s of [1,-1]){
     const x=clamp(n.x,w/2+5,ww-w/2-5),y=n.y+s*(gap+height/2);
     const box=[x-w/2,y-height/2,x+w/2,y+height/2];
     if(box[1]>1&&box[3]<hh-1&&!overlaps(box,-4)){pick={x,y,box};break}
    }
   }
  }
  if(!pick){
   let x=clamp(n.x,w/2+4,ww-w/2-4),y=n.y+gap+height/2;
   if(y+height/2>hh-2)y=n.y-gap-height/2;
   pick={x,y,box:[x-w/2,y-height/2,x+w/2,y+height/2]}
  }
  const o=svgEl('g',{class:strong?'caption strong':'caption','data-node':n.id,'aria-hidden':'true'},Q);
  const t=svgEl('text',{x:pick.x,y:pick.y+size*.35,'font-size':size,fill:strong?(n.center?'var(--ink)':n.color):'var(--node-text)','text-anchor':'middle'},o);
  t.textContent=title;n.caption=o;obs.push(pick.box);
  if(orbit.enabled){
   if(!strong)o.setAttribute('opacity',clamp(.94+.54*n.depth/orbit.distance,.69,1));
   if(orbit.active&&!world.linksFor.get(orbit.active)?.has(n.id))o.classList.add('dim');
   if(orbit.active===n.id)o.classList.add('active')
  }
  if(!strong&&all){let code=P[n.pid].topic;limits[code]=(limits[code]||0)+1}
 }
 for(const e of es){
  if(!e.tag)continue;
  const w=6*e.meaning.length,box=[e.tagX-w,e.tagY-7,e.tagX+w,e.tagY+7];
  const hide=overlaps(box,1)||!labels;
  e.tag.setAttribute('visibility',hide?'hidden':'visible');
  if(!hide)obs.push(box)
 }
}
function moveCamera(){
 if(orbit.enabled){projectFrame();return}
 $('camera').setAttribute('transform','translate('+cam.x+','+cam.y+') scale('+cam.k+')');
 $('scale').textContent=Math.round(cam.k*100)+'%';
}
function resetCamera(layout=false){
 cam={k:1,x:0,y:0};
 if(orbit.enabled){
  if(layout)resetOrbit();moveCamera();dismissTip();return
 }
 if(layout){position();updatePositions()}
 moveCamera()
}
function zoom(f,x=ww/2,y=hh/2){
 const prev=cam.k;
 cam.k=clamp(cam.k*f,.45,4.5);
 if(orbit.enabled){haltOrbit();x-=ww/2;y-=hh/2}
 cam.x=x-(x-cam.x)*cam.k/prev;cam.y=y-(y-cam.y)*cam.k/prev;
 if(!orbit.enabled&&(cam.k>=1.55)!==(prev>=1.55))placeLabels();
 moveCamera();dismissTip()
}
function drawLegend(){
 const {all,seen,es}=world;
 const entry=(sample,label)=>'<span class="legend-item">'+sample+h(label)+'</span>';
 const dash=es.some(e=>e.style==='similar');
 let html='';
 if(all)html+=entry('<i class="pin ring" style="--tone:var(--accent)"></i>','主题')+entry(pin('var(--cyan)'),'论文')+entry('<i class="edge-sample"></i>','归类');
 else for(const [type,label] of Object.entries(senses)){
  if(!seen.has(type))continue;
  html+=entry(type==='c'?'<span style="color:var(--claim)">◆</span>':pin(wordColors[type]),label)
 }
 if(dash)html+=entry('<i class="edge-sample dash"></i>',all?'互为近邻 · '+pairs.length+' 对':'语义相似');
 if(world.kind==='find')html+=entry('<i class="edge-sample"></i>',state[3]?'所属论文与匹配项':'文字匹配');
 $('legend').innerHTML=html+'<span class="hint">'+(orbit.enabled?'拖动旋转 · Shift 平移 · 滚轮缩放':'点选展开 · 拖动平移 · 滚轮缩放')+'</span>';
 $('semantic').hidden=!['home','paper','topic','papers'].includes(world.kind);
 $('semantic').setAttribute('aria-pressed',String(semantic));
 $('labels').setAttribute('aria-pressed',String(labels))
}
function redraw(saveCam=false){
 syncDimensions();
 ww=Math.max(1,stageEl.clientWidth);hh=Math.max(1,stageEl.clientHeight);
 if(ww<80||hh<80)return;
 svg.setAttribute('viewBox','0 0 '+ww+' '+hh);
 world?.motion?.stop();
 if(!saveCam){
  haltOrbit();orbit.theta=front.theta;orbit.phi=front.phi;
  cam={x:0,y:0,k:1};
 }
 orbit.active=null;
 world=makeGraph();position();startDraw();dismissTip()
}
function illuminate(id){
 if(!world?.linksFor)return;
 emphasizeSpace(id);
 const keep=world.linksFor.get(id);
 for(const n of world.ns)for(const el of [n.el,n.caption]){
  if(!el)continue;
  el.classList.toggle('dim',!!keep&&!keep.has(n.id));
  el.classList.toggle('active',n.id===id)
 }
 for(const e of world.es){
  const near=e.a.id===id||e.b.id===id;
  e.el.classList.toggle('dim',!!keep&&!near);e.el.classList.toggle('lit',near)
 }
}
