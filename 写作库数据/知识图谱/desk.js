// Tabler navigation and data views share the same addressable nodes as the canvas.
let paperGroup='all', figureGroup='all', figureFilter='all',layoutMode='force';
const catalog=pc.flatMap(pid=>Object.keys(P[pid].targets).map(key=>[pid,key]));
const visiblePapers=()=>paperGroup==='all'?pc:G[paperGroup].members;
function visibleFigures(){
 return catalog.filter(([pid,key])=>{
  const x=P[pid].targets[key];
  if(figureGroup!=='all'&&pid!==figureGroup)return false;
  if(figureFilter==='pics')return key.startsWith('图');
  if(figureFilter==='tables')return key.startsWith('表');
  if(figureFilter==='previews')return !!x.previews?.length;
  if(figureFilter==='claims')return !!x.claims.length;
  if(figureFilter==='gap')return !x.mentions.length;
  return true
 });
}
function selectMenu(name,label,value,choices){
 return '<label class="form-label desk-filter"><span>'+h(label)+'</span><select class="form-select form-select-sm" id="'+name+'">'+choices.map(([id,val])=>'<option value="'+h(id)+'" '+(value===id?'selected':'')+'>'+h(val)+'</option>').join('')+'</select></label>'
}
function papersView(){
 const ids=visiblePapers(), n=ids.reduce((s,id)=>s+P[id].pages,0);
 return titled('论文目录','学习集 · '+ids.length+' 篇　/　'+n+' 页')+
 selectMenu('paperGroup','研究主题',paperGroup,[['all','全部主题'],...groups.map(g=>[g.code,g.name+' · '+g.members.length+' 篇'])])+
 block('论文',listing(ids,id=>paperLink(id,'第 1–'+P[id].pages+' 页 · '+Object.keys(P[id].targets).length+' 个图表'),10),ids.length+' 篇');
}
function targetsView(){
 const rows=visibleFigures();
 const bySource=pc.map(pid=>[pid,pshort(pid)+' · '+P[pid].short]);
 return titled('图表目录','全库 '+T.figures+' 幅图　/　'+T.tables+' 张表')+
 selectMenu('figureGroup','论文',figureGroup,[['all','全部论文'],...bySource])+
 selectMenu('figureFilter','范围',figureFilter,[['all','全部图表'],['pics','插图'],['tables','表格'],['previews','有原图预览'],['claims','关联已核主张'],['gap','正文位置待核']])+
 block('当前结果',listing(rows,([pid,k])=>itemLink(pid,k,true),10),rows.length+' 项 · 图谱随页切换');
}
function setNav(){
 const target=({home:'home',find:'home',papers:'papers',topic:'papers',paper:'papers',section:'papers',unit:'papers',targets:'targets',item:'targets',mention:'targets',claims:'claims',claim:'claims',missing:'missing'})[state[0]];
 for(const b of $('rail').children){
  const active=b.dataset.dest===target;
  b.classList.toggle('active',active);
  if(active)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current')
 }
 for(const b of $('layout').children){
  const active=b.dataset.layout===layoutMode;
  b.classList.toggle('active',active);b.setAttribute('aria-pressed',String(active))
 }
}
$('inspector').addEventListener('change',e=>{
 const name=e.target.id;
 if(name==='findType'){
  to(findPath(state[1],e.target.value,state[3]));return
 }
 if(name==='paperGroup')paperGroup=e.target.value;
 else if(name==='figureGroup')figureGroup=e.target.value;
 else if(name==='figureFilter')figureFilter=e.target.value;
 else return;
 page=0;inspect(false);redraw();
 $(name)?.focus({preventScroll:true})
});
// A keyword map groups real index matches by their source paper. No query embeddings are sent.
const kinds={all:'全部类型',paper:'论文',item:'图表',claim:'主张',section:'章节',source:'原文',note:'笔记'};
const findPath=(q,type='all',id='')=>'find/'+q.trim().replaceAll('/',' ')+"/"+type+(id?'/'+id:'');
const kindOf=row=>row.type==='原文'?'source':row.type==='笔记'?'note':row.path.split('/')[0];
let savedTerm='',savedRows=[];
function groupedHits(term,type,id){
 if(savedTerm!==term){
  savedRows=lookup(term).filter(r=>r.pid);savedTerm=term
 }
 const byPaper=new Map(),choices={};
 let count=0;
 for(const r of savedRows){
  if(id&&r.pid!==id)continue;
  const k=kindOf(r);
  choices[k]=(choices[k]||0)+1;
  if(type!=='all'&&type!==k)continue;
  if(!byPaper.has(r.pid))byPaper.set(r.pid,[]);
  byPaper.get(r.pid).push(r);count++
 }
 const rows=[...byPaper.entries()].sort((a,b)=>b[1].length-a[1].length);
 return {rows,count,choices,local:byPaper.get(id)||[]}
}
function hitText(row,term){
 if(!row.path.startsWith('unit/'))return row.title;
 const raw=R[row.path.slice(5)].text;
 const pos=raw.toLowerCase().indexOf(term.toLowerCase());
 if(pos<0)return row.title;
 const i=Math.max(pos-20,0);
 return (i?'…':'')+cut(raw.slice(i),68)
}
function findView(term,type,id){
 const {rows,count:n,choices,local}=groupedHits(term,type,id);
 const total=Object.values(choices).reduce((a,b)=>a+b,0);
 const types=Object.entries(kinds).filter(([k])=>k==='all'||choices[k]||type===k)
  .map(([k,t])=>[k,t+' · '+(k==='all'?total:choices[k]||0)]);
 const summary=id?pshort(id)+' · '+P[id].short+'　/　'+n+' 项':rows.length+' 篇论文　/　'+n+' 项匹配';
 let result=titled('“'+term+'”','关键词图谱 · 本地文字匹配')+desc(summary)+
  selectMenu('findType','类型',type,types);
 if(id){
  result+=withActions(goBtn(findPath(term,type),'全部匹配论文','outlineBtn')+goBtn('paper/'+id,'进入论文','outlineBtn'));
  return result+block('本篇命中',listing(local,row=>goRow(row.path,hitText(row,term),row.desc,tag(row.type,'var(--cyan)')),10),'图谱随页切换')
 }
 return result+block('命中论文',listing(rows,([pid,items])=>{
  const tally={};
  for(const r of items){let name=kinds[kindOf(r)];tally[name]=(tally[name]||0)+1}
  const tail=Object.entries(tally).map(([k,v])=>k+' '+v).join(' · ');
  return goRow(findPath(term,type,pid),P[pid].title,pshort(pid)+' · '+tail,tag(items.length+' 项',colors(pid)),pin(colors(pid)))
 },10),'按命中条目数排序')+desc('圆点大小表示匹配条目数。点开论文可逐条回到图表、主张或原文。')
}
// D3 force simulation is solved locally to a stable layout. Zoom and selection do not rerun it.
function solveForces(model,width,height){
 const points=model.ns, all=model.all, home=points.find(n=>n.center);
 if(points.length<3)return;
 const marginX=Math.min(54,width*.12), marginY=Math.min(48,height*.12);
 const density=Math.sqrt(width*height/points.length);
 const radius=clamp(density*.69,42,Math.min(245,width*.27,height*.29));
 const links=model.es.map(e=>({source:e.a,target:e.b,style:e.style}));
 const nodes=points.map(n=>{
  const point={id:n.id,x:n.x,y:n.y,anchor:n,r:n.r};
  if(n===home){point.fx=width/2;point.fy=height/2}
  return point
 });
 const refById=new Map(nodes.map(n=>[n.id,n]));
 for(const link of links){
  link.source=refById.get(link.source.id);link.target=refById.get(link.target.id)
 }
 const sim=d3.forceSimulation(nodes).stop().randomSource(d3.randomLcg(314159))
  .alphaDecay(.038).velocityDecay(.42)
  .force('link',d3.forceLink(links).id(n=>n.id)
   .strength(e=>({hub:.38,spoke:.64,similar:all?.10:.24,proof:.67,cross:.12})[e.style]||.42)
   .distance(e=>radius*(({hub:1.9,spoke:.75,similar:1.45,proof:.85,cross:1.22})[e.style]||1.18)))
  .force('repulsion',d3.forceManyBody().distanceMin(13).distanceMax(Math.max(width,height)*.8).strength(n=>-radius*(n.anchor.strong?6.5:2.8)))
  .force('x',d3.forceX(width/2).strength(.038))
  .force('y',d3.forceY(height/2).strength(.054))
  .force('collide',d3.forceCollide(n=>n.r+(n.anchor.strong?19:10)).iterations(2));
 sim.tick(185);
 const [x0,x1]=d3.extent(nodes,n=>n.x),[y0,y1]=d3.extent(nodes,n=>n.y);
 // Avoid exaggerating a single column of hits into an almost full-width triangle.
 const fill=d3.scaleLinear().domain([3,5,10,20]).range([.51,.68,.90,1]).clamp(true)(nodes.length);
 const spanX=Math.max(x1-x0,1),spanY=Math.max(y1-y0,1);
 const kx=(width-2*marginX)/spanX,ky=(height-2*marginY)/spanY;
 const dx=fill*Math.min(kx,ky*2.5)*spanX/2,dy=fill*Math.min(ky,kx*2.5)*spanY/2;
 const scaleX=d3.scaleLinear().domain([x0,x1]).range([width/2-dx,width/2+dx]);
 const scaleY=d3.scaleLinear().domain([y0,y1]).range([height/2-dy,height/2+dy]);
 for(const n of nodes){
  const a=n.anchor;
  a.x=scaleX(n.x);a.y=scaleY(n.y);
  if(!Number.isFinite(a.x)||!Number.isFinite(a.y))throw Error('节点布局异常')
 }
}
function changeLayout(mode){
 if(mode===layoutMode||!['grouped','force'].includes(mode))return;
 layoutMode=mode;setNav();dismissTip();
 if(orbit.enabled){redraw(true);return}
 const graph=world,old=graph.ns.map(n=>[n.x,n.y]);
 resetCamera(false);position();
 if(matchMedia('(prefers-reduced-motion: reduce)').matches){updatePositions();return}
 const lines=graph.ns.map((n,i)=>[d3.interpolateNumber(old[i][0],n.x),d3.interpolateNumber(old[i][1],n.y)]);
 if(graph.motion)graph.motion.stop();
 graph.motion=d3.timer(ms=>{
  if(world!==graph||dragState){graph.motion.stop();return}
  const t=d3.easeCubicInOut(Math.min(1,ms/420));
  graph.ns.forEach((n,i)=>{n.x=lines[i][0](t);n.y=lines[i][1](t)});
  updatePositions();
  if(t===1)graph.motion.stop()
 });
}
