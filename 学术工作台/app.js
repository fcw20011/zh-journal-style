'use strict';
const $ = q => document.querySelector(q);
const h = v => String(v ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const count = n=>Number(n).toLocaleString('zh-CN');
const enc = encodeURIComponent;
const token = $('meta[name="desk-token"]').content;
const iconPaths = {
  home:'M3 10l9-7 9 7v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1z',
  book:'M3 4h5c2 0 4 1 4 3v14c0-2-2-3-4-3H3zM21 4h-5c-2 0-4 1-4 3v14c0-2 2-3 4-3h5z',
  books:'M4 4v16M8 4v16M13 6v14M16 4l5 15M4 8h4m-4 9h4',
  ask:'M3 6a3 3 0 0 1 3-3h12a3 3 0 0 1 3 3v9a3 3 0 0 1-3 3H9l-5 4v-4H3zM7 8h10M7 13h7',
  graph:'M10 4a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0M1.5 17a3 3 0 1 0 6 0a3 3 0 1 0-6 0M16 18a3 3 0 1 0 6 0a3 3 0 1 0-6 0M6 14l5-8m3 0l4 9m-10 2h8M10 12h4',
  figures:'M3 4h18v16H3zM3 16l5-5 4 4 3-3 6 6M14 8a1.4 1.4 0 1 0 2.8 0a1.4 1.4 0 1 0-2.8 0',
  star:'M12 2.8l2.95 6 6.65.96-4.82 4.7 1.15 6.62L12 18l-5.93 3.08 1.15-6.62-4.82-4.7 6.65-.96Z',
  archive:'M3 4h18v5H3zM5 9v11h14V9m-9 4h4',
  import:'M3 14v6h18v-6M12 16V3M7 8l5-5 5 5',
  export:'M3 14v6h18v-6M12 2v13M7 10l5 5 5-5',
  list:'M4 6h1m4 0h11M4 12h1m4 0h11M4 18h1m4 0h11',
  check:'M5 12l4 4L19 6',
  proof:'M9 3H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V8M8 11l4 4L21 4',
  paper:'M5 3h9l5 5v13H5zM14 3v6h5M9 13h6M9 17h4',
  menu:'M3 5h18M3 12h18M3 19h18',
  plus:'M5 12h14M12 5v14',
  up:'M4 20L19 5M6 5h13v13',
  right:'M4 12h16M14 6l6 6-6 6',
  next:'M9 6l6 6-6 6',
  prev:'M15 6l-6 6 6 6',
  x:'M5 5l14 14M19 5L5 19',
  lock:'M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0v3M12 14v3',
  stop:'M12 2v9M6 5a9 9 0 1 0 12 0',
  search:'M2.6 10a7.4 7.4 0 1 0 14.8 0a7.4 7.4 0 1 0-14.8 0M15.5 15.5L21 21',
  help:'M2 12a10 10 0 1 0 20 0a10 10 0 1 0-20 0M9 9a3 3 0 1 1 4.5 2.6Q12 12.3 12 14M12 17h.01',
  table:'M3 4h18v16H3zM3 10h18m-18 5h18M10 10v10',
  copy:'M8 8h12v13H8zM4 16H3V3h12v1',
  note:'M4 3h16v13l-5 5H4zM15 21v-5h5M8 8h8M8 12h6',
  dot:'M12 2l8 4v6c0 5-5 8-8 10-3-2-8-5-8-10V6zM8 12l3 3 5-6',
  again:'M4 4v6h6M4 10a8.5 8.5 0 1 1 1 7',
  warn:'M12 3L2 21h20zM12 10v4m0 3v.1',
  cube:'M12 2l9 5v10l-9 5-9-5V7Z M3 7l9 5 9-5m-9 5v10',
  ring:'M3 12a9 9 0 1 0 18 0a9 9 0 1 0-18 0M12 7v5l3 2'
};
function ic(name,size=18,fill=false){
  return `<svg class="ico" width="${size}" height="${size}" viewBox="0 0 24 24" fill="${fill?'currentColor':'none'}" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${iconPaths[name]}"/></svg>`;
}
let data, jobs=[], gallery=[], papers=new Map(), active=[], current='home', sessionEnded=false;
let notice, poll, uploads=0, checking=false, pageVersion=0, pendingDetail=0, formDirty=false, activeEdit=null, taskBusy=false;
let catalog={keyword:'',source:'all',topic:'all',reading:'all',order:'default',page:1};
let plates={keyword:'',type:'all',show:'all',page:1};
let question={query:'',scope:'all',kind:'all',res:null,searching:false,seq:0};
const pages = {home:'文库概览',books:'全部文献',ask:'检索问答',graph:'知识图谱',figures:'图表回读',star:'收藏与笔记',import:'导入任务',archive:'已归档'};
const jobStatus={queued:'等待中',parse:'解析中',vector:'向量化',done:'已完成',duplicate:'已跳过',failed:'未完成',blocked:'受保护'};
const pending=j=>['queued','parse','vector'].includes(j.status);
const favorite=p=>p.starred||p.note;
const recent=p=>p.updated||p.created;
const sorted=rows=>[...rows].sort((a,b)=>recent(b).localeCompare(recent(a))||b.claims-a.claims||a.id.localeCompare(b.id));
const privateDoc=p=>p.source==='private';
const label=p=>privateDoc(p)?'个人文库':p.topic;
const paperKey=p=>`<span class="code" title="${h(p.id)}">${h(p.code)}</span>`;
const tag=s=>`<span class="tag">${h(s)}</span>`;
const pdfUrl=(pid,page=1)=>'/pdf/'+enc(pid)+'#page='+(Number(page)||1);
const pdf=(pid,page=1,text='打开 PDF')=>`<a class="link" href="${pdfUrl(pid,page)}" target="_blank" rel="noopener">${h(text)} ${ic('up',14)}</a>`;
const graphLink=(route,text)=>`<a class="link" href="#graph/${route.split('/').map(enc).join('/')}">${ic('graph',16)}${h(text)}</a>`;
const btn=(act,title,icon,id='',cls='btn')=>`<button type="button" class="${cls}" data-action="${act}" data-id="${h(id)}">${icon?ic(icon,16):''}${h(title)}</button>`;
function options(items,k){return items.map(item=>{let [id,name]=Array.isArray(item)?item:[item,item];return `<option value="${h(id)}"${k===id?' selected':''}>${h(name)}</option>`}).join('')}
function empty(icon,title,details,cta=''){return `<div class="empty"><span>${ic(icon,26)}</span><h3>${h(title)}</h3><p>${h(details)}</p>${cta}</div>`}
function toast(s,fail=false){
  const n=$('#toast');n.classList.toggle('error',fail);n.textContent=s;n.hidden=false;
  clearTimeout(notice);notice=setTimeout(()=>n.hidden=true,fail?6400:3200);
}
async function api(path,body,raw){
  const post=body!==undefined, opts={cache:'no-store',credentials:'same-origin',redirect:'error'};
  if(post){
    opts.method='POST';opts.headers={'X-Desk-Token':token,'Content-Type':raw?'application/pdf':'application/json'};
    if(raw) opts.headers['X-File-Name']=enc(raw);
    opts.body=raw?body:JSON.stringify(body);
  }
  let r;
  try {r=await fetch('/api/'+path,opts)}catch{throw Error('无法连接本地工作台，请检查服务是否运行。')}
  const item=await r.json().catch(()=>({error:'服务响应异常，请刷新页面。'}));
  if(!r.ok||item.error)throw Error(item.error||'未完成操作');
  return item;
}
function ingestState(d){
  data=d;papers=new Map(d.papers.map(p=>[p.id,p]));active=d.papers.filter(p=>!p.archived);
  if(!['all','journal','private','starred'].includes(question.scope)&&!active.find(p=>p.id===question.scope)){
    question.scope='all';question.res=null;
  }
}
function sidebar(){
  const nums={books:active.length,star:active.filter(favorite).length,archive:data.papers.length-active.length,import:jobs.filter(pending).length};
  function nav(ids){return ids.map(k=>`<a href="#${k}" ${current===k?'aria-current="page"':''}>${ic(k,19)}${pages[k]}${nums[k]||k==='books'?`<small>${nums[k]}</small>`:''}</a>`).join('')}
  $('#sidebar').innerHTML=`<a class="brand" href="#home"><img src="/mark.svg" width="36" height="36" alt=""><span>论文工作台<small>LOCAL LIBRARY</small></span></a>
    <nav><div class="group">工作空间</div>${nav(['home','books','ask','graph','figures'])}
    <div class="group">我的文库</div>${nav(['star','import','archive'])}</nav>
    <div class="foot"><button data-action="help">${ic('help')}使用说明</button>
    <div class="online"><span class="lamp"></span><span>本机服务运行中<small>127.0.0.1 · 离线检索</small></span><button class="icon" data-action="stop" title="停止本机服务" aria-label="停止本机服务">${ic('stop',17)}</button></div></div>`;
}
function header(){
  const isGraph=current==='graph';
  $('#bar').innerHTML=`<button class="icon menu" data-action="menu" aria-label="导航菜单">${ic('menu',21)}</button><h1>${pages[current]}</h1>
    <span class="fill"></span>${isGraph?`<a class="btn" target="_blank" rel="noopener" id="bigGraph" href="/graph">${ic('up',16)}独立打开</a>`:
    `<button data-action="quick" class="quick">${ic('search',17)}<span>搜索文献</span><kbd>Ctrl K</kbd></button>${btn('upload','导入 PDF','plus','','btn primary')}`}`;
}
function row(p,notes=false){
  return `<article class="paperRow">
    <button type="button" class="icon fav ${p.starred?'on':''}" data-action="star" data-id="${p.id}" aria-pressed="${p.starred}" aria-label="${p.starred?'取消收藏':'收藏'} ${h(p.code)}" title="${p.starred?'取消收藏':'收藏'}">${ic('star',19,p.starred)}</button>
    <div class="paperText"><button class="title" data-action="paper" data-id="${p.id}">${h(p.title)}</button>
      <div class="meta">${paperKey(p)}<span>${h(p.author||'作者未录入')}</span>${p.year?`<span>${h(p.year)}</span>`:''}<span>${p.pages} 页</span>${p.tags.map(tag).join('')}${p.note?ic('note',14):''}</div>
      ${notes&&p.note?`<p class="noteclip">${h(p.note)}</p>`:''}
    </div><span class="topic ${privateDoc(p)?'own':''}">${h(label(p))}</span>
    <span class="reading ${p.reading==='已读'?'done':p.reading==='在读'?'readingNow':''}">${h(p.reading)}</span>
    <a class="icon pdfBtn" href="${pdfUrl(p.id)}" aria-label="打开 ${h(p.code)} 的 PDF" title="打开 PDF" target="_blank" rel="noopener">${ic('paper',18)}</a>
    <button class="icon" data-action="paper" data-id="${p.id}" title="打开文献详情" aria-label="查看 ${h(p.code)} 详情">${ic('next',17)}</button>
  </article>`;
}
function askForm(hero=false){
  return `<form id="questionForm" autocomplete="off" class="searchBox">${ic('search',20)}<input id="question" aria-label="问题或关键词" maxlength="260" required value="${h(hero?'':question.query)}" placeholder="输入问题、术语或图表编号…"><button aria-label="查找证据" title="查找证据">${ic('right',20)}</button></form>`;
}
function examples(){
  return ['R23 表8 的收益与代价','消融实验怎么写？','C24 表文冲突'].map(t=>btn('example',t,'',t,'chip')).join('');
}
function renderHome(){
  const c=data.counts;
  const stats=[['books','在库文献',c.papers,'books'],['paper','原文片段',c.texts,'ask'],['figures','图表索引',c.figures+c.tables,'figures'],['proof','核对记录',c.claims,'checks']];
  const latest=sorted(active);
  return `<section class="hero">
    <div class="orb"><iframe title="本机三维图谱预览" src="/graph?mini=1" tabindex="-1" aria-hidden="true"></iframe></div>
    <div class="prompt"><div class="overline"><i></i>本地证据检索</div><h2>从论文中查找证据</h2>
    <p>在实刊和个人文库中检索原句，回到 PDF 核对出处。</p>
    ${askForm(true)}<div class="examples">${examples()}</div></div>
    <a class="orbLink" href="#graph">${ic('cube',16)}进入 3D 图谱 ${ic('up',14)}</a>
  </section>
  <section class="stats">${stats.map(([icon,name,n,act])=>`<button data-action="stat" data-id="${act}"><span class="badge">${ic(icon,22)}</span><span>${name}<strong>${count(n)}</strong></span>${ic('next',15)}</button>`).join('')}</section>
  <section class="panel"><div class="sectionTop"><h2>${recent(latest[0])?'最近整理':'文献速览'}</h2><a href="#books" class="link">全部文献 ${ic('right',16)}</a></div>
  <div class="rows">${latest.slice(0,6).map(p=>row(p)).join('')}</div></section>`;
}


function pager(total,limit,index){
  const pages=Math.max(1,Math.ceil(total/limit));
  if(pages<=1)return '';
  return `<div class="pager"><button class="btn" data-action="prev" ${index<=1?'disabled':''}>${ic('prev',16)}上一页</button>
    <span>${index} / ${pages}</span><button class="btn" data-action="next" ${index>=pages?'disabled':''}>下一页 ${ic('next',16)}</button></div>`;
}
function filterBox(value,name){
  return `<label class="filterKey">${ic('search',17)}<input type="search" id="keyword" autocomplete="off" maxlength="150" aria-label="${name}" value="${h(value)}" placeholder="${name}"></label>`;
}
function select(field,label,items,value){
  return `<select aria-label="${label}" data-filter="${field}">${options(items,value)}</select>`;
}
const statuses=['待阅读','在读','已读'];
function catalogPage(){
  const f=catalog,archive=current==='archive',star=current==='star';
  const topics=[...new Set(active.map(p=>p.topic))];
  return `<section class="panel">
    <div class="filters">${filterBox(f.keyword,'题名、作者、标签或笔记')}
      ${archive?'':select('source','文献来源',[['all','全部来源'],['journal','已核实刊'],['private','个人文库']],f.source)}
      ${archive?'':select('topic','论文主题',[['all','全部主题'],...topics],f.topic)}
      ${select('reading','阅读状态',[['all','阅读状态'],...statuses],f.reading)}
      ${select('order','排序方式',[['default','最近整理'],['name','题名排序'],['year','年份降序'],['code','编号排序']],f.order)}
      ${btn('reset','重置','','','link')}
    </div>
    <div class="sectionTop slim"><span id="total"></span>
    ${star?btn('export','导出笔记','export','','btn'):archive?'<span class="muted">已归档的论文仍可阅读与恢复</span>':''}</div>
    <div id="catalog" class="rows"></div>
  </section>`;
}
function renderRows(){
  const f=catalog,archive=current==='archive',star=current==='star';
  const tokens=f.keyword.toLowerCase().trim().split(/\s+/);
  const docs=sorted(data.papers.filter(p=>p.archived===archive&&(!star||favorite(p))&&
    (f.source==='all'||f.source===p.source)&&(f.reading==='all'||p.reading===f.reading)&&
    (f.topic==='all'||f.topic===p.topic)&&
    tokens.every(t=>[p.id,p.title,p.author,p.note,p.year,p.code,p.topic,...p.tags].join(' ').toLowerCase().includes(t))));
  if(f.order!=='default'){
    docs.sort((a,b)=>f.order==='name'?a.title.localeCompare(b.title,'zh'):f.order==='year'?b.year.localeCompare(a.year):a.code.localeCompare(b.code));
  }
  const size=12;f.page=Math.min(f.page,Math.max(1,Math.ceil(docs.length/size)));
  $('#total').textContent='共 '+docs.length+' 篇'+(star?' · 收藏或写有笔记':'');
  $('#catalog').innerHTML=docs.length?docs.slice((f.page-1)*size,f.page*size).map(p=>row(p,star)).join('')+pager(docs.length,size,f.page):
    (f.keyword||f.source!=='all'||f.reading!=='all'||f.topic!=='all'?empty('search','没有符合条件的文献','可以切换筛选范围，或清空检索词。',btn('reset','清空筛选','again')):
    archive?empty('archive','归档夹为空','个人论文归档后会保留在这里，同时移出问答和图谱。'):
    empty('star','把值得回读的论文放在这里','在文献旁点亮星标，或在详情里记录笔记。','<a href="#books" class="btn">浏览文献</a>'));
  if(star)$('#page [data-action="export"]').disabled=!docs.length;
  return docs;
}
function askPage(){
  const scope=[['all','全部在库文献'],['journal','已核实刊'],['private','个人文库'],['starred','仅收藏'],...sorted(active).map(p=>[p.id,p.code+' · '+p.title])];
  const sources=[['all','全部证据类型'],['text','只看论文原文'],['figure','只看图表'],['claim','只看核对记录'],['note','只看写作记录']];
  return `<section class="panel askPanel">
    <div class="askFilters"><span>检索范围</span>${select('scope','检索范围',scope,question.scope)}${select('kind','证据类型',sources,question.kind)}</div>
    ${askForm()}<div class="engine">${ic('lock',14)}本机检索 · 关键词 + BGE · 摘取原文与核对记录</div>
    </section><div id="results"></div>`;
}
function rangeLabel(from,to){
  return '第 '+from+(to&&String(from)!==String(to)?'–'+to:'')+' 页';
}
function sourceCard(r,i){
  const place=r.page?pdf(r.pid,r.page,rangeLabel(r.page,r.end)):'';
  const other=(r.pages||[]).slice(0,4).filter(n=>String(n)!==String(r.page)).map(n=>pdf(r.pid,n,'正文第 '+n+' 页')).join('');
  return `<article tabindex="-1" id="hit-${i+1}" class="refCard">
    <div class="scope"><b>[${i+1}]</b> <button class="link paperLink" data-id="${h(r.pid)}" data-action="paper">${h(r.code)} · ${h(r.title)}</button></div>
    <div class="sourceLabel">${h(r.label)}</div><p>${h(r.text)}</p>
    <div class="links">${place}${other}${graphLink(r.route,'查看关联')}${btn('focus','只查这篇','search',r.pid,'link')}</div>
  </article>`;
}
function renderResults(){
  const target=$('#results'),r=question.res;
  if(!target)return;
  if(question.searching){target.innerHTML='<div class="busy" role="status">正在本机匹配原文和图表…</div>';return}
  if(!r){
    target.innerHTML=`<section class="panel try"><h2>试着这样查</h2><p>用论文编号和图表号精确定位，或直接描述想查的问题。</p>
      <div class="examples">${examples()}</div><p class="muted">示例会切换到全部文献。个人批注只在文献列表中查找。</p></section>`;return;
  }
  if(r.mode==='empty'){
    target.innerHTML=`<section class="panel">${empty('search','未找到充分依据',r.message,btn('clearAsk','重新提问','again'))}</section>`;return;
  }
  const type={text:'原文摘录',claim:'已核记录',note:'写作参考',figure:'图表定位'}[r.kind];
  const caution=r.relation&&r.relation!=='支持';
  const src=r.hits[0];
  const related=r.hits.find(t=>t.pid===src.pid&&t.type==='figure');
  const back=(related?.pages||[]).find(p=>Number(p)!==Number(src.page));
  const openPage=pdf(src.pid,src.page,related?'图表第 '+src.page+' 页':'核对第 '+src.page+' 页');
  target.innerHTML=`<section class="panel evidence ${caution?'caution':''}"><div class="sectionTop"><h2>${ic(caution?'warn':'proof',21)}${type} ${r.relation?tag(r.relation):''}</h2>
    ${btn('copy','复制答案','copy','','link')}</div><div class="answerText">
    ${r.blocks.map(b=>`<div><h3>${h(b.label)}</h3><p>${h(b.text)} <button title="定位依据" data-action="ref" data-id="${b.ref}">[${b.ref}]</button></p></div>`).join('')}</div>
    <div class="answerMeta"><span>${h(src.code)} · ${h(src.label)}</span><div class="links">${openPage}${back?pdf(src.pid,back,'正文第 '+back+' 页'):''}</div></div></section>
    <section class="panel refs"><div class="sectionTop"><h2>出处与相关材料</h2><span class="muted">${r.mode==='exact'?'编号定位':'混合检索'} · ${r.hits.length} 条</span></div>
    ${r.hits.map(sourceCard).join('')}</section>`;
}
async function ask(query,reset=false){
  query=query.trim();if(!query){$('#question')?.focus();return}
  if(reset){question.scope='all';question.kind='all'}
  const seq=++question.seq;
  question.query=query;question.res=null;question.searching=true;
  go('ask');
  try{
    const r=await api('ask',{query,scope:question.scope,kind:question.kind});
    if(seq===question.seq)question.res=r;
  }catch(err){if(seq===question.seq)question.res={mode:'empty',message:err.message}}
  finally{if(seq===question.seq){question.searching=false;if(current==='ask')renderResults()}}
}
function clearAnswer(){
  question.seq++;question.searching=false;question.res=null;
}
function figuresPage(){
  const f=plates;
  return `<section class="panel">
    <div class="filters">${filterBox(f.keyword,'图表题名、论文编号或核对编号')}
    ${select('type','图表类别',[['all','图和表'],['图','只看图'],['表','只看表']],f.type)}
    ${select('show','图表范围',[['all','全部图表'],['preview','有预览'],['claim','有核对记录'],['body','正文已定位']],f.show)}
    ${btn('reset','重置','','','link')}</div>
    <div class="sectionTop slim"><span id="total"></span><span class="muted">来自已核实刊 · 页码按 PDF 计</span></div>
    <div id="gallery" class="gallery"></div><div id="fpager"></div>
    </section>`;
}
function plateCard(t){
  const p=papers.get(t.pid),where=t.key+' · '+rangeLabel(t.start,t.end);
  const body=t.pages.length?pdf(p.id,t.pages[0],'正文第 '+t.pages[0]+' 页'):'';
  const query=p.code+' '+t.key;
  return `<article class="plate">
    <a class="thumb" target="_blank" rel="noopener" href="${pdfUrl(t.pid,t.start)}" title="核对原始页面">${t.thumb?`<img loading="lazy" src="${h(t.thumb)}" alt="${h(t.title)}">`:`<span>${ic(t.key.startsWith('表')?'table':'figures',30)}在 PDF 中查看</span>`}</a>
    <div class="plateDesc"><div class="meta">${paperKey(p)}<strong>${h(where)}</strong>${t.claims.map(tag).join('')}</div>
    <h3>${h(t.title)}</h3><button class="smallPaper" data-id="${t.pid}" data-action="paper">${h(p.title)}</button>
    <div class="links">${pdf(t.pid,t.start,'原页')}${body}${btn('example','查证据','ask',query,'link')}${graphLink('item/'+p.id+'/'+t.key,'图谱')}</div></div>
  </article>`;
}
function renderGallery(){
  const f=plates,tokens=f.keyword.toLowerCase().trim().split(/\s+/);
  let rows=gallery.filter(t=>{
    const p=papers.get(t.pid);
    return (f.type==='all'||t.key.startsWith(f.type))&&(f.show==='all'||f.show==='preview'&&t.thumb||
      f.show==='claim'&&t.claims.length||f.show==='body'&&t.pages.length)&&
      tokens.every(x=>[t.key,t.title,t.topic,t.shape,t.question,p.title,t.pid,p.code,...t.claims].join(' ').toLowerCase().includes(x));
  });
  rows.sort((a,b)=>Number(!!b.thumb)-Number(!!a.thumb)||b.claims.length-a.claims.length);
  const cap=12;f.page=Math.min(f.page,Math.max(1,Math.ceil(rows.length/cap)));
  $('#total').textContent='共 '+rows.length+' 项 · '+rows.filter(t=>t.thumb).length+' 项有预览';
  $('#gallery').innerHTML=rows.length?rows.slice((f.page-1)*cap,f.page*cap).map(plateCard).join(''):empty('figures','未匹配到图表','可以尝试查询 R23 表8。',btn('reset','清空筛选','again'));
  $('#fpager').innerHTML=pager(rows.length,cap,f.page);
}


function importPage(){
  return `<section class="panel ingest">
    <button type="button" id="dropzone" data-action="upload"><span>${ic('import',29)}</span><strong>拖入 PDF，或点击选择文件</strong>
    <span>支持多选 · 每份最多 ${data.limit} MB、500 页 · 扫描件需先完成 OCR</span></button>
    <div class="importInfo">${ic('lock',17)}<p>文件只存到这台电脑的个人文库。后台会逐页提取文字、建立本地向量，并更新图谱。重复的 PDF 自动跳过，已核实刊与写作技能保持原样。</p></div>
  </section>
  <section class="panel"><div class="sectionTop"><h2>最近的任务</h2><span class="muted" id="jobCount"></span></div><div id="jobs"></div></section>`;
}
let rejected=[];
function renderJobs(){
  if(!$('#jobs'))return;
  const rows=[...rejected,...jobs];
  $('#jobCount').textContent=uploads?'还有 '+uploads+' 个待发送':jobs.filter(pending).length+' 个处理中';
  $('#jobs').innerHTML=rows.length?rows.map(j=>`<article class="job">
    <div class="badge">${ic(j.status==='done'?'check':j.status==='failed'?'warn':pending(j)?'ring':'paper',20)}</div>
    <div class="jobInfo"><h3>${h(j.name)}</h3><p>${h(j.info)}</p>${pending(j)?`<progress value="${j.progress}" max="100"></progress>`:''}<small>${h(j.created?.replace('T',' '))}</small></div>
    <span class="tag ${j.status==='failed'?'danger':''}">${jobStatus[j.status]}</span>
    ${j.pid?btn('paper','查看','next',j.pid,'link'):''}</article>`).join(''):
    empty('paper','暂时没有导入记录','选中论文后，可以在这里查看解析和向量化进度。');
}
async function sendFiles(files){
  if(!files.length)return;
  if(uploads){toast('请等当前文件发送完再添加。');return}
  uploads=files.length;rejected=[];
  go('import');
  for(const f of files){
    try{
      if(!/\.pdf$/i.test(f.name)||!f.size||f.size>data.limit*1048576)throw Error('请选择 48 MB 以内、非空的 PDF。');
      const item=await api('upload',f,f.name);
      jobs=[item,...jobs.filter(j=>j.id!==item.id)];
    }catch(err){rejected.push({name:f.name,status:'failed',info:err.message})}
    uploads--;renderJobs();
  }
  await monitor(true);
}
async function monitor(force=false){
  if(sessionEnded)return;
  clearTimeout(poll);
  if(checking){poll=setTimeout(()=>monitor(true),1050);return}
  checking=true;
  try{
    const list=await api('jobs');
    const changed=list.some(j=>j.status==='done'&&!jobs.some(k=>k.id===j.id&&k.status==='done'));
    const refresh=changed||force||list.some(j=>j.status==='done'&&!papers.has(j.pid));
    jobs=list;
    if(refresh){
      const latest=await api('state');
      const altered=latest.papers.length!==papers.size;
      ingestState(latest);
      if(altered){
        if(current==='graph')toast('文库已更新。重新进入图谱即可查看。');
        else if(['home','books','star','archive'].includes(current)&&!$('#sheet').open&&!$('#question')?.value)render();
        else if(current==='ask'&&!question.searching){
          const old=$('#question').value;$('#page').innerHTML=askPage();$('#question').value=old;renderResults();
        }
      }
    }
    sidebar();renderJobs();
  }catch(err){toast(err.message,true)}
  finally{
    checking=false;
    if(!sessionEnded&&(uploads||jobs.some(pending)))poll=setTimeout(monitor,950);
  }
}
function sheetMarkup(detail){
  const p=detail.paper,own=privateDoc(p),arch=p.archived;
  const text=detail.excerpt;
  const extra=p.blanks.length?`<p class="warning">第 ${p.blanks.slice(0,18).join('、')}${p.blanks.length>18?' 等':''} 页缺少有效文字，请对照原页。</p>`:'';
  return `<div class="sheetTop"><span>${paperKey(p)} ${h(label(p))}${arch?' · 已归档':''}</span><button class="icon" data-action="close" aria-label="关闭详情">${ic('x',21)}</button></div>
    <div class="sheetBody">
      <h2 id="paperName">${h(p.title)}</h2><p class="muted">${h(p.author||'作者未录入')} · ${p.pages} 页 · ${p.units} 条记录</p>
      <div class="links tools">${pdf(p.id)}${arch?'':btn('focus','只查这篇','search',p.id,'link')+graphLink('paper/'+p.id,'图谱定位')}</div>
      ${extra}
      <form id="editForm" autocomplete="off">
      <div class="fieldPair"><label>阅读状态<select name="reading">${options(statuses,p.reading)}</select></label>
        <label>年份<input name="year" placeholder="选填" value="${h(p.year)}" maxlength="4" inputmode="numeric" pattern="[12][0-9]{3}"></label>
        <label class="starCheck"><input type="checkbox" name="starred" ${p.starred?'checked':''}>收藏</label></div>
      ${own?`<details><summary>编辑题名和作者</summary>
        <label>题名<input required name="title" maxlength="180" value="${h(p.title)}"></label><label>作者<input name="author" maxlength="90" value="${h(p.author)}"></label></details>`:''}
      <label>标签<input name="tags" placeholder="用逗号分隔，最多 12 个" maxlength="300" value="${h(p.tags.join('，'))}"></label>
      <label>阅读笔记<textarea name="note" rows="4" placeholder="记下方法、实验条件或需要回读的页码…" maxlength="8000">${h(p.note)}</textarea></label>
      <div class="formEnd"><button class="btn primary" id="save">${ic('check',17)}保存记录</button>
        ${own?btn('archive',arch?'恢复入库':'归档文献',arch?'again':'archive',p.id,'link'):''}</div>
      <div id="editMessage" role="status"></div></form>
      ${detail.parts.length?`<section class="sub"><h3>按章节查原文</h3><div class="examples">${detail.parts.map(s=>btn('section',s,'',s,'chip')).join('')}</div></section>`:''}
      ${text?`<section class="sub"><h3>${h(text.section)} · 原文摘录</h3><p>${h(text.text)}</p>${pdf(p.id,text.first,'回读第 '+text.first+' 页')}</section>`:''}
      ${detail.claims.length?`<section class="sub"><h3>核对记录</h3>${detail.claims.map(c=>`<button type="button" class="subLink" data-action="example" data-id="${c.id}"><span>${h(c.id)} · ${h(c.relation)}<b>${h(c.claim)}</b></span>${ic('next',15)}</button>`).join('')}</section>`:''}
      ${detail.near.length?`<section class="sub"><h3>语义近邻</h3>${detail.near.map(([id,v])=>`<button type="button" class="subLink" data-action="paper" data-id="${id}"><span>${h(papers.get(id)?.code)} · 相似度 ${Number(v).toFixed(3)}<b>${h(papers.get(id)?.title)}</b></span>${ic('next',15)}</button>`).join('')}</section>`:''}
    </div>`;
}
function mayClose(){
  return !taskBusy&&(!formDirty||window.confirm('还有未保存的阅读记录，确定放弃修改？'));
}
function closeSheet(){
  if(!mayClose())return false;
  pendingDetail++;formDirty=false;activeEdit=null;
  if($('#sheet').open)$('#sheet').close();
  return true;
}
async function openPaper(id){
  if(!mayClose())return;
  const seq=++pendingDetail;
  try{
    const d=await api('paper/'+enc(id));if(seq!==pendingDetail)return;
    formDirty=false;activeEdit=d.paper;
    const sheet=$('#sheet');sheet.innerHTML=sheetMarkup(d);
    if(!sheet.open)sheet.showModal();
    sheet.scrollTop=0;
  }catch(err){toast(err.message,true)}
}
async function savePaper(archive=false){
  if(taskBusy||!activeEdit)return;
  const p=activeEdit,form=$('#editForm'),values=Object.fromEntries(new FormData(form));
  values.tags=values.tags.split(/[,，、\n]+/).map(s=>s.trim()).filter(Boolean);
  values.starred=form.elements.starred.checked;
  if(archive){
    if(!p.archived&&!window.confirm('将这篇文献移出检索与图谱？文件和阅读记录会保留，可从已归档中恢复。'))return;
    values.archived=!p.archived;
  }
  taskBusy=true;$('#save').disabled=true;$('#editMessage').textContent='正在保存…';
  try{
    await api('edit',{pid:p.id,patch:values,rev:p.rev});
    formDirty=false;taskBusy=false;closeSheet();
    ingestState(await api('state'));
    if(archive||current==='ask'&&question.scope==='starred')clearAnswer();
    render();toast(archive?(p.archived?'已恢复入库':'已归档，可随时恢复'):'阅读记录已保存');
  }catch(err){
    if($('#editMessage')){$('#editMessage').textContent=err.message;$('#save').disabled=false}
    else toast(err.message,true);
  }finally{taskBusy=false}
}
async function markStar(id){
  const p=papers.get(id);if(!p)return;
  const r=await api('edit',{pid:id,rev:p.rev,patch:{starred:!p.starred}});
  Object.assign(p,r);sidebar();
  if(current==='home'){
    const q=$('#question').value;
    const panel=document.createElement('div');panel.innerHTML=renderHome().split('<section class="panel">').pop();
    $('#page .panel').replaceChildren(...panel.childNodes);$('#question').value=q;
  }else renderRows();
  toast(p.starred?'已收藏':'已取消收藏');
}
function exportNotes(){
  const docs=renderRows();
  const escape=s=>String(s).replace(/[\\*_\[\]#<>`~|]/g,'\\$&');
  const md='# 收藏与阅读笔记\n\n'+docs.map(p=>['## '+p.code+' · '+escape(p.title),'',
    [p.author,p.year,p.reading,...p.tags].filter(Boolean).map(escape).join(' · '),'',escape(p.note||'暂无笔记')].join('\n')).join('\n\n');
  const link=document.createElement('a');link.href=URL.createObjectURL(new Blob(['\ufeff',md],{type:'text/markdown;charset=utf-8'}));
  link.download='文库笔记-'+new Date().toISOString().slice(0,10)+'.md';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),10000);
}
function help(){
  const c=data.counts;
  $('#info').innerHTML=`<div class="sheetTop"><h2 id="infoName">使用说明</h2><button class="icon" data-action="hideInfo" aria-label="关闭说明">${ic('x',20)}</button></div>
    <div class="sheetBody"><h3>从哪里开始</h3>
    <p>点「导入 PDF」加入个人文库。任务完成后即可查找原文和近邻。点文献题名能添加标签、笔记与阅读状态。在「收藏与笔记」可以把当前筛选结果导出为 Markdown。</p>
    <h3>如何核对答案</h3><p>试试「R23 表8」或「C24」。编号优先精确定位，其余问题用关键词和本地向量排序。答案来自原文或已有核对记录。图表页码和提及它的正文页码可能不同。</p>
    <h3>数据保存在本机</h3><p>当前使用第 ${h(data.baseline)} 版研究学习集，包含 ${data.sources} 篇实刊和 ${c.notes} 条写作记录。个人 PDF、阅读记录和向量独立保存在写作库数据下的「个人文库」。备份前请先停止服务。</p>
    <h3>模型与图谱</h3><p>${h(data.model)} · ${data.dims} 维。关系图使用论文原文的平均向量，互为前三近邻时连线。相似性只用于导航。问答采用本机原句摘取，未调用外部生成模型。</p></div>`;
  $('#info').showModal();
}


async function copyAnswer(){
  const r=question.res;
  if(!r?.blocks?.length)return;
  const ids=[...new Set(r.blocks.map(b=>b.ref))];
  const t=question.query+'\n\n'+r.blocks.map(b=>b.label+' · '+b.text+' ['+b.ref+']').join('\n')+'\n\n'+ids.map(n=>{
    const s=r.hits[n-1];return '['+n+'] '+s.code+' '+s.title+'，'+s.label+'，PDF '+rangeLabel(s.page,s.end);
  }).join('\n');
  try{await navigator.clipboard.writeText(t);toast('答案和对应出处已复制')}
  catch{
    $('#info').innerHTML=`<div class="sheetTop"><h2 id="infoName">复制答案与出处</h2>${btn('hideInfo','关闭','x','','link')}</div><textarea rows="12" readonly>${h(t)}</textarea>`;
    $('#info').showModal();$('#info textarea').select();
  }
}
function setMenu(show){
  $('#sidebar').classList.toggle('opened',show);$('#mobileShade').hidden=!show;
}
function go(path){
  if(location.hash==='#'+path)render();
  else location.hash=path;
}
function resetFilters(){
  if(current==='figures')plates={keyword:'',type:'all',show:'all',page:1};
  else catalog={keyword:'',source:'all',topic:'all',reading:'all',order:'default',page:1};
}
async function render(){
  if(!data||sessionEnded)return;
  const seq=++pageVersion;
  const segments=location.hash.slice(1).split('/');
  const previous=current;current=Object.hasOwn(pages,segments[0])?segments[0]:'home';
  if(previous!==current&&['books','star','archive','figures'].includes(current))resetFilters();
  setMenu(false);sidebar();header();
  document.title=pages[current]+' · 论文工作台';
  document.body.classList.toggle('showGraph',current==='graph');
  const root=$('#page');
  const warning=data.stale?'<p class="warning">原库已更新。请刷新原知识图谱后重启工作台，当前显示上次加载的快照。</p>':'';
  window.scrollTo({top:0,behavior:'instant'});
  try{
    if(current==='graph'){
      const route=segments.slice(1).map(v=>enc(decodeURIComponent(v))).join('/');
      const url='/graph'+(route?'#'+route:'');
      $('#bigGraph').href=url;
      root.innerHTML=`<iframe id="atlas" src="${h(url)}" title="知识图谱，可使用图中控件旋转、缩放并回读原文"></iframe>`;
      $('#atlas').onload=function(){
        this.contentWindow.addEventListener('hashchange',()=>{if(current==='graph')$('#bigGraph').href=this.contentWindow.location.href});
      };
    }else if(current==='home')root.innerHTML=warning+renderHome();
    else if(['books','star','archive'].includes(current)){root.innerHTML=warning+catalogPage();renderRows()}
    else if(current==='ask'){root.innerHTML=warning+askPage();renderResults()}
    else if(current==='figures'){
      if(segments[1]==='previews'&&previous!=='figures')plates.show='preview';
      root.innerHTML=warning+figuresPage();$('#gallery').innerHTML='<div class="busy">正在读取图表…</div>';
      if(!gallery.length)gallery=await api('figures');
      if(seq===pageVersion)renderGallery();
    }else if(current==='import'){root.innerHTML=warning+importPage();renderJobs();monitor()}
  }catch(err){
    if(seq===pageVersion)root.innerHTML=empty('warn','页面暂时无法加载',err.message,btn('retry','重新加载','again'));
  }
}
async function action(act,id,node){
  if(['focus','example'].includes(act)&&!closeSheet())return;
  switch(act){
    case 'upload': if(!uploads)$('#picker').click();else toast('有文件正在提交，请稍候');break;
    case 'paper':await openPaper(id);break;
    case 'close':closeSheet();break;
    case 'archive':await savePaper(true);break;
    case 'star':await markStar(id);break;
    case 'menu':setMenu(!$('#sidebar').classList.contains('opened'));break;
    case 'stat':
      if(id==='checks')go('graph/claims');
      else {if(id==='ask'){question.kind='text';question.scope='all';question.query='';clearAnswer()}go(id)}
      break;
    case 'focus':
      question.scope=id;question.kind='all';question.query='';clearAnswer();go('ask');setTimeout(()=>$('#question')?.focus(),80);break;
    case 'example':await ask(id,true);break;
    case 'section':{
      const pid=activeEdit?.id;if(!pid||!closeSheet())return;
      question.scope=pid;question.kind='text';await ask(id);break;
    }
    case 'clearAsk':question.query='';clearAnswer();render();$('#question')?.focus();break;
    case 'copy':await copyAnswer();break;
    case 'export':exportNotes();break;
    case 'ref':{
      const ref=$('#hit-'+id);ref?.focus();ref?.scrollIntoView({block:'center'});break;
    }
    case 'quick':
      if(current==='books')resetFilters();
      go('books');setTimeout(()=>$('#keyword')?.focus(),80);break;
    case 'reset':resetFilters();render();break;
    case 'prev':case 'next':{
      const f=current==='figures'?plates:catalog;
      f.page+=act==='next'?1:-1;
      current==='figures'?renderGallery():renderRows();window.scrollTo(0,0);break;
    }
    case 'help':setMenu(false);help();break;
    case 'hideInfo':$('#info').close();break;
    case 'stop':
      if(uploads){toast('请等待文件提交完成后再停止。');return}
      if(!confirm('停止本机工作台？未完成的入库任务会在下次启动时继续。'))return;
      await api('stop',{stop:true});sessionEnded=true;clearTimeout(poll);
      document.body.className='';$('#app').innerHTML=`<main class="ended">${empty('stop','本机服务已停止','双击「启动工作台.cmd」即可重新打开。')}</main>`;break;
    case 'retry':location.reload();break;
  }
}
document.addEventListener('click',e=>{
  const a=e.target.closest('a[href^="#"]');
  if(a&&$('#sheet').open&&!closeSheet()){e.preventDefault();return}
  if(a?.closest('#sidebar'))setMenu(false);
  if(a?.getAttribute('href')==='#content'){e.preventDefault();$('#content').focus();return}
  const b=e.target.closest('[data-action]');
  if(!b)return;
  e.preventDefault();
  action(b.dataset.action,b.dataset.id||'',b).catch(err=>toast(err.message,true));
});
document.addEventListener('submit',e=>{
  e.preventDefault();
  if(e.target.id==='questionForm')ask($('#question').value,current==='home');
  if(e.target.id==='editForm')savePaper();
});
document.addEventListener('input',e=>{
  if(e.target.closest('#editForm'))formDirty=true;
  if(e.target.id==='keyword'){
    const f=current==='figures'?plates:catalog;f.keyword=e.target.value;f.page=1;
    if(current==='figures'){if(gallery.length)renderGallery()}else renderRows();
  }
});
document.addEventListener('change',e=>{
  if(e.target.id==='picker'){
    const files=[...e.target.files];e.target.value='';sendFiles(files);return;
  }
  const key=e.target.dataset.filter;
  if(!key)return;
  if(current==='ask'){
    question[key]=e.target.value;question.query=$('#question').value;clearAnswer();renderResults();
  }else{
    const f=current==='figures'?plates:catalog;f[key]=e.target.value;f.page=1;
    if(current==='figures'){if(gallery.length)renderGallery()}else renderRows();
  }
});
document.addEventListener('keydown',e=>{
  if(e.key==='Escape')setMenu(false);
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'&&!$('dialog[open]')&&data&&!sessionEnded){
    e.preventDefault();action('quick');
  }
});
$('#sheet').addEventListener('cancel',e=>{e.preventDefault();closeSheet()});
$('#sheet').addEventListener('click',e=>{if(e.target===$('#sheet')&&e.clientX<e.target.getBoundingClientRect().left)closeSheet()});
for(const key of ['dragenter','dragover','drop','dragleave']){
  window.addEventListener(key,e=>{
    if(!e.dataTransfer?.types.includes('Files'))return;
    e.preventDefault();if(!data||sessionEnded||$('dialog[open]'))return;
    $('#dropzone')?.classList.toggle('drag',key==='dragenter'||key==='dragover');
    if(key==='drop')sendFiles([...e.dataTransfer.files]);
  });
}
window.addEventListener('hashchange',()=>{
  if($('#sheet').open&&!closeSheet()){
    history.replaceState(null,'','#'+current);return;
  }
  render();
});
window.addEventListener('beforeunload',e=>{if(formDirty||uploads){e.preventDefault();e.returnValue=''}});
async function start(){
  try{
    const [s,j]=await Promise.all([api('state'),api('jobs')]);
    ingestState(s);jobs=j;
    await render();
    if(jobs.some(pending)||jobs.some(x=>x.status==='done'&&!papers.has(x.pid)))monitor(true);
  }catch(err){$('#page').innerHTML=empty('warn','没有连上文库',err.message,btn('retry','重试','again'))}
}
start();
