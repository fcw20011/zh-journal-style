let lastRoute=null, searchRows=[], activeSearch=-1, searchTimer, resizeTimer,searchTerm='';
const clean=s=>String(s||'').normalize('NFKC').toLowerCase().replace(/[\s_.，。？！、:/·—\-]+/gu,'');
function good(path){
 const [v,i,n,j]=path,nArgs=path.length;
 if(['home','claims','missing','papers','targets'].includes(v))return nArgs===1;
 if(v==='find')return (nArgs===3||nArgs===4&&has(P,j))&&i.length<=96&&!!clean(i)&&has(kinds,n);
 if(v==='topic')return nArgs===2&&has(G,i);
 if(v==='unit')return nArgs===2&&has(R,i);
 if(v==='claim')return nArgs===2&&has(C,i);
 if(!has(P,i))return false;
 if(v==='paper')return nArgs===2;
 if(v==='section')return nArgs===3&&has(bySec[i],n);
 if(['item','mention'].includes(v)&&has(P[i].targets,n)){
  return v==='item'?nArgs===3:nArgs===4&&/^(0|[1-9]\d*)$/.test(j)&&Number(j)<P[i].targets[n].mentions.length
 }
 return false
}
function route(){
 try{
  const route=decodeURIComponent(location.hash.slice(1)).split('/');
  if(good(route))return route
 }catch{}
 return ['home']
}
function to(path,options={}){
 if(!path||!good(path.split('/')))return;
 closeSearch();
 const url='#'+encodeURIComponent(path).replace(/%2F/gi,'/');
 if(state.join('/')===path){if(path==='home')resetCamera(true);$('inspector').scrollTop=0;return}
 if(options.replace)location.replace(url);else location.hash=url
}
function breadcrumbs(){
 const [k,id,key,extra]=state;
 let items=[['home','全库']];
 function parentPaper(pid){items.push(['topic/'+P[pid].topic,G[P[pid].topic].name],['paper/'+pid,pshort(pid)])}
 if(k==='topic')items.push([null,G[id].name]);
 if(k==='find'){
  items.push([findPath(id,key),cut(id,12)]);
  if(extra)items.push([null,pshort(extra)]);
 }
 if(['paper','section','item','mention'].includes(k)){
  parentPaper(id);
  if(key)items.push(['item/'+id+'/'+key,key]);
  if(k==='mention')items.push([null,'正文提及']);
 }
 if(k==='unit'){parentPaper(R[id].paper);items.push([null,R[id].section+' · '+R[id].kind])}
 if(k==='claim'){const d=C[id];parentPaper(d.paper);items.push(['item/'+d.paper+'/'+d.target,d.target],[null,id])}
 if(k==='claims')items.push([null,'已核主张']);
 if(k==='papers')items.push([null,'论文目录']);
 if(k==='targets')items.push([null,'图表目录']);
 if(k==='missing')items.push([null,'待核图表']);
 if(items.length===1){$('bread').innerHTML=icon('graph')+'<b>全库关系</b><span>· '+T.papers+' 篇论文</span>';return}
 const prev=items[items.length-2][0];
 $('bread').innerHTML=goBtn(prev,icon('back'),'back','返回上一级')+items.map(([path,label],i)=>i===items.length-1?'<b>'+h(label)+'</b>':goBtn(path,h(label))).join(icon('right'));
}
function refresh(){
 closeSearch();state=route();
 if(state[0]==='find'){
  query.value=state[1];$('clear').hidden=false;$('shortcut').hidden=true
 }
 if(lastRoute!==state.join('/')){page=0;tab='';relFilter='全部'}
 lastRoute=state.join('/');
 setNav();breadcrumbs();inspect();redraw();
 const name=$('asideBody').querySelector('h2')?.textContent||'全库关系';
 document.title=name+' · 论文知识图谱';
 $('talk').textContent=name+'，当前视图有 '+world.ns.length+' 个节点';
 if(matchMedia('(max-width:760px)').matches&&window.scrollY>50)window.scrollTo({top:0,behavior:'instant'})
}
function dismissTip(){ $('hovercard').hidden=true;illuminate(null) }
function tooltip(id,x,y){
 let n=world?.by.get(id);
 if(!n)return;
 const el=$('hovercard');
 el.innerHTML='<b>'+h(n.full)+'</b>'+(n.tip?'<small>'+h(n.tip)+'</small>':'');
 el.hidden=false;
 const w=el.offsetWidth,height=el.offsetHeight;
 el.style.left=clamp(x+15+w>ww?x-w-15:x+15,4,ww-w-4)+'px';
 el.style.top=clamp(y+15+height>hh?y-height-12:y+15,4,hh-height-4)+'px';
 illuminate(id)
}
function imageOpen(path){
 const [pid,key,i]=path.split('/'),t=P[pid].targets[key];
 const [pn,url]=t.previews[i];
 $('imageTitle').textContent=pshort(pid)+' · '+key+'　'+targetTitle(t);
 $('picture').innerHTML='<img src="'+h(url)+'" alt="'+h(targetTitle(t))+'"><div class="actions"><span class="micro">'+h(P[pid].title)+'</span>'+pdf(pid,pn,'PDF 第 '+pn+' 页',true)+'</div>';
 $('previewDialog').showModal()
}
const searchIndex=[];
function indexed(path,type,title,desc,raw,doc='',key='',priority=0){
 const name=clean(title),exact=clean(key);
 searchIndex.push({path,type,title,desc,exact,priority,pid:doc,doc:clean(doc),name,all:clean([key,title,desc,raw,doc].join(' '))})
}
for(const g of groups)indexed('topic/'+g.code,'主题',g.name,g.members.length+' 篇论文','', '',g.name,8);
for(const id of pc){
 let p=P[id],title=pshort(id)+' · '+p.short;
 indexed('paper/'+id,'论文',p.title,title+' · '+p.author,id+' '+p.short,id,pshort(id),10);
 for(const [k,t] of Object.entries(p.targets)){
  indexed('item/'+id+'/'+k,k[0]==='图'?'插图':'表格',pshort(id)+' '+k+' · '+targetTitle(t),p.short+' · 第 '+dot(t)+' 页',
   [id+k,k,t.shape,t.question,t.topic,t.observed,t.note].join(' '),id,pshort(id)+k,7)
 }
 for(const s of secs(id))indexed('section/'+id+'/'+s,'章节',title+' · '+s,bySec[id][s].length+' 条原文',id+s,id,pshort(id)+s,2);
}
for(const [id,c] of Object.entries(C)){
 indexed('claim/'+id,'主张',id+' · '+c.question,pshort(c.paper)+' '+c.target+' · '+c.relation+' · 第 '+c.page+' 页',
 [c.claim,c.advice,c.limit,c.observed,c.condition,c.target].join(' '),c.paper,id,7)
}
for(const [id,u] of Object.entries(R)){
 const original=u.kind==='原文';
 indexed('unit/'+id,original?'原文':'笔记',cut(original?u.text:(u.logic||u.text),57),
   pshort(u.paper)+' · '+u.section+' · 第 '+dot(u)+' 页 · '+P[u.paper].short,
   (u.logic||'')+' '+u.text+' '+id,u.paper,id,original?0:3);
}
const query=$('query'),results=$('results');
function lookup(val){
 const q=clean(val);
 if(!q)return ['paper/R23','item/R23/表8','item/R07/表3','claim/C25','claim/C24','topic/speech'].map(k=>searchIndex.find(r=>r.path===k)).filter(Boolean);
 const bits=val.trim().toLowerCase().split(/[\s·,，]+/).map(clean).filter(Boolean);
 if(bits.length===0)return [];
 const ranked=[];
 for(const r of searchIndex){
  let score=0;
  if(r.exact===q)score=1000;
  else if(r.type==='论文'&&r.doc===q)score=995;
  else if(r.path.startsWith('item/')&&(q===r.doc+clean(r.path.split('/')[2])))score=990;
  else if(r.name===q)score=950;
  else if(r.name.startsWith(q))score=750;
  else if(r.name.includes(q))score=620;
  else if(r.all.includes(q))score=285;
  else if(bits.length>1&&bits.every(b=>r.all.includes(b)))score=175;
  if(!score)continue;
  ranked.push({r,s:score+10*r.priority+(r.type==='主张'?5:0)})
 }
 ranked.sort((a,b)=>b.s-a.s);
 return ranked.map(v=>v.r)
}
function setActive(idx){
 activeSearch=idx;
 const buttons=results.querySelectorAll('.result');
 buttons.forEach((b,i)=>b.setAttribute('aria-selected',String(idx===i)));
 if(buttons[idx]){
  query.setAttribute('aria-activedescendant',buttons[idx].id);
  if(buttons[idx].offsetTop<results.scrollTop)results.scrollTop=buttons[idx].offsetTop;
  if(buttons[idx].offsetTop+buttons[idx].offsetHeight>results.scrollTop+results.clientHeight)
    results.scrollTop=buttons[idx].offsetTop+buttons[idx].offsetHeight-results.clientHeight;
 }else query.removeAttribute('aria-activedescendant')
}
function runSearch(){
 clearTimeout(searchTimer);
 let val=query.value.trim(),matches=lookup(val);
 searchTerm=val;
 searchRows=matches.slice(0,35);
 let head=!val?'常用入口':!matches.length?'未找到结果，试试编号或更短的关键词':matches.length+' 项匹配'+(matches.length>35?' · 展示前 35 项':'');
 const canMap=clean(val)&&matches.some(row=>row.pid);
 const openMap=canMap?goBtn(findPath(val),icon('graph')+'查看匹配图谱','show-matches','查看匹配图谱，快捷键 Ctrl 加回车'):'';
 results.innerHTML='<div class="searchheading"><span>'+h(head)+'</span>'+openMap+'</div>'+searchRows.map((r,i)=>'<button class="result" type="button" role="option" tabindex="-1" id="sr'+i+'" data-go="'+h(r.path)+'"><span class="rtype">'+h(r.type)+'</span><span class="excerpt">'+h(hitText(r,val))+'<small>'+h(r.desc)+'</small></span></button>').join('');
 results.hidden=false;results.scrollTop=0;query.setAttribute('aria-expanded','true');
 $('clear').hidden=!val;$('shortcut').hidden=!!val;
 setActive(searchRows.length?0:-1)
}
function closeSearch(){
 clearTimeout(searchTimer);results.hidden=true;query.setAttribute('aria-expanded','false');query.removeAttribute('aria-activedescendant');
 $('clear').hidden=!query.value;$('shortcut').hidden=!!query.value;
}
query.addEventListener('focus',runSearch);
query.addEventListener('click',()=>{if(results.hidden)runSearch()});
query.addEventListener('input',()=>{clearTimeout(searchTimer);searchTimer=setTimeout(runSearch,55)});
query.addEventListener('keydown',e=>{
 if(e.isComposing)return;
 if(e.key==='ArrowDown'||e.key==='ArrowUp'){
  e.preventDefault();if(results.hidden)runSearch();
  if(searchRows.length)setActive((activeSearch+(e.key==='ArrowDown'?1:-1)+searchRows.length)%searchRows.length)
 }else if(e.key==='Enter'){
  e.preventDefault();
  if(results.hidden||searchTerm!==query.value.trim())runSearch();
  const path=(e.ctrlKey||e.metaKey)?results.querySelector('.show-matches')?.dataset.go:searchRows[activeSearch]?.path;
  if(path){query.blur();to(path)}
 }else if(e.key==='Escape'){e.preventDefault();e.stopPropagation();closeSearch();query.blur()}
});
document.addEventListener('pointerdown',e=>{if(!$('searchbox').contains(e.target))closeSearch()});
document.addEventListener('keydown',e=>{
 if(document.querySelector('dialog[open]')||e.isComposing||e.target===query)return;
 if(e.key==='/'&&!e.altKey&&!e.ctrlKey&&!e.metaKey){e.preventDefault();query.focus();query.select()}
 else if(e.key==='Escape'){closeSearch();dismissTip();if(state[0]!=='home')to('home')}
 else if((e.key==='+'||e.key==='=')&&!e.ctrlKey&&!e.metaKey)zoom(1.25);
 else if(e.key==='-'&&!e.ctrlKey&&!e.metaKey)zoom(.8)
});
function themeChange(){
 let now=document.documentElement.dataset.theme==='night'?'day':'night';
 document.documentElement.dataset.theme=now;
 document.documentElement.dataset.bsTheme=now==='day'?'light':'dark';
 const theme=$('theme');theme.innerHTML=icon(now==='day'?'moon':'sun');theme.title=now==='day'?'切换至深色':'切换至浅色';
 theme.setAttribute('aria-label',theme.title);
 inspect(false);redraw(true)
}
function action(k){
 switch(k){
  case 'plus':zoom(1.25);break;
  case 'minus':zoom(.8);break;
  case 'fit':resetCamera(true);break;
  case 'orient':frontView();break;
  case 'spin':spin();break;
  case 'theme':themeChange();break;
  case 'labels':labels=!labels;placeLabels();drawLegend();break;
  case 'semantic':semantic=!semantic;redraw(true);break;
  case 'help':$('helpDialog').showModal();break;
  case 'close':document.querySelector('dialog[open]')?.close();break;
  case 'clear':query.value='';query.focus();runSearch();break;
 }
}
function panelStart(){
 $('inspector').scrollTop=0;
 if(window.innerWidth<=760)$('inspector').scrollIntoView({block:'start'})
}
document.addEventListener('click',e=>{
 const el=e.target.closest('button');
 if(!el){if(e.target.matches('dialog'))e.target.close();return}
 const a=el.dataset;
 if(a.go){if(el.closest('#results'))query.blur();to(a.go)}
 else if(a.action)action(a.action);
 else if(a.dimension)setDimension(a.dimension);
 else if(a.layout)changeLayout(a.layout);
 else if(a.preview)imageOpen(a.preview);
 else if(a.tab){tab=a.tab;page=0;inspect(false)}
  else if(a.turn){page+=Number(a.turn);inspect();if(['section','targets','find'].includes(state[0]))redraw();panelStart()}
 else if(a.filter){relFilter=a.filter;page=0;inspect(false);redraw()}
});
$('asideBody').addEventListener('pointerover',e=>{
 const el=e.target.closest('[data-go]');
 if(el&&world.by.has(el.dataset.go))illuminate(el.dataset.go)
});
$('asideBody').addEventListener('pointerout',e=>{if(e.target.closest('[data-go]'))illuminate(null)});
const pointsHeld=new Map();
let pinch=null,ignoreClick=false;
const nodeId=e=>e.target.closest('[data-node]')?.dataset.node;
const screenPoint=e=>{const box=svg.getBoundingClientRect();return {x:e.clientX-box.left,y:e.clientY-box.top}};
function pinchInfo(){
 const [a,b]=[...pointsHeld.values()];
 return {x:(a.x+b.x)/2,y:(a.y+b.y)/2,d:Math.max(1,Math.hypot(a.x-b.x,a.y-b.y))}
}
svg.addEventListener('pointerdown',e=>{
 if(e.button!==0&&!(orbit.enabled&&e.button===2))return;
 if(orbit.enabled)haltOrbit();
 const p=screenPoint(e);pointsHeld.set(e.pointerId,p);svg.setPointerCapture(e.pointerId);
 if(pointsHeld.size>=2){pinch=pinchInfo();dragState=null;ignoreClick=true;dismissTip();return}
 const pan=orbit.enabled&&(e.shiftKey||e.button===2);
 const id=pan?null:nodeId(e),n=world.by.get(id);
 dragState={id,pid:e.pointerId,x:p.x,y:p.y,startX:n?n.x:cam.x,startY:n?n.y:cam.y,moved:false,pan,yaw:orbit.theta,pitch:orbit.phi};
 ignoreClick=false;dismissTip()
});
svg.addEventListener('pointermove',e=>{
 const pt=screenPoint(e);
 if(pointsHeld.has(e.pointerId))pointsHeld.set(e.pointerId,pt);
 if(pinch&&pointsHeld.size>=2){
  const now=pinchInfo();zoom(now.d/pinch.d,pinch.x,pinch.y);
  cam.x+=now.x-pinch.x;cam.y+=now.y-pinch.y;pinch=now;moveCamera();return
 }
 if(dragState&&dragState.pid===e.pointerId){
  const s=dragState,dx=pt.x-s.x,dy=pt.y-s.y;
  if(!s.moved&&Math.hypot(dx,dy)<5)return;
  s.moved=true;ignoreClick=true;svg.classList.add('dragging');
  if(s.id&&world.by.has(s.id)){
   const n=world.by.get(s.id);
   if(orbit.enabled)dragSpace(n,s.startX+dx,s.startY+dy);
   else{n.x=s.startX+dx/cam.k;n.y=s.startY+dy/cam.k;updatePositions()}
  }else if(orbit.enabled&&!s.pan){
   const factor=3.45/Math.max(235,Math.min(ww,hh));
   tiltTo(s.yaw+dx*factor,s.pitch+dy*factor)
  }else{cam.x=s.startX+dx;cam.y=s.startY+dy;moveCamera()}
 }else if(e.pointerType!=='touch'&&!pointsHeld.size){
  const id=nodeId(e);
  if(id)tooltip(id,pt.x,pt.y);else if(!$('hovercard').hidden)dismissTip()
 }
});
function endPointer(e,cancel){
 pointsHeld.delete(e.pointerId);
 if(pointsHeld.size<2)pinch=null;
 if(dragState&&dragState.pid===e.pointerId){
  const s=dragState;dragState=null;
  if(!cancel&&!s.moved&&s.id&&!ignoreClick)to(s.id)
 }
 svg.classList.remove('dragging');
 if(svg.hasPointerCapture(e.pointerId))svg.releasePointerCapture(e.pointerId);
}
svg.addEventListener('pointerup',e=>endPointer(e,false));
svg.addEventListener('pointercancel',e=>endPointer(e,true));
svg.addEventListener('pointerleave',()=>{if(!dragState)dismissTip()});
svg.addEventListener('wheel',e=>{
 e.preventDefault();const pt=screenPoint(e);
 zoom(Math.exp(clamp(-e.deltaY*.00145,-.33,.33)),pt.x,pt.y)
},{passive:false});
svg.addEventListener('keydown',e=>{
 const id=nodeId(e),n=world.by.get(id);
 if(!n)return;
 if(e.key==='Enter'||e.key===' '){e.preventDefault();to(id)}
});
svg.addEventListener('focusin',e=>{
 const id=nodeId(e),n=world.by.get(id);
 if(n&&!pointsHeld.size)tooltip(id,orbit.enabled?n.x:n.x*cam.k+cam.x,orbit.enabled?n.y:n.y*cam.k+cam.y)
});
svg.addEventListener('focusout',dismissTip);
window.addEventListener('hashchange',refresh);
new ResizeObserver(()=>{
 if(Math.abs(stageEl.clientWidth-ww)<2&&Math.abs(stageEl.clientHeight-hh)<2)return;
 clearTimeout(resizeTimer);resizeTimer=setTimeout(()=>redraw(orbit.enabled),70)
}).observe(stageEl);
describeGraph();refresh();
