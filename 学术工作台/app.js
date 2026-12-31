'use strict';
const $ = q => document.querySelector(q);
const h = v => String(v ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const count = n=>Number(n).toLocaleString('zh-CN');
const enc = encodeURIComponent;
const token = $('meta[name="desk-token"]').content;
const iconPaths = {
  dots:'M5 12a1 1 0 1 0 2 0 1 1 0 0 0-2 0m6 0a1 1 0 1 0 2 0 1 1 0 0 0-2 0m6 0a1 1 0 1 0 2 0 1 1 0 0 0-2 0',
  grid:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  open:'M9 3H3v6m12-6h6v6M3 15v6h6m12-6v6h-6',
  closeUp:'M4 12h16M12 4v16',
  closeDown:'M4 12h16',
  back:'M19 12H5m6-6-6 6 6 6',
  down:'M6 9l6 6 6-6',
  bookmark:'M6 3h12v18l-6-4-6 4z',
  enter:'M20 5v9H4m5-5-5 5 5 5',
  filter:'M3 6h10m4 0h4M3 18h4m4 0h10M15 4v4m-6 8v4M3 12h3m4 0h11M8 10v4',
  node:'M4 13a2 2 0 1 1 0 4 2 2 0 0 1 0-4M12 3a2 2 0 1 1 0 4 2 2 0 0 1 0-4M20 12a2 2 0 1 1 0 4 2 2 0 0 1 0-4M12 17a2 2 0 1 1 0 4 2 2 0 0 1 0-4M5.4 13.5l5-7M13.6 6.4 19 12.5m-13.2 3.4 4.4 2.3m3.6-.1 4.5-2.9M12 7v10',
  send:'M7 10l5-5 5 5M12 5v14',
  tray:'M4 4h16l2 10v6H2v-6zM2 14h6l1.5 2h5l1.5-2h6',
  arrow:'M5 5h14v14M4 20 19 5',
  page:'M4 3h16v18H4zM8 8h8m-8 4h8m-8 4h5',
  panel:'M3 4h18v16H3zM10 4v16M6 8h1m-1 4h1',
  shelf:'M4 4v16M8 4v16M12 5v15M16 4l4 15M4 8h4M4 16h4',
  lamp:'M7 18h10M10 21h4M8 15a7 7 0 1 1 8 0',
  edit:'M4 17l-1 4 4-1L20 7l-3-3zM14 7l3 3M12 20h9',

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
  return `<svg class="ico" width="${size}" height="${size}" viewBox="0 0 24 24" fill="${fill?'currentColor':'none'}" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${iconPaths[name]}"/></svg>`;
}
let data, jobs=[], gallery=[], papers=new Map(), active=[], current='home', sessionEnded=false;
let notice, poll, uploads=0, checking=false, pageVersion=0, pendingDetail=0, formDirty=false, activeEdit=null, taskBusy=false;
let catalog={keyword:'',source:'all',topic:'all',reading:'all',order:'default',page:1};
let plates={keyword:'',type:'all',show:'all',page:1};
let question={query:'',scope:'all',kind:'all',res:null,searching:false,seq:0};
const pages = {home:'概览',books:'文献库',ask:'检索问答',graph:'知识图谱',figures:'图表回读',star:'收藏与笔记',import:'导入任务',archive:'已归档'};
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
let libraryView='rows', homeView='all', artIndex=0, galleryPromise=null, quickIndex=0;
let sidePage=null, readerState=null;
const paletteColors={
  speech:'#4071a2',network:'#42877e',model:'#7077b1',privacy:'#9168a6',social:'#b96751',
  chain:'#b38336',crypto:'#788e5e',system:'#457e96',personal:'#a65047',others:'#697581'
};
const colorFor=category=>paletteColors[category]||paletteColors.others;
const iconBtn=(act,symbol,title,id='',cls='')=>`<button class="icon ${cls}" type="button" data-action="${act}" data-id="${h(id)}" title="${h(title)}" aria-label="${h(title)}">${ic(symbol,18)}</button>`;
const pageUrl=(pid,page=1,size='small')=>'/page/'+enc(pid)+'/'+Math.max(Number(page)||1,1)+'/'+size+'.jpg';
const thumb=(p,n=1,extra='')=>`<button type="button" class="leaf ${extra}" data-action="peek" data-id="${p.id}" data-num="${n}" aria-label="预览 ${h(p.code)} 第 ${n} 页" title="预览第 ${n} 页">
  <span>${ic('paper',20)}</span><img loading="lazy" decoding="async" src="${pageUrl(p.id,n)}" alt=""></button>`;
const topicMark=p=>`<span class="topic" style="--dot:${colorFor(p.category)}"><i></i>${h(label(p))}</span>`;
const titleTop=(title,n='',extra='')=>`<div class="pageTitle"><div><h1>${h(title)}</h1>${n!==''?`<span class="pageCount">${h(n)}</span>`:''}</div><div class="endTools">${extra}</div></div>`;
const getPlates=async()=>{
  if(!gallery.length){
    if(!galleryPromise)galleryPromise=api('figures').finally(()=>galleryPromise=null);
    gallery=await galleryPromise;
  }
  return gallery;
};
function sidebar(){
  const navs=['home','books','ask','graph','figures','star'];
  function link(k){return `<a href="#${k}" ${current===k?'aria-current="page"':''}><span>${ic(k,18)}</span>${pages[k]}</a>`}
  $('#sidebar').innerHTML=`<div class="mobileOnly menuLabel">论文工作台${iconBtn('menu','x','关闭导航')}</div>
    ${navs.map(link).join('')}<div class="mobileOnly menuLast">${link('import')}${link('archive')}
    ${btn('help','使用说明','help','','menuItem')}${btn('stop','停止本机服务','stop','','menuItem')}</div>`;
  const queue=$('#jobDot');if(queue)queue.hidden=!jobs.some(pending);
}
function header(){
  $('.menu').innerHTML=ic('menu',21);
  const amount=data.papers.length-active.length;
  const graphButton=current==='graph'?`<a class="btn openGraph" target="_blank" rel="noopener" id="bigGraph" href="/graph">${ic('open',16)}<span>独立打开</span></a>`:'';
  $('#bar').innerHTML=`<button type="button" class="quick" data-action="quick" aria-label="搜索文献 Ctrl K" title="快速查找文献 Ctrl K">${ic('search',18)}<kbd>Ctrl K</kbd></button>
   ${graphButton||`<button type="button" class="btn primary uploadBtn" data-action="upload">${ic('plus',17)}<span>导入 PDF</span></button>`}
   <div class="moreWrap"><button class="icon" data-action="more" aria-label="更多操作" aria-expanded="false" aria-controls="moreMenu">${ic('dots',22)}<i id="jobDot" ${jobs.some(pending)?'':'hidden'}></i></button>
    <div id="moreMenu" hidden><div class="service"><i></i><div>本机服务运行中<small>本地检索 · BGE</small></div></div>
    <a class="menuItem" href="#import">${ic('tray',17)}导入任务 <small>${jobs.filter(pending).length||''}</small></a>
    <a class="menuItem" href="#archive">${ic('archive',17)}已归档 <small>${amount||''}</small></a>
    ${btn('help','使用说明','help','','menuItem')}${btn('stop','停止本机服务','stop','','menuItem stopBtn')}</div></div>`;
}
function setMore(open){
  if(!$('#moreMenu'))return;
  $('#moreMenu').hidden=!open;
  $('[data-action=more]').setAttribute('aria-expanded',String(open));
}
function row(p,notes=false){
  const meta=[p.author||'作者未录入',p.year,p.pages+' 页'].filter(Boolean).map(h).join('<span class="dotSep">·</span>');
  return `<article class="paperRow">
    ${thumb(p)}
    <div class="paperText">
      <button class="title" data-action="paper" data-id="${p.id}" title="${h(p.title)}">${h(p.title)}</button>
      <div class="meta"><span class="byline">${meta}</span><span class="sep"></span>${topicMark(p)}
      ${p.reading!=='待阅读'?`<span class="reading ${p.reading==='在读'?'readingNow':'done'}">${h(p.reading)}</span>`:''}
      ${p.note?ic('note',14):''}</div>
      ${p.tags.length?`<div class="tags">${p.tags.map(tag).join('')}</div>`:''}
      ${notes&&p.note?`<p class="noteclip">${h(p.note)}</p>`:''}
    </div>
    <div class="rowOps">${paperKey(p)}
      <a class="icon pdfBtn" href="${pdfUrl(p.id)}" aria-label="打开 ${h(p.code)} 的 PDF" title="打开原始 PDF" target="_blank" rel="noopener">${ic('up',17)}</a>
      <button class="icon fav ${p.starred?'on':''}" data-action="star" data-id="${p.id}" aria-pressed="${p.starred}" aria-label="${p.starred?'取消收藏':'收藏'} ${h(p.code)}" title="${p.starred?'取消收藏':'收藏'}">${ic('star',19,p.starred)}</button>
    </div>
  </article>`;
}
function askForm(hero=false){
  return `<form id="questionForm" autocomplete="off" class="searchBox">${ic('search',21)}<input id="question" aria-label="问题或关键词" maxlength="260" required value="${h(hero?'':question.query)}" placeholder="输入研究问题、关键词或论文编号…" spellcheck="false"><button aria-label="查找证据" title="查找证据"><span>检索</span>${ic('right',17)}</button></form>`;
}
function examples(){
  return ['R23 表8 的收益与代价','消融实验怎么写？','C24 表文冲突'].map(t=>btn('example',t,'',t,'chip')).join('');
}
function viewControls(){
  return `<span class="viewModes" role="group" aria-label="文献视图">${[['rows','list','列表'],['tiles','grid','封面']].map(([mode,icon,title])=>`<button class="icon" data-action="view" data-id="${mode}" aria-label="${title}视图" title="${title}视图" aria-pressed="${libraryView===mode}">${ic(icon,17)}</button>`).join('')}</span>`;
}

function mapPreview(){
  const points={speech:[154,88],model:[248,43],privacy:[355,55],social:[331,161],chain:[72,48],crypto:[60,147],
    system:[199,174],network:[252,110],personal:[122,168],others:[128,27]};
  const buckets=new Map(),coords=new Map(),dots=[],paths=[],labels=[];
  active.forEach(p=>{
    const k=Object.hasOwn(points,p.category)?p.category:'others';
    if(!buckets.has(k))buckets.set(k,[]);buckets.get(k).push(p);
  });
  const tagOffsets={speech:[-7,-22],network:[18,23],system:[0,30],privacy:[0,24],crypto:[-3,26],model:[0,-18]};
  // Reserve labels and hub hit areas before placing individual papers.
  const blocked=[],centers=[];
  for(const [code,docs] of buckets){
    const [x,y]=points[code],offset=tagOffsets[code];
    centers.push([x,y]);
    if(!offset)continue;
    const left=x+offset[0],baseline=y+offset[1],half=docs[0].topic.length*6.4;
    blocked.push([left-half-9,baseline-20,left+half+9,baseline+10]);
  }
  function locate(x,y,angle,mag){
    for(let i=0;i<96;i++){
      const a=angle+i*2.4,r=mag+(i%5)*3;
      const xx=x+Math.cos(a)*r*1.12,yy=y+Math.sin(a)*r*.82;
      if(xx<10||xx>406||yy<10||yy>214)continue;
      if(blocked.some(([l,t,r,b])=>xx>=l&&xx<=r&&yy>=t&&yy<=b))continue;
      if(centers.some(([u,v])=>Math.hypot(xx-u,yy-v)<22))continue;
      if([...coords.values()].some(([u,v])=>Math.hypot(xx-u,yy-v)<15))continue;
      return [xx,yy];
    }
  }
  for(const [code,docs] of buckets){
    const [x,y]=points[code],color=colorFor(code),r=5+Math.min(Math.sqrt(docs.length)*1.15,5);
    const name=docs[0].topic;
    const topicRoute='#graph/topic/'+enc(docs[0].category);
    dots.push(`<a href="${topicRoute}" class="dotHub" aria-label="${h(name)}，${docs.length} 篇"><title>${h(name)} · ${docs.length} 篇</title><circle cx="${x}" cy="${y}" r="${r+6}" fill="${color}" fill-opacity=".13"/><circle cx="${x}" cy="${y}" r="${r}" fill="${color}" stroke="#fff" stroke-width="1.4"/></a>`);
    docs.slice(0,12).forEach((p,i)=>{
      const xy=locate(x,y,(i+.17)*2.4+code.length,23+Math.sqrt(i)*6);
      if(!xy)return;
      const [xx,yy]=xy;
      coords.set(p.id,[xx,yy]);
      const size=2.2+Math.min(3,Math.sqrt(p.figures||1)*.69);
      paths.push(`<path d="M${x} ${y}L${xx} ${yy}" stroke="${color}" stroke-opacity=".42"/>`);
      dots.push(`<a href="#graph/paper/${enc(p.id)}" tabindex="-1" aria-label="${h(p.title)}"><title>${h(p.code)} · ${h(p.title)}</title><circle cx="${xx}" cy="${yy}" r="${size+4}" fill="transparent"/><circle class="satellite" cx="${xx}" cy="${yy}" r="${size}" fill="${color}" stroke="white" stroke-width="1.2"/></a>`);
    });
    if(tagOffsets[code]){
      const [dx,dy]=tagOffsets[code];
      labels.push(`<a href="${topicRoute}" tabindex="-1"><text text-anchor="middle" x="${x+dx}" y="${y+dy}" fill="${color}">${h(name)}</text></a>`);
    }
  }
  const edges=(data.similar||[]).filter(([a,b])=>coords.has(a)&&coords.has(b)).map(([a,b])=>{
    const [x,y]=coords.get(a),[u,v]=coords.get(b);
    return `<path d="M${x} ${y}Q${(x+u)/2} ${(y+v)/2-14} ${u} ${v}"/>`;
  });
  return `<section class="mapPanel"><div class="sectionTop"><h2><a href="#graph">知识图谱</a></h2><a class="jump" href="#graph" title="进入 3D 图谱">进入 3D ${ic('up',15)}</a></div>
    <div class="starMap"><svg viewBox="0 0 416 224" role="group" aria-label="按主题浏览论文，点击节点在 3D 图谱中定位">
    <g stroke="#7d96b3" stroke-width="1" stroke-opacity=".52" fill="none">${edges.join('')}</g>
    <g fill="none">${paths.join('')}</g>${dots.join('')}${labels.join('')}</svg></div>
    <div class="mapFoot"><span><i></i>${buckets.size} 个分组</span><span><i></i>${coords.size<active.length?'预览 '+coords.size+' / ':''}${count(active.length)} 篇文献</span><span><i></i>${data.counts.similar} 对近邻</span></div></section>`;
}
function homeList(){
  const ordered=sorted(active);
  const docs=ordered.filter(p=>(homeView==='all'||homeView==='starred'&&p.starred||p.reading===homeView));
  return `<div class="sectionTop"><h2>${recent(ordered[0])?'最近整理':'文献速览'}</h2><div class="sectionTools">
    ${select('homeView','首页文献范围',[['all','全部文献'],['在读','正在阅读'],['starred','已收藏']],homeView)}
    <a class="jump" href="#books">查看全部 ${ic('right',16)}</a></div></div>
    <div class="rows">${docs.slice(0,7).map(p=>row(p)).join('')||empty(homeView==='在读'?'book':'star',homeView==='在读'?'还没有标为在读的论文':'还没有收藏的论文',homeView==='在读'?'在详情中将阅读状态改为「在读」即可在这里继续阅读。':'点击论文右侧的星标，随时回到这里阅读。',btn('allHome','显示全部文献','books'))}</div>`;
}
function renderHome(){
  const c=data.counts;
  const numbers=[['篇文献',c.papers,'books'],['条原文',c.texts,'ask'],['项图表',c.figures+c.tables,'figures'],['条核对记录',c.claims,'checks']];
  return `<section class="hero">
    <div class="prompt"><div class="heroTitle"><h1>我的文库</h1><span class="seal">本地</span></div>
      <div class="tally">${numbers.map(([name,n,act])=>`<button data-action="stat" data-id="${act}"><strong>${count(n)}</strong>${name}</button>`).join('')}</div>
      ${askForm(true)}<div class="examples"><span>试试</span>${examples()}</div></div>
  </section>
  <div class="frontGrid"><section id="frontList">${homeList()}</section><aside class="frontSide">
    ${mapPreview()}
    <section class="spotlight" aria-label="实刊图表"><div class="sectionTop"><h2><a href="#figures">图表回读</a></h2><span class="spotTools">${iconBtn('platePrev','prev','上一个图表')}${iconBtn('plateNext','next','下一个图表')}</span></div><div id="spotBody"><div class="ghostPlate"></div></div></section>
    </aside></div>`;
}
async function spotlight(move=0){
  if(!$('#spotBody'))return;
  try{
    const items=(await getPlates()).filter(p=>p.thumb).sort((a,b)=>Number(b.key.startsWith('图'))-Number(a.key.startsWith('图'))||b.claims.length-a.claims.length);
    if(!$('#spotBody'))return;
    if(!items.length){$('#spotBody').innerHTML='<a class="link" href="#figures">打开图表目录</a>';return}
    artIndex=(artIndex+move+items.length)%items.length;
    const item=items[artIndex],p=papers.get(item.pid);
    $('#spotBody').innerHTML=`<button data-action="plateDetail" data-id="${item.pid}/${item.key}" class="featuredFigure">
      <span class="figureMini"><img alt="${h(item.title)}" src="${h(item.thumb)}"></span>
      <span class="spotInfo"><span>${h(p.code)} <i>·</i> ${h(item.key)} <i>·</i> 第 ${item.start} 页</span><strong>${h(item.title)}</strong><small>查看原图 ${ic('arrow',13)}</small></span></button>`;
  }catch{if($('#spotBody'))$('#spotBody').innerHTML='<a href="#figures" class="link">打开图表回读</a>'}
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
  const size=archive?data.papers.length-active.length:star?active.filter(favorite).length:active.length;
  const tools=star?btn('export','导出笔记','export','','btn'):archive?'<a class="jump" href="#books">返回文献库 '+ic('right',15)+'</a>':`<a href="#archive" class="jump">${ic('archive',16)}已归档</a><a href="#import" class="jump">${ic('tray',16)}导入任务</a>`;
  return `${titleTop(pages[current],size+' 篇',tools)}<section class="collection panel">
    <div class="filters">${filterBox(f.keyword,'题名、作者、标签或笔记')}
      ${archive?'':select('source','文献来源',[['all','全部来源'],['journal','已核实刊'],['private','个人文库']],f.source)}
      ${archive?'':select('topic','论文主题',[['all','全部主题'],...topics],f.topic)}
      ${select('reading','阅读状态',[['all','阅读状态'],...statuses],f.reading)}
      ${select('order','排序方式',[['default','最近整理'],['name','题名排序'],['year','年份降序'],['code','编号排序']],f.order)}
      ${btn('reset','重置','','','link')}
    </div>
    <div class="sectionTop slim"><span id="total"></span>
      ${archive?'<span class="muted">文献可恢复，原件和阅读笔记保留</span>':viewControls()}</div>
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
  $('#catalog').classList.toggle('tiles',libraryView==='tiles'&&!archive&&!!docs.length);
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
  return `${titleTop('检索问答','',`<span class="engine">${ic('lock',15)}本机检索 · 原文与核对记录</span>`)}<section class="askPanel">
    <div class="askFilters"><span>检索范围</span>${select('scope','检索范围',scope,question.scope)}${select('kind','证据类型',sources,question.kind)}</div>
    ${askForm()}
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
    <div class="links"><button type="button" class="link" data-action="source" data-id="${i}">${ic('page',15)}查看原页</button>${place}${other}${graphLink(r.route,'查看关联')}${btn('focus','只查这篇','search',r.pid,'link')}</div>
  </article>`;
}
function renderResults(){
  const target=$('#results'),r=question.res;
  if(!target)return;
  if(question.searching){target.innerHTML='<div class="busy" role="status">正在本机匹配原文和图表…</div>';return}
  if(!r){
    const suggestions=[
      ['table','图文回读','R23 表8 的收益与代价','定位原表和正文，核对实验条件。'],
      ['note','写法参考','消融实验怎么写？','对读实刊中的行文与结构。'],
      ['proof','核对差异','C24 表文冲突','查看数值冲突和适用边界。']
    ];
    const p=papers.get(question.scope);
    target.innerHTML=`<section class="try"><h2>${p?'从这篇论文开始':'试着这样查'}</h2>
      ${p?`<article class="scoped">${thumb(p)}<div><h3>${h(p.title)}</h3>
      <div class="examples">${['摘要','实验','结论','第 1 页'].map(s=>btn('prompt',s,'',s,'chip')).join('')}</div></div></article>`:
        `<div class="tryGrid">${suggestions.map(([icon,name,q,desc])=>`<button class="promptCard" data-action="example" data-id="${q}"><span>${ic(icon,20)}${name}</span><strong>${q}${ic('up',16)}</strong><small>${desc}</small></button>`).join('')}</div><p class="muted">点击示例将检索全部文献。个人阅读笔记可以在文献库中查找。</p>`}</section>`;return;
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
  target.innerHTML=`<div class="answers"><section class="panel evidence ${caution?'caution':''}"><div class="sectionTop"><h2>${ic(caution?'warn':'proof',21)}${type} ${r.relation?tag(r.relation):''}</h2>
    ${btn('copy','复制答案','copy','','link')}</div><div class="answerText">
    ${r.blocks.map(b=>`<div><h3>${h(b.label)}</h3><p>${h(b.text)} <button title="定位依据" data-action="ref" data-id="${b.ref}">[${b.ref}]</button></p></div>`).join('')}</div>
    <div class="answerMeta"><span>${h(src.code)} · ${h(src.label)}</span><div class="links">${openPage}${back?pdf(src.pid,back,'正文第 '+back+' 页'):''}</div></div></section>
    <section class="panel refs"><div class="sectionTop"><h2>出处与相关材料</h2><span class="muted">${r.mode==='exact'?'编号定位':'混合检索'} · ${r.hits.length} 条</span></div>
    ${r.hits.map(sourceCard).join('')}</section></div><aside class="sourceAside" id="sourceAside"></aside>`;
  updateSource(src.pid,src.page,1);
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
  return `${titleTop('图表回读',(data.counts.figures+data.counts.tables)+' 项',`<a class="jump" href="#graph/claims">${ic('proof',16)}核对记录 ${ic('up',14)}</a>`)}<section class="collection panel">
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
    <div class="plateArt"><button class="thumb" type="button" data-action="plateDetail" data-id="${t.pid}/${t.key}" aria-label="查看${h(t.title)}">${t.thumb?
        `<img loading="lazy" src="${h(t.thumb)}" alt="${h(t.title)}">`:
        `<span class="noCut"><img loading="lazy" src="${pageUrl(p.id,t.start)}" alt="PDF 第 ${t.start} 页"><span>原页预览</span></span>`}
      <span class="magnify">${ic('open',18)}</span></button>
      <a class="paperOrigin" target="_blank" rel="noopener" href="${pdfUrl(t.pid,t.start)}" title="打开 PDF 原始页面">PDF ${ic('arrow',13)}</a></div>
    <div class="plateDesc"><div class="meta">${paperKey(p)}<strong>${h(where)}</strong>${t.claims.map(tag).join('')}</div>
      <button type="button" class="plateName" data-action="plateDetail" data-id="${t.pid}/${t.key}">${h(t.title)}</button>
      <button class="smallPaper" data-id="${t.pid}" data-action="paper">${h(p.title)}</button>
      <div class="links">${btn('example','查证据','ask',query,'link')}${body}${graphLink('item/'+p.id+'/'+t.key,'图谱')}</div></div>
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
  return `${titleTop('导入任务','',`<a class="jump" href="#books">进入文献库 ${ic('right',16)}</a>`)}<section class="panel ingest">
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
  return `<div class="sheetTop"><span>${paperKey(p)} ${h(label(p))}${arch?' · 已归档':''}</span><button class="icon" data-action="close" aria-label="关闭详情" autofocus>${ic('x',21)}</button></div>
    <div class="sheetBody">
      <div class="detailCover">${thumb(p,1,'detailLeaf')}<div><h2 id="paperName">${h(p.title)}</h2><p class="muted">${h(p.author||'作者未录入')} · ${p.pages} 页 · ${p.units} 条记录</p></div></div>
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
$('#frontList').innerHTML=homeList();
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
    <h3>怎么快速翻阅</h3><p>按 Ctrl + K 查找题名、作者、标签或笔记。点论文缩略图打开原页，用左右方向键翻页，按加减键缩放。点击图表可以在图表和所在页之间切换。</p>
    <h3>如何核对答案</h3><p>试试「R23 表8」或「C24」。编号优先精确定位，其余问题用关键词和本地向量排序。点答案中的序号可回到对应的材料，点「查看原页」可放大阅读。图表页码和提及它的正文页码可能不同。</p>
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
function flipBar(s,act){
  const max=papers.get(s.pid).pages,pg=Number(s.page);
  return `<div class="flip"><button type="button" class="icon" aria-label="上一页" data-action="${act}" data-id="-1" ${pg<=1?'disabled':''}>${ic('prev',17)}</button>
    <span>${pg} <i>/</i> ${max}</span><button type="button" class="icon" aria-label="下一页" data-action="${act}" data-id="1" ${pg>=max?'disabled':''}>${ic('next',17)}</button></div>`;
}
function updateSource(pid,page,ref){
  const pane=$('#sourceAside'),p=papers.get(pid);if(!p||!pane)return;
  const n=Math.min(p.pages,Math.max(1,Number(page)||1));
  sidePage={pid,page:n,ref};
  const openBtn=`<button data-action="peek" data-id="${pid}" data-num="${n}" aria-label="放大原页" class="icon">${ic('open',17)}</button>`;
  pane.innerHTML=`<div class="sideCap"><h2>原页预览</h2>${openBtn}</div>
    <div class="sidePaper"><button data-action="peek" data-id="${pid}" data-num="${n}" title="放大原页" aria-label="查看第 ${n} 页">
      <img alt="${h(p.code)} 第 ${n} 页" src="${pageUrl(pid,n,'large')}"></button></div>
    <div class="readerBar">${flipBar(sidePage,'turnAside')}${pdf(pid,n,'打开 PDF')}</div>
    <button class="sourceTitle" data-action="paper" data-id="${pid}">${paperKey(p)}${h(p.title)}</button>`;
  document.querySelectorAll('.refCard').forEach(el=>el.classList.toggle('chosen',el.id==='hit-'+ref));
}
function showSource(i,scroll){
  const ref=question.res?.hits[i];if(!ref)return;
  updateSource(ref.pid,ref.page,i+1);
  if(scroll){
    const el=$('#hit-'+(i+1));el?.focus({preventScroll:true});el?.scrollIntoView({block:'center'});
  }else{
    openReader(ref.pid,ref.page);
  }
}
function openReader(pid,page=1,plate=null){
  const p=papers.get(pid);
  if(!p)return;
  const n=Math.min(p.pages,Math.max(1,Number(page)||1));
  readerState={pid,page:n,plate,zoom:1,picture:!!plate?.thumb};
  const modal=$('#reader');
  modal.innerHTML=`<div class="readerHead"><div>${paperKey(p)}<strong>${h(plate?plate.key+'　'+plate.title:p.title)}</strong></div>
    <div class="readerTools">${pdf(pid,n,'打开 PDF')}${iconBtn('readerClose','x','关闭预览')}</div></div>
    <div id="paperCanvas" tabindex="0"></div><div id="readerControls"></div>`;
  if(!modal.open)modal.showModal();
  paintReader();$('#paperCanvas').focus();
  readerResize.observe($('#paperCanvas'),{box:'border-box'});
}
// Fit the actual sheet, not a viewport-sized image with invisible margins.
// The position at the center of the viewport stays put when zooming.
function fitPaper(){
  const canvas=$('#paperCanvas'),img=canvas?.querySelector('img');
  if(!readerState||!img?.naturalWidth||!canvas.offsetWidth||!canvas.offsetHeight)return;
  const narrow=canvas.offsetWidth<650, detail=readerState.picture;
  const w=canvas.offsetWidth-(narrow?16:44),h=canvas.offsetHeight-(narrow?20:30);
  const fit=Math.min(w/img.naturalWidth,h/img.naturalHeight)*(detail&&!narrow ? 0.88 : 1);
  const x=img.offsetWidth>canvas.clientWidth?(canvas.scrollLeft+canvas.clientWidth/2)/img.offsetWidth:.5;
  const y=img.offsetHeight>canvas.clientHeight?(canvas.scrollTop+canvas.clientHeight/2)/img.offsetHeight:.5;
  img.style.width=Math.max(1,Math.round(img.naturalWidth*fit*readerState.zoom))+'px';
  canvas.scrollTo(img.offsetWidth*x-canvas.clientWidth/2,img.offsetHeight*y-canvas.clientHeight/2);
}
const readerResize=new ResizeObserver(fitPaper);
function paintReader(){
  const s=readerState;if(!s||!$('#reader').open)return;
  const {pid,page:n,plate,zoom,picture}=s;
  const canvas=$('#paperCanvas');
  const img=picture?plate.thumb:pageUrl(pid,n,'large');
  if(canvas.dataset.srcKey!==pid+':'+n+':'+picture){
    canvas.innerHTML=`<img src="${h(img)}" alt="${h(picture?plate.title:'论文第 '+n+' 页')}" class="${picture?'detailImage':''}">`;
    canvas.dataset.srcKey=pid+':'+n+':'+picture;
    canvas.querySelector('img').addEventListener('load',fitPaper,{once:true});
    canvas.scrollTo(0,0);
  }
  $('#reader .readerTools a').href=pdfUrl(pid,n);
  $('#readerControls').innerHTML=`<div class="readerBar">
   <div class="readerKind">${plate?.thumb?btn('readerMode',picture?'查看所在页':'查看图表',picture?'page':'figures','','btn'):`<span class="muted">PDF 原页</span>`}</div>
   ${picture?'':flipBar(s,'turnReader')}
   <div class="zoomBar"><button class="icon" aria-label="缩小" data-action="zoomReader" data-id="-0.25" ${zoom<=1?'disabled':''}>${ic('closeDown',17)}</button><button title="恢复适应窗口" data-action="zoomReader" data-id="0">${Math.round(zoom*100)}%</button><button class="icon" aria-label="放大" data-action="zoomReader" data-id="0.25" ${zoom>=3?'disabled':''}>${ic('closeUp',17)}</button></div></div>`;
}
function turnReader(d){
  const s=readerState;if(!s||s.picture)return;
  const next=s.page+Number(d);
  if(next<1||next>papers.get(s.pid).pages)return;
  s.page=next;s.zoom=1;paintReader();
}
function zoomReader(d){
  if(!readerState)return;
  readerState.zoom=Number(d)===0?1:Math.max(1,Math.min(3,readerState.zoom+Number(d)));
  paintReader();fitPaper();
}
function openQuick(){
  if(sessionEnded||$('#reader').open||$('#sheet').open)return;
  setMenu(false);
  const dialog=$('#palette');
  dialog.innerHTML=`<div class="paletteTop">${ic('search',21)}<input id="instant" type="search" aria-label="查找文献" autocomplete="off" placeholder="输入题名、作者、编号或标签…" maxlength="150"><button type="button" data-action="closeQuick">Esc</button></div>
    <div id="instantRows"></div><div class="paletteFoot">↑ ↓ 选择　 ↵ 打开文献　 <span class="fill"></span>Ctrl + K 快速查找</div>`;
  dialog.showModal();$('#instant').focus();quickFind();
}
function quickFind(){
  const v=$('#instant').value.trim(),terms=v.toLowerCase().split(/\s+/);
  const matches=sorted(active).filter(p=>terms.every(t=>[p.id,p.code,p.title,p.author,p.topic,p.note,...p.tags].join(' ').toLowerCase().includes(t))).slice(0,7);
  $('#instantRows').innerHTML=`<div class="instantLabel">${v?'匹配文献':active.some(recent)?'最近整理':'推荐回读'}</div>
    ${matches.map(p=>`<button class="instantItem" data-action="quickPaper" data-id="${p.id}">${ic('paper',18)}<span>${h(p.title)}<small>${h(p.author||'作者未录入')}　·　${h(p.topic)}</small></span>${paperKey(p)}</button>`).join('')}
    ${v?`<button class="instantItem askInstant" data-action="quickAsk" data-id="${h(v)}">${ic('ask',18)}<span>在全文中检索「${h(v)}」</span>${ic('right',16)}</button>`:''}`;
  quickIndex=0;moveQuick(0);
}
function moveQuick(dir){
  const rows=[...document.querySelectorAll('.instantItem')];if(!rows.length)return;
  quickIndex=(quickIndex+dir+rows.length)%rows.length;
  rows.forEach((r,i)=>r.classList.toggle('marked',i===quickIndex));
  rows[quickIndex].scrollIntoView({block:'nearest'});
}

function setMenu(show){
  if(!$('#sidebar'))return;
  $('#sidebar').classList.toggle('opened',show);$('#mobileShade').hidden=!show;
  $('.menu')?.setAttribute('aria-expanded',String(show));document.body.classList.toggle('menuOpen',show);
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
  const root=$('#page');document.body.dataset.view=current;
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
    }else if(current==='home'){root.innerHTML=warning+renderHome();spotlight()}
    else if(['books','star','archive'].includes(current)){root.innerHTML=warning+catalogPage();renderRows()}
    else if(current==='ask'){root.innerHTML=warning+askPage();renderResults()}
    else if(current==='figures'){
      if(segments[1]==='previews'&&previous!=='figures')plates.show='preview';
      root.innerHTML=warning+figuresPage();$('#gallery').innerHTML='<div class="busy">正在读取图表…</div>';
      await getPlates();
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
    case 'ref':showSource(Number(id)-1,true);break;
    case 'source':showSource(Number(id),false);break;
    case 'turnAside':if(sidePage)updateSource(sidePage.pid,sidePage.page+Number(id),sidePage.ref);break;
    case 'peek':openReader(id,node.dataset.num);break;
    case 'turnReader':turnReader(id);break;
    case 'zoomReader':zoomReader(id);break;
    case 'readerMode':
      readerState.picture=!readerState.picture;readerState.page=Number(readerState.plate.start);
      readerState.zoom=1;paintReader();break;
    case 'readerClose':$('#reader').close();break;
    case 'more':setMore($('#moreMenu').hidden);break;
    case 'quick':openQuick();break;
    case 'closeQuick':$('#palette').close();break;
    case 'quickPaper':$('#palette').close();await openPaper(id);break;
    case 'quickAsk':$('#palette').close();await ask(id,true);break;
    case 'prompt':await ask(id);break;
    case 'view':
      libraryView=id;$('.viewModes').outerHTML=viewControls();renderRows();break;
    case 'allHome':
      homeView='all';$('#frontList').innerHTML=homeList();break;
    case 'platePrev':await spotlight(-1);break;
    case 'plateNext':await spotlight(1);break;
    case 'plateDetail':{
      const t=gallery.find(item=>item.pid+'/'+item.key===id);
      if(t)openReader(t.pid,t.start,t);break;
    }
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
  if(!e.target.closest('[data-action=more]'))setMore(false);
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
  if(e.target.id==='instant'){quickFind();return}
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
  if(key==='homeView'){homeView=e.target.value;$('#frontList').innerHTML=homeList();return}
  if(current==='ask'){
    question[key]=e.target.value;question.query=$('#question').value;clearAnswer();renderResults();
  }else{
    const f=current==='figures'?plates:catalog;f[key]=e.target.value;f.page=1;
    if(current==='figures'){if(gallery.length)renderGallery()}else renderRows();
  }
});
document.addEventListener('keydown',e=>{
  if(e.key==='Escape'){setMenu(false);setMore(false)}
  if($('#reader').open){
    if(['ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();turnReader(e.key==='ArrowRight'?1:-1)}
    else if(e.key==='+'||e.key==='='){e.preventDefault();zoomReader('.25')}
    else if(e.key==='-'){e.preventDefault();zoomReader('-.25')}
    return;
  }
  if(e.target.id==='instant'&&!e.isComposing){
    if(['ArrowUp','ArrowDown'].includes(e.key)){e.preventDefault();moveQuick(e.key==='ArrowDown'?1:-1)}
    if(e.key==='Enter'){e.preventDefault();$('.instantItem.marked')?.click()}return;
  }
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'&&!$('dialog[open]')&&data&&!sessionEnded){
    e.preventDefault();action('quick');
  }
});
for(const modal of [$('#reader'),$('#palette'),$('#info')]){
  modal.addEventListener('click',e=>{
    if(e.target!==modal)return;
    const r=modal.getBoundingClientRect();
    if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)modal.close();
  });
}
$('#reader').addEventListener('close',()=>{readerResize.disconnect();readerState=null;$('#reader').replaceChildren()});
document.addEventListener('error',e=>{
  if(e.target.tagName!=='IMG')return;
  const img=e.target;
  if(img.closest('.leaf')){img.hidden=true;return}
  if(img.closest('#paperCanvas,.sidePaper,.noCut')){
    const msg=document.createElement('span');msg.className='muted';msg.textContent='预览不可用，请打开 PDF 查看原件。';img.replaceWith(msg);
  }
},true);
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
  if($('#reader').open)$('#reader').close();
  if($('#palette').open)$('#palette').close();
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
