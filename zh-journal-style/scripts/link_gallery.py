"""An offline, read-only finding aid. Relative links keep snapshots relocatable."""
from pathlib import PurePosixPath
from urllib.parse import quote
import json


def _url(name):
    path = PurePosixPath(name.replace("\\", "/"))
    if path.is_absolute() or ".." in path.parts or ":" in name or not path.name:
        raise ValueError("图表目录只接受本库内的相对路径")
    return quote(str(path), safe="/")


def entries(doc, graph, plates):
    p = doc["id"]
    for name, t in graph["targets"].items():
        anchors = [a for a in t["anchors"] if a["role"] == "正文提及"]
        body = sorted({a["page"] for a in anchors})
        mention = t.get("mention")
        if mention in body:
            body.remove(mention)
            body.insert(0, mention)
        yield {
            "id": p, "name": name, "paper": doc["file"].removesuffix(".pdf"),
            "title": t.get("caption") or t.get("topic") or name,
            "kind": t.get("topic") or t.get("shape") or name[0],
            "query": t.get("question", ""), "marks": t.get("observed", ""),
            "pdf": "../../../" + _url(doc["path"]),
            "pages": list(range(t["first"], t["last"] + 1)), "body": body,
            "other": mention is not None and mention != t["first"],
            "note": t.get("note"), "checks": t["claims"],
            "images": plates.get((p, name), []),
        }


def previews(pack, key):
    return {
        (p["paper"], "图" + str(p["number"])): [
            "../../" + quote("增强") + "/" + key + "/" + _url(part["path"])
            for part in p["parts"]
        ]
        for p in (pack or {}).get("plates", [])
    }


def render(rows, claims):
    evidence = {v["id"]: {k: v[k] for k in (
        "question", "relation", "condition", "part", "observed", "limit", "advice"
    )} for v in claims}
    rows.sort(key=lambda r: (not bool(r["images"] and r["checks"]), not bool(r["checks"]),
                             not bool(r["note"]), r["id"], r["name"][0], int(r["name"][1:])))
    data = json.dumps({"records": rows, "evidence": evidence}, ensure_ascii=False, separators=(",", ":"))
    # All strings are inserted via textContent. Prevent script end tags in any metadata.
    return PAGE.replace("__DATA__", data.replace("<", "\\u003c")).encode("utf-8")


