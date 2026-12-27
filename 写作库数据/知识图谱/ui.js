const $ = id=>document.getElementById(id);
const data = JSON.parse($('journaldata').textContent);
const {meta:M, topics:groups, papers:P, records:R, claims:C, similar:pairs} = data;
const T=M.counts, G=Object.fromEntries(groups.map(g=>[g.code,g]));
const pc=Object.keys(P), concepts=Object.keys(C), bySec={}, associations={}, backNotes={}, parentRefs={};
const h=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c]);
const cut=(t,n=22)=>t&&t.length>n?t.slice(0,n-1)+'…':(t||'');
const count=n=>n.toLocaleString('en-US');
const unique=xs=>Array.from(new Set(xs));
const dot=(row,scope='')=>row.first===row.last?scope+row.first:scope+row.first+'–'+row.last;
const pshort=id=>id&&id.length>7?id.slice(0,5).toUpperCase():id;
const secOrder=['摘要','引言','相关工作','问题定义','方法','理论分析','实验','讨论','结论','其他正文'];
const tc=t=>t.startsWith('图')?'var(--fig)':'var(--table)';
const lbl=i=>i==='支持'?'var(--accent)':i==='冲突'?'var(--rose)':'var(--yellow)';
const has=(o,k)=>Object.prototype.hasOwnProperty.call(o,k);
const daycolors={speech:'#037965',model:'#485bd0',privacy:'#813ea8',social:'#b63659',chain:'#a85605',crypto:'#5a7415',system:'#006e9f',network:'#0e8154',others:'#596e80'};
const tone=code=>document.documentElement.dataset.theme==='day'?daycolors[code]||daycolors.others:G[code].color;
const colors=id=>tone(P[id].topic);
const targetTitle=t=>t.caption||t.topic||t.question||'图表定位';
function addIndex(store,k,value){ (store[k] ||= []).push(value) }
const missing=[];
for(const [pid,paper] of Object.entries(P)){
 bySec[pid]={};
 for(const uid of paper.units){
  let u=R[uid];
  if(u.kind==='原文')addIndex(bySec[pid],u.section,uid);
  else for(let j of u.refs||[])addIndex(backNotes,j,uid);
  if(u.kind==='原文'&&u.parent!==undefined)addIndex(parentRefs,pid+'/'+u.parent,uid);
 }
 for(const [key,t] of Object.entries(paper.targets)){
  if(!t.mentions.length)missing.push([pid,key]);
  for(const uid of t.linked||[])addIndex(associations,uid,['item/'+pid+'/'+key,key]);
  if(t.note&&R[t.note])addIndex(associations,t.note,['item/'+pid+'/'+key,key]);
  for(const e of t.mentions){
   for(const uid of (parentRefs[pid+'/'+e.parent]||[]))
    if(!(associations[uid]||[]).some(v=>v[1]===key))addIndex(associations,uid,['item/'+pid+'/'+key,key+'所在段']);
  }
 }
}
for(const [cid,c] of Object.entries(C)) for(const uid of c.refs)addIndex(associations,uid,['claim/'+cid,cid]);
const icons={
 cube:'<path d="M12 2 2.9 7v10L12 22l9.1-5V7L12 2Zm0 10 9-5M3 7l9 5v10"/>',
 orbit:'<circle cx="12" cy="12" r="3.4"/><path d="M18.5 6C15 4.3 8 6.3 4.7 10.5-1.5 18.3 6 21 14 17.7c7-3 10.6-10.7 5.4-11.6M15 4.5l4 1.4-1.2 4"/>',
 pause:'<path d="M8 5v14M16 5v14" stroke-width="3.5"/>',
 search:'<circle cx="10" cy="10" r="7"/><path d="m15 15 6 6"/>',
 close:'<path d="m6 6 12 12M18 6 6 18"/>',
 sun:'<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1"/>',
 moon:'<path d="M20.5 14.5A9 9 0 0 1 9.5 3.4 9 9 0 1 0 20.5 14.5Z"/>',
 help:'<circle cx="12" cy="12" r="9"/><path d="M9 9a3 3 0 1 1 4.5 2.6C12 12.3 12 13 12 14m0 3h.01"/>',
 plus:'<path d="M5 12h14M12 5v14"/>',minus:'<path d="M5 12h14"/>',
 fit:'<path d="M4 9V4h5m6 0h5v5M4 15v5h5m6 0h5v-5"/><circle cx="12" cy="12" r="2"/>',
 dashed:'<circle cx="5" cy="18" r="2.2"/><circle cx="19" cy="6" r="2.2"/><path d="m7 16 1-1m3-2 2-2m3-2 1-1"/>',
 tag:'<path d="M3 4h9l9 9-8 8-10-10Z"/><circle cx="8" cy="9" r="1.3"/>',
 right:'<path d="m9 5 7 7-7 7"/>',back:'<path d="M20 12H4m7 7-7-7 7-7"/>',
 open:'<path d="M14 4h6v6M20 4 10 14M11 5H5a1 1 0 0 0-1 1v13a1 1 0 0 0 1 1h13a1 1 0 0 0 1-1v-6"/>',
 doc:'<path d="M5 2h9l5 5v15H5Zm9 0v6h5M8 12h8m-8 4h6"/>',
 table:'<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M3 14h18M10 9v11"/>',
 graph:'<circle cx="6" cy="7" r="3"/><circle cx="18" cy="6" r="2.6"/><circle cx="15" cy="18" r="3"/><path d="m8 9 5 6M9 7l6-1m3 3-2 6"/>',
 fig:'<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="9" r="2"/><path d="m4 18 5-5 3 3 4-5 5 6"/>',
 warn:'<path d="M12 3 2 21h20ZM12 10v4m0 3h.01"/>',
 book:'<path d="M12 6c-3-2-7-2-10-1v14c3-1 7-1 10 1 3-2 7-2 10-1V5c-3-1-7-1-10 1Zm0 0v14"/>',
 check:'<circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 6-6"/>',
 expand:'<path d="M14 4h6v6M20 4l-7 7m-3 9H4v-6m0 6 7-7"/>'
};
const icon=k=>'<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">'+(icons[k]||icons.doc)+'</svg>';
const arr='<span class="arrow">'+icon('right')+'</span>';
document.querySelectorAll('[data-icon]').forEach(s=>s.innerHTML=icon(s.dataset.icon));
const pin=color=>'<i class="pin" style="--tone:'+color+'"></i>';
const tag=(name,color)=>'<span class="badge kind-tag" style="--tone:'+color+'">'+h(name)+'</span>';
const goBtn=(path,html,cl='',label='')=>'<button type="button" class="'+cl+'" data-go="'+h(path)+'"'+(label?' aria-label="'+h(label)+'"':'')+'>'+html+'</button>';
const goRow=(path,title,sub='',badge='',lead='')=>goBtn(path,lead+'<span class="maintext"><strong>'+h(title)+'</strong>'+(sub?'<small>'+h(sub)+'</small>':'')+'</span>'+badge+arr,'navrow');
const nav=(path,label)=>goBtn(path,h(label)+icon('right'),'smalllink');
const quick=(path,title,sub,sym,color)=>goBtn(path,'<span class="qicon" style="--tone:'+color+'">'+icon(sym)+'</span><span class="maintext"><strong>'+h(title)+'</strong><span class="subline">'+h(sub)+'</span></span>'+arr,'quick');
const block=(title,content,tail='')=>'<div class="sect"><h3>'+h(title)+'</h3>'+(tail?'<span>'+h(tail)+'</span>':'')+'</div>'+content;
const titled=(title,kicker='',color='var(--accent)')=>'<div class="eyebrow" style="--tone:'+color+'">'+kicker+'</div><h2>'+h(title)+'</h2>';
const numLine=stats=>'<div class="card library-stats"><div class="card-body statline">'+stats.map(([v,k])=>'<div class="stat"><b>'+count(v)+'</b><small>'+h(k)+'</small></div>').join('')+'</div></div>';
const desc=s=>'<div class="desc">'+h(s)+'</div>';
const note=(title,msg,color='var(--accent)')=>'<div class="banner" style="--tone:'+color+'"><strong>'+h(title)+'</strong>'+h(msg)+'</div>';
const withActions=html=>'<div class="actions">'+html+'</div>';
const external=(url,label,primary=false)=>'<a class="pdfbutton'+(primary?' primary':'')+'" href="'+h(url)+'" target="_blank" rel="noopener noreferrer">'+h(label)+icon('open')+'</a>';
const pdf=(id,page=1,label,primary=false)=>external(P[id].pdf+'#page='+page,label||('PDF 第 '+page+' 页'),primary);
const sourceLinks=()=>'<div class="foot"><a href="'+h(M.gallery)+'" target="_blank" rel="noopener noreferrer">'+icon('fig')+'插图图册</a><a href="'+h(M.catalog)+'" target="_blank" rel="noopener noreferrer">'+icon('book')+'图表回读目录</a></div>';
const paperLink=(pid,tail='',badge='')=>goRow('paper/'+pid,P[pid].title,pshort(pid)+' · '+(tail||P[pid].author+' · '+P[pid].pages+' 页'),badge,pin(colors(pid)));
const claimLink=cid=>goRow('claim/'+cid,C[cid].question,cid+' · '+pshort(C[cid].paper)+' '+C[cid].target+' · 第 '+C[cid].page+' 页',tag(C[cid].relation,lbl(C[cid].relation)));
const unitLink=uid=>{const u=R[uid];return goRow('unit/'+uid,cut(u.kind==='原文'?u.text:(u.logic||u.text),58),u.kind+' · '+u.section+' · 第 '+dot(u)+' 页')};
const itemLink=(pid,k,full=false)=>{
 const t=P[pid].targets[k];
 return goRow('item/'+pid+'/'+k,(full?pshort(pid)+' · ':'')+k+'　'+targetTitle(t),
 '第 '+dot(t)+' 页 · '+(t.mentions.length?'正文提及 '+t.mentions.length+' 处':'正文位置待核'),
 t.claims.length?tag('已核 '+t.claims.length,'var(--claim)'):t.previews?tag('预览','var(--cyan)'):'',pin(tc(k)));
};
const secs=id=>Object.keys(bySec[id]).sort((x,y)=>secOrder.indexOf(x)-secOrder.indexOf(y));
function neighbours(id){
 const ns=P[id].neighbours;
 return ns.length?block('语义近邻',ns.map(([o,s])=>paperLink(o,'余弦 '+s.toFixed(3))).join(''),'跨篇 · 非引文'):'';
}
const matchTopic=(g,sel=false)=>goBtn('topic/'+g.code,pin(tone(g.code))+'<span>'+h(g.name)+'</span><span class="count">'+g.members.length+' 篇</span>'+arr,'topic-row'+(sel?' current':''));
function overview(){
 let cards='';
 if(C.C25)cards+=quick('item/R23/表8','准确率提高，代价是什么？','R23 · 表 8 · 跨页回读','table','var(--accent)');
 if(C.C27)cards+=quick('item/R07/表3','消融实验如何交代回落？','R07 · 表 3 · 分组对照','doc','var(--cyan)');
 return '<div class="side-title"><h2>全库概览</h2><span class="micro">'+h(M.date)+' 快照</span></div>'+
 numLine([[T.papers,'研究论文'],[T.figures+T.tables,'图表条目'],[T.claims,'已核主张']])+
 '<div class="micro" style="margin-top:13px">'+count(T.texts)+' 条原文　·　'+T.notes+' 条写作记录</div>'+
 block('研究主题',groups.map(g=>matchTopic(g)).join(''),groups.length+' 组')+
 (cards?block('从写作问题出发',cards):'')+
 block('证据检查',goRow('claims','查看全部主张',relationCount(concepts))+
 goRow('missing','正文位置待核','已定位 '+T.withBody+' / '+(T.figures+T.tables)+' 个图表',tag(missing.length+' 项','var(--yellow)')))+sourceLinks();
}
function relationCount(ids){return ['支持','限制','冲突'].map(k=>k+' '+ids.filter(cid=>C[cid].relation===k).length).join(' · ')}
function topicView(code){
 const g=G[code],ids=g.members;
 return titled(g.name,'研究主题 · 人工归类',tone(code))+
 numLine([[ids.length,'论文'],[ids.reduce((s,i)=>s+Object.keys(P[i].targets).length,0),'图表'],[ids.reduce((s,i)=>s+P[i].claims.length,0),'主张']])+
 block('主题论文',ids.map(id=>paperLink(id)).join(''))+
 block('其他主题',groups.filter(x=>x.code!==code).map(x=>matchTopic(x)).join(''));
}
let tab='',page=0,relFilter='全部';
function tabs(sets){
 if(!sets.some(x=>x[0]===tab&&x[1]))tab=(sets.find(x=>x[1])||[''])[0];
 return '<div class="nav nav-tabs tabs">'+sets.map(([k,n])=>'<button class="nav-link'+(tab===k?' active':'')+'" data-tab="'+h(k)+'" aria-pressed="'+(tab===k)+'" '+(!n?'disabled':'')+'>'+h(k)+' '+n+'</button>').join('')+'</div>'
}
function listing(items,fn,n=12){
 if(!items.length)return desc('当前范围暂无登记记录。');
 const max=Math.ceil(items.length/n);
 page=Math.min(Math.max(page,0),max-1);
 return items.slice(page*n,(page+1)*n).map(x=>fn(x)).join('')+(max===1?'':'<div class="actions"><button class="outlineBtn" data-turn="-1" '+(page===0?'disabled':'')+'>上一页</button><span class="micro">'+(page+1)+' / '+max+'</span><button class="outlineBtn" data-turn="1" '+(page===max-1?'disabled':'')+'>下一页</button></div>')
}
function paperView(id){
 const q=P[id],items=Object.keys(q.targets),sections=secs(id),notes=q.units.filter(x=>R[x].kind!=='原文');
 const header=titled(q.title,pin(colors(id))+h(G[q.topic].name)+'　·　'+h(pshort(id)),colors(id))+
 '<div class="desc">'+h(q.author)+' · '+q.pages+' 页</div>'+
 withActions(pdf(id,1,'打开论文',true)+goBtn('topic/'+q.topic,'同主题论文','outlineBtn'))+
 tabs([['图表',items.length],['主张',q.claims.length],['章节',sections.length],['笔记',notes.length]]);
 let rows='';
 if(tab==='图表')rows=listing(items,k=>itemLink(id,k),12);
 if(tab==='主张')rows=q.claims.map(claimLink).join('');
 if(tab==='章节')rows=sections.map(s=>goRow('section/'+id+'/'+s,s,bySec[id][s].length+' 条原文')).join('');
 if(tab==='笔记')rows=listing(notes,unitLink);
 return header+rows+neighbours(id);
}
function sectionView(pid,section){
 const ids=bySec[pid][section];
 return titled(P[pid].short+' · '+section,h(pshort(pid))+' · '+ids.length+' 条原文',colors(pid))+desc(P[pid].title)+
 withActions(pdf(pid,R[ids[0]].first,'本节首条所在页',true)+nav('paper/'+pid,'回到论文'))+
 block('本节原文',listing(ids,unitLink,10),'按库内编号');
}
function preview(pid,key){
 const obj=P[pid].targets[key],pics=obj.previews||[];
 return pics.map(([pg,url],i)=>'<button class="imgcard" data-preview="'+h(pid+'/'+key+'/'+i)+'" aria-label="'+h('放大'+key+'第'+pg+'页原图')+'"><img alt="'+h(key+' · '+targetTitle(obj))+'" src="'+h(url)+'"><span>'+icon('expand')+'</span></button>').join('')+
 (pics.length?'<div class="micro" style="margin-top:6px">原页局部 · 点击放大</div>':'');
}
function mentionRow(pid,key,j){
 const e=P[pid].targets[key].mentions[j],box=e.number_box;
 return goBtn('mention/'+pid+'/'+key+'/'+j,(box?'<span class="pageStub" aria-hidden="true"><i style="--x:'+100*(box[0]+box[2])/2+'%;--y:'+100*(box[1]+box[3])/2+'%"></i></span>':icon('doc'))+
 '<span class="maintext">'+h(cut(e.line,62))+'<span class="subline">第 '+e.page+' 页 · '+(e.parent!==undefined?'查看所在段':'已定位原行')+'</span></span>'+arr,'anchoritem');
}
function itemView(pid,key){
 const q=P[pid],o=q.targets[key],z=o.mentions;
 const pages=unique(z.map(x=>x.page));
 const see=pages.length?'正文第 '+pages.join('、')+' 页':'缺少正文定位';
 const isOther=pages.length&&!pages.some(p=>p>=o.first&&p<=o.last);
 let summary=titled(key+'　'+targetTitle(o),pin(tc(key))+h(pshort(pid))+' · '+h(q.short),tc(key))+
 '<div class="desc">'+h(see)+'　/　'+h(key[0])+'在第 '+dot(o)+' 页</div>'+
 withActions(pdf(pid,o.first,'看'+key+' · 第 '+o.first+' 页',true)+(pages.length?pdf(pid,pages[0],'看正文 · 第 '+pages[0]+' 页'):''));
 if(isOther)summary+='<div class="micro" style="margin-top:9px">提及段和'+h(key[0])+'分布在不同页</div>';
 summary+=preview(pid,key);
 if(!z.length)summary+=note('正文位置待核','当前索引未定位到正文中的图表编号。可直接查看原页。','var(--yellow)');
 if(o.observed)summary+=note(o.shape||'图面观察',o.observed);
 if(o.claims.length){
  summary+=block('已核主张',o.claims.map(claimLink).join(''));
  const c=C[o.claims[0]];
  summary+=note(c.relation==='支持'?'结果与条件':c.relation+'提醒',c.relation==='支持'?c.observed:c.limit,lbl(c.relation));
 }else if(o.question)summary+=note('可借鉴的写法',o.question,'var(--cyan)');
 if(z.length)summary+=block('正文提及',z.map((e,j)=>mentionRow(pid,key,j)).join(''),'仅作定位');
 if(o.linked?.length)summary+=block('登记关联原文',o.linked.map(unitLink).join(''));
 if(o.note&&R[o.note])summary+=block('图表笔记',unitLink(o.note));
 return summary+block('来源论文',paperLink(pid));
}
function mentionView(pid,key,idx){
 const t=P[pid].targets[key],e=t.mentions[idx],parent=P[pid].parents[e.parent];
 const sources=parentRefs[pid+'/'+e.parent]||[];
 const main=parent?h(parent.text).replace(h(e.line),'<mark>'+h(e.line)+'</mark>'):h(e.line);
 return titled('正文提及'+key,h(pshort(pid))+' · 第 '+e.page+' 页','var(--para)')+
 desc(P[pid].title)+withActions(pdf(pid,e.page,'打开正文第 '+e.page+' 页',true)+pdf(pid,t.first,'打开'+key))+
 block('编号所在行','<div class="quote">'+h(e.line)+'</div>')+
 (parent?block(parent.heading||parent.section||'所在段落','<div class="quote">'+main+'</div>','第 '+dot(parent)+' 页'):desc('已定位行，整段请回原页复读。'))+
 (sources.length?block('段内片段',sources.map(unitLink).join('')):'')+
 block('对应图表',itemLink(pid,key))+(t.claims.length?block('核对记录',t.claims.map(claimLink).join('')):'');
}
function claimView(cid){
 const c=C[cid],t=P[c.paper].targets[c.target],color=lbl(c.relation);
 return titled(c.question,tag(c.relation,color)+' '+h(cid)+'　·　'+h(pshort(c.paper))+' '+h(c.target),color)+
 note(c.relation==='支持'?'可支持的表述':c.relation+'提醒',c.relation==='支持'?c.claim:c.limit,color)+
 withActions(pdf(c.paper,c.page,'看原页 · 第 '+c.page+' 页',true)+goBtn('item/'+c.paper+'/'+c.target,'图文回读','outlineBtn'))+
 preview(c.paper,c.target)+
 block('比较条件',desc(c.condition))+desc(c.part)+
 block('原页观察',desc(c.observed))+
 block('适用边界',desc(c.relation==='支持'?c.limit:c.claim))+
 block('写作取舍',desc(c.advice))+
 block('已核原文',c.refs.map(unitLink).join(''),c.refs.length+' 条')+
 block('对应图表',itemLink(c.paper,c.target))+block('来源论文',paperLink(c.paper));
}
function unitView(uid){
 const u=R[uid],pid=u.paper,links=associations[uid]||[],source=u.refs||[],notes=backNotes[uid]||[];
 const section=u.kind==='原文'?'section/'+pid+'/'+u.section:'paper/'+pid;
 return titled(u.section+' · '+u.kind,'<span class="mono">'+h(uid)+'</span>',colors(pid))+
 desc(P[pid].title)+withActions(pdf(pid,u.first,'原件第 '+dot(u)+' 页',true)+nav(section,u.kind==='原文'?'浏览同节':'回到论文'))+
 (u.logic?note('写作意图',u.logic):'')+
 block(u.kind==='原文'?'原文片段':'写作记录','<div class="quote">'+h(u.text)+'</div>',u.loc||'')+
 (links.length?block('图表和主张',links.map(([route,name])=>goRow(route,name,route.startsWith('claim')?'已核来源':'定位线索')).join('')):'')+
 (source.length?block('关联原文',source.map(unitLink).join('')):'')+
 (notes.length?block('相关笔记',notes.map(unitLink).join('')):'')+block('来源论文',paperLink(pid));
}
function allClaims(){
 const ids=concepts.filter(id=>relFilter==='全部'||C[id].relation===relFilter);
 return titled('已核主张','实刊核对记录 · '+unique(concepts.map(i=>C[i].paper)).length+' 篇')+
 desc(relationCount(concepts))+'<div class="chipset">'+['全部','支持','限制','冲突'].map(s=>'<button data-filter="'+s+'" aria-pressed="'+(s===relFilter)+'">'+s+'</button>').join('')+'</div>'+
 listing(ids,claimLink);
}
function missingView(){
 return titled('正文位置待核','图表目录 · '+missing.length+' 项','var(--yellow)')+
 desc('这些图表有原页位置，但还未定位到正文中的引用。未定位不能证明作者没有提到。')+block('待查图表',missing.map(([pid,k])=>itemLink(pid,k,true)).join(''));
}
function inspect(reset=true){
 const fn={home:overview,find:findView,papers:papersView,targets:targetsView,topic:topicView,paper:paperView,item:itemView,claim:claimView,unit:unitView,section:sectionView,mention:mentionView,claims:allClaims,missing:missingView};
 $('asideBody').innerHTML=fn[state[0]](...state.slice(1));
 if(reset)$('inspector').scrollTop=0;
}
function describeGraph(){
 const model=h(M.encoder)+' · '+M.dim+' 维';
 $('howto').innerHTML='<h3>转动三维图谱</h3><p>拖动空白处旋转，滚轮或双指缩放，按住 Shift 或右键拖动平移。拖动单个节点可临时移开遮挡。点击左下角坐标轴转回正面，点击缩放百分比可恢复初始布局。点击“自动旋转”后可再次点击暂停。</p>'+
 '<p>图谱获得焦点后可用方向键旋转，按 Home 复位。用右上方 3D 和 2D 切换视图，当前查看的论文或图表会保留。节点的前后位置、大小和空间距离均不代表证据强度。</p>'+
 '<h3>从论文找到证据</h3><p>选择主题或论文节点，逐层查看章节、图表、正文和主张。搜索可用题名、作者、编号或原文关键词。试试 R23 表8、C25、消融实验。搜索在本页匹配文字，不会发送问题。</p>'+
 '<p>输入关键词后点“查看匹配图谱”或按 Ctrl + Enter，按论文汇总所有匹配条目，按类型筛选并展开。关键词连线只表示文字匹配。回车直接打开首项。</p>'+
 '<h3>连线的含义</h3><p>总览实线表示题名归类。论文内的实线表示收录、正文提及或随库核对记录。标题分组是导航建议。分组布局按主题展开，力导向布局根据连线聚合。点之间的屏幕距离不等于相似度。</p>'+
 '<p>虚线表示跨论文相似关系，不表示引用、因果或结论一致。将同篇原文的向量取均值并归一化，按余弦相似度选前三。总览仅显示互为前三的 '+T.similar+' 对，论文详情列该篇的前三名。当前使用 '+model+'。</p>'+
 '<h3>可核对范围</h3><p>当前纳入 '+T.papers+' 篇研究论文、'+T.pages+' 页、'+T.figures+' 幅图、'+T.tables+' 张表。表目以本机登记范围为准。共 '+T.previews+' 个图表可直接预览，其余通过 PDF 原页查看。写作笔记和主张不等同于论文原文。结论须回到自己的实测数据。</p>'+
 '<h3>操作与隐私</h3><p>按 / 搜索，按 Esc 退出当前操作，浏览器后退键返回上一级。浅色和深色可切换。支持从本机浏览器打开相对路径 PDF，页面中的资料请留在本机。</p>'+
 '<h3>本地快照</h3><p>'+h(M.date)+' · 主库版本 '+h(M.version)+' · 增强批次 '+h(M.v4.slice(0,8))+' · 关联批次 '+h(M.v5.slice(0,8))+'。论文库更新后运行同目录 rebuild.cmd，再刷新此页。</p>'+sourceLinks()+'<h3>界面与布局</h3><p>基于 Three.js r180、Tabler 1.8.6 和 D3 7.9.2。全部依赖随页面提供。WebGL 2 不可用时，仍可使用三维投影浏览和旋转图谱。</p>';
}