PAGE = r"""<!doctype html>
<html lang="zh-CN">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src 'self' file:; base-uri 'none'; form-action 'none'">
<title>实刊图表回读 · 个人期刊写作库</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f3f5f2;color:#183332;font:15px/1.65 "Microsoft YaHei",system-ui,sans-serif}
main{width:min(1270px,95%);margin:auto}header,.row{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
header{padding:29px 0 19px;border-bottom:1px solid #cbd8d2}h1,h2,h3,p{margin:0}h1{font:700 29px/1.4 "Songti SC",SimSun,serif;letter-spacing:.04em}
sup{font:600 11px/1 system-ui;color:#167063;letter-spacing:.07em}h2{font-size:22px;line-height:1.45}h3{font-size:16px;margin:2px 0 6px}
small,.sub{font-size:13px;color:#516762}@media(max-width:430px){#scope{font-size:12px;letter-spacing:-.03em}}.id{font:600 12px/1.6 Consolas,monospace;color:#0c7664}
input,button,a{font:inherit;border-radius:7px}button,a{cursor:pointer;background:none;color:inherit;text-align:left;border:0}
button:focus-visible,a:focus-visible,input:focus{outline:3px solid #77bcaf;outline-offset:2px}
input{width:min(400px,100%);padding:10px 14px;border:1px solid #cbd8d2;background:white;color:#173433}
#filters{display:flex;flex-wrap:wrap;gap:6px}#filters button{padding:7px 12px;font-size:14px}
#filters button[aria-pressed=true]{background:#155849;color:white}#filters button:hover:not([aria-pressed=true]){background:#e4ebe8}
nav{padding:17px 0}section{display:grid;grid-template-columns:minmax(275px,32%) 1fr;gap:18px;align-items:start}
#list,article{border:1px solid #d7e0db;border-radius:12px;background:#fff}
#list{max-height:calc(100vh - 225px);overflow:auto;min-height:170px;scrollbar-width:thin;position:sticky;top:15px}
#list button{padding:14px 16px 14px 17px;display:block;width:100%;border-radius:0;border-bottom:1px solid #e5ebe8}
#list button:hover{background:#f2f7f5}#list button[aria-pressed=true]{background:#e3f1ea;box-shadow:inset 4px 0 #137960}
.label{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;font-weight:600;font-size:14px;margin:3px 0}
article{padding:clamp(16px,2.6vw,35px);overflow-wrap:anywhere}#item>p{margin:7px 0}#item h2{margin-top:7px}
#item img{display:block;margin:14px auto;max-height:370px;width:100%;object-fit:contain}
.links{display:flex;align-items:center;flex-wrap:wrap;gap:7px;margin:15px 0 13px}
a{padding:7px 11px;background:#edf3f0;color:#175b4d;text-decoration:none;font-size:14px}
a:first-child{color:white;background:#146152}a:hover{text-decoration:underline}
.card{padding:16px 20px;border-left:3px solid #168570;background:#f1f7f4;border-radius:0 9px 9px 0;margin:14px 0}
.card.warn{border-color:#b25a1b;background:#fff5e9;color:#66370f}.card p{margin:6px 0 0}
b{font-weight:600;margin-right:11px}.notice{padding:24px;color:#5e706a}
code{padding:3px 6px;background:#edf1ef;user-select:all;overflow-wrap:anywhere;font-size:13px}footer{padding:17px 0 26px;font-size:12px;color:#536b65}
@media(max-width:720px){main{width:93%}header{padding:16px 0}h1{font-size:25px}nav{padding:12px 0}section{grid-template-columns:1fr;gap:12px}#list{max-height:215px;position:static}#list button{padding:9px 13px}#filters button{padding:6px 8px;font-size:13px}input{width:100%}h2{font-size:19px}.card{padding:12px}}
</style>
<main>
<header><div><h1>实刊图表回读 <sup>V5</sup></h1><div class="sub" id="scope"></div></div>
<input type="search" id="q" aria-label="搜索实刊" placeholder="搜图题、论文编号、核对编号或写作问题"></header>
<nav class="row"><div id="filters"></div><small id="count" aria-live="polite"></small></nav>
<section><div id="list" aria-label="匹配的图表"></div><article id="item" aria-label="图表与实刊原页"></article></section>
<footer>本地批次快照　·　页码采用 PDF 顺序。正文候选仅供定位，冲突与限制均不可作为支持。换稿后用 links --verify 复核当前批次。</footer>
<noscript>请在允许本地脚本的浏览器中打开，或使用 journal.py trace 回读。</noscript>
</main>
<script id="data" type="application/json">__DATA__</script>
<script>
"use strict";
const el=id=>document.getElementById(id), {records,evidence}=JSON.parse(el('data').textContent);
const add=(parent,tag,text,cl='')=>{const e=document.createElement(tag);e.textContent=text;e.className=cl;parent.append(e);return e};
const stat=test=>records.filter(test).length, bad=r=>r.checks.some(k=>evidence[k].relation!=='支持');
const menus=[['全部',()=>true],['精读',r=>r.note],['对读异页',r=>r.other],['有核对记录',r=>r.checks.length],
 ['限制与冲突',bad],['表格',r=>r.name.startsWith('表')],['正文待核',r=>!r.body.length]];
el('scope').textContent=[new Set(records.map(r=>r.id)).size+' 篇研究论文',stat(r=>r.name.startsWith('图'))+' 幅图',
 stat(r=>r.name.startsWith('表'))+' 张表',Object.keys(evidence).length+' 条核对记录'].join('　/　');
let mode=0;
const fields=records.map(r=>[r.id,r.name,r.paper,r.title,r.kind,r.marks,r.query,...r.checks.flatMap(k=>[k,...Object.values(evidence[k])])].join(' ').toLowerCase());
function pick(r,button){
 document.querySelectorAll('#list button[aria-pressed=true]').forEach(b=>b.setAttribute('aria-pressed','false'));
 button.setAttribute('aria-pressed','true');
 const area=el('item');area.replaceChildren();
 add(area,'div',r.id+'  /  '+r.name+'  ·  '+r.kind,'id');
 add(area,'h2',r.title);add(area,'p',r.paper,'sub');
 const bar=add(area,'div','','links');
 const pageLink=(page,label)=>{const a=add(bar,'a',label+'  '+page+' ↗');a.href=r.pdf+'#page='+page;a.target='_blank';a.rel='noopener'};
 r.pages.forEach(n=>pageLink(n,r.name[0]+'页'));
 r.body.forEach((n,i)=>pageLink(n,r.note&&i===0?'登记正文页':'正文候选页'));
 if(!r.body.length)add(bar,'small','正文未可靠定位，请回看图表页。');
 r.images.forEach((p,i)=>{const img=add(area,'img','');img.alt=r.name+' 原图预览 '+(i+1);img.src=p});
 if(r.marks)add(area,'p',r.marks);
 if(!r.checks.length&&r.query)add(area,'p',r.query,'sub');
 for(const k of r.checks){
  const c=evidence[k], card=add(area,'div','',c.relation==='支持'?'card':'card warn');
  add(card,'small',k+'  /  '+c.relation+(c.relation==='支持'?'':' · 不可作为结果依据'));
  add(card,'h3',c.question);
  for(const [title,key] of [['条件','condition'],['位置','part'],['观察','observed'],['限制','limit'],['写法','advice']]){
   const row=add(card,'p','');add(row,'b',title);row.append(c[key]);
  }
 }
 if(!r.checks.length)add(area,'p','本项用于查阅画法或正文位置，尚无已核判断。','sub');
 add(area,'code','trace '+r.id+' --target '+r.name);
}
function refresh(){
 const words=el('q').value.trim().toLowerCase().split(/\s+/);
 const list=el('list');list.replaceChildren();list.scrollTop=0;
 let n=0;
 records.forEach((r,i)=>{
  const match=w=>{
   if(/^c\d{2,}$/.test(w))return r.checks.includes(w.toUpperCase());
   if(/^(?:r\d+|p[0-9a-f]{16})$/.test(w))return r.id.toLowerCase()===w;
   if(/^[图表]\d+$/.test(w))return r.name===w;
   return fields[i].includes(w);
  };
  if(!menus[mode][1](r)||!words.every(match))return;
  n++;
  const b=add(list,'button','');b.setAttribute('aria-pressed','false');
  add(b,'span',r.id+' · '+r.name,'id'); add(b,'div',r.title,'label');
  add(b,'small',r.kind+'  ·  '+r.pages.join('–')+' 页'+(bad(r)?'　需辨别':r.other?'　正文异页':''));
  b.onclick=()=>pick(r,b);if(n===1)pick(r,b)
 });
 el('count').textContent='匹配 '+n+' 项';
 if(!n){add(list,'p','没有匹配项','notice');el('item').textContent='试试更短的图名或清空检索条件。'}
 [...el('filters').children].forEach((b,i)=>b.setAttribute('aria-pressed',i===mode?'true':'false'));
}
menus.forEach(([name,test],i)=>{const b=add(el('filters'),'button',name+' '+stat(test));b.onclick=()=>{mode=i;refresh()}});
el('q').oninput=refresh;refresh();
</script></html>"""
