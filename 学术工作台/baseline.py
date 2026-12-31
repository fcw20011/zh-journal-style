"""Read-only adapter for the verified research corpus and its offline graph."""
from contextlib import closing
import copy
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import unquote
import numpy as np

DATA_MARK='<script type="application/json" id="journaldata">'


def check(ok, why):
    if not ok:
        raise RuntimeError(why)


def digest(file):
    with file.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def safe_file(path, root):
    item=path.resolve(strict=True)
    check(item.is_relative_to(root.resolve()) and item.is_file(),"文件路径不属于指定资料目录")
    return item


def json_safe(obj):
    return (json.dumps(obj,ensure_ascii=False,allow_nan=False,separators=(",",":"))
            .replace("<",r"\u003c").replace(">",r"\u003e").replace("&",r"\u0026")
            .replace("\u2028",r"\u2028").replace("\u2029",r"\u2029"))


def normalize(v):
    norm=np.linalg.norm(v)
    check(np.isfinite(norm) and norm>1e-8,"论文内容向量异常")
    return v/norm


def short(pid):
    return pid[:(7 if pid.startswith("U") else 5)].upper() if len(pid)>7 else pid


class Baseline:
    def __init__(self,root):
        from vectors import DIMS,SCHEMA
        from collection import ACTIVE
        self.root=root
        data=root/"写作库数据"
        folder=data/"知识图谱"
        html=safe_file(folder/"index.html",folder)
        raw=html.read_text("utf8")
        head,sep,rest=raw.partition(DATA_MARK)
        check(sep and "journal-graph-snapshot" in head and 'data-dimension="3"' in head,
              "未找到相容的 3D 图谱，请先运行知识图谱目录里的 rebuild.cmd")
        serialized,sep,tail=rest.partition("</script>")
        check(sep and "new THREE.PerspectiveCamera" in tail,"图谱模板不完整")
        self.template=(head+DATA_MARK,"</script>"+tail)
        corpus=json.loads(serialized)
        self.P,self.R,self.C=corpus["papers"],corpus["records"],corpus["claims"]
        self.groups=corpus["topics"]
        self.meta=corpus["meta"]
        self.vector={};self.intent={};self.paths={};self.protected=set();self.existing={}
        self.thumbs={};self.hashes={};self.files={}
        def watch(p):
            self.files[p]=self.stamp(p)
        watch(html)
        for k,dirname in (("v4","增强"),("v5","关联")):
            mark=data/dirname/"current"
            check(mark.read_text("utf-8-sig").strip()==self.meta[k],
                  "关联批次已更新，请先刷新原知识图谱并重启")
            watch(mark)
        db=safe_file(data/"文献索引.sqlite",data);watch(db)
        with closing(sqlite3.connect(db.as_uri()+"?mode=ro",uri=True)) as con:
            con.execute("PRAGMA query_only=ON")
            con.execute("BEGIN")
            encoder,version=con.execute("SELECT encoder,active FROM state").fetchone()
            check(encoder==SCHEMA and version==self.meta["version"],"主库版本与图谱不相符，请检查原库并重新生成图谱")
            self.protected={r[0] for r in con.execute("SELECT digest FROM protected")}
            self.protected.update(r[0] for r in con.execute("SELECT digest FROM documents"))
            docs={i:(d,p) for i,d,p in con.execute(
                "SELECT d.id,d.digest,d.path FROM documents d JOIN members m ON m.paper=d.id "
                "WHERE m.version=? AND d.category=? AND d.journal=?", (version,"研究型","信息安全学报"))}
            check(docs.keys()==self.P.keys(),"实刊清单与图谱不符，请重建图谱")
            for pid,p in self.P.items():
                check(re.fullmatch(r"[A-Za-z0-9_-]+",pid),"论文编号无效")
                sha,rel=docs[pid]
                file=safe_file(root/rel,root)
                check(file.suffix.lower()=='.pdf' and file==(folder/unquote(p["pdf"])).resolve()
                      and digest(file)==sha,"实刊原件核验不通过 "+pid)
                self.paths[pid]=file;self.hashes[pid]=sha;self.existing[sha]=pid
                watch(file)
                p["pdf"]="/pdf/"+pid
                for entry in p["targets"].values():
                    for part in entry.get("previews",[]):
                        u=part[1]
                        if u.startswith("data:image/"):
                            continue
                        pic=safe_file(folder/unquote(u),data/"增强"/self.meta["v4"])
                        check(pic.suffix.lower() in (".png",".jpg",".jpeg",".webp"),"图表缩略图格式异常")
                        key=hashlib.sha256(u.encode()).hexdigest()[:22]
                        part[1]="/image/"+key
                        self.thumbs[key]=pic
            sql=("SELECT u.uid,u.paper,u.data,e.value,t.value "+ACTIVE+
                 " JOIN embeddings e ON e.id=u.content_id JOIN embeddings t ON t.id=u.intent_id")
            for uid,pid,payload,body,logic in con.execute(sql):
                if uid not in self.R:
                    continue
                record=self.R[uid];original=json.loads(payload)
                check(record["paper"]==pid and pid in docs and
                      all(record.get(k)==original.get(k) for k in ("text","kind","first","last","section")),
                      "原文条目与快照不符 "+uid)
                self.vector[uid]=np.frombuffer(body,dtype="<f4")
                if record["kind"]!="原文":
                    self.intent[uid]=np.frombuffer(logic,dtype="<f4")
        check(self.vector.keys()==self.R.keys(),"部分原文向量缺失")
        a=np.stack([*self.vector.values(),*self.intent.values()])
        check(a.shape[1]==DIMS and np.allclose(np.linalg.norm(a,axis=1),1,atol=1e-4),"本地向量维度或长度异常")
        check({u for p in self.P.values() for u in p["units"]}==self.R.keys(),"图谱分段不完整")
        self.meta["gallery"]="/#figures/previews"
        self.meta["catalog"]="/#figures"
        self.meta["encoder"]="本地 BGE · bge-base-zh-v1.5"
        self.topics={g["code"]:g["name"] for g in self.groups}
        self.topics["personal"]="个人文库"

    @staticmethod
    def stamp(p):
        info=p.stat()
        return info.st_size,info.st_mtime_ns

    def changed(self):
        try:
            return any(self.stamp(p)!=sig for p,sig in self.files.items())
        except OSError:
            return True

    def figures(self):
        items=[]
        for pid,p in self.P.items():
            for k,t in p["targets"].items():
                items.append(dict(pid=pid,key=k,title=t.get("caption") or t.get("topic") or k,
                    start=t["first"],end=t["last"],claims=t["claims"],mentions=len(t["mentions"]),
                    pages=list(dict.fromkeys(u["page"] for u in t["mentions"])),
                    thumb=(t.get("previews") or [[0,""]])[0][1],shape=t.get("shape",""),
                    topic=t.get("topic",""),question=t.get("question","")))
        return items


def combined_graph(base, additions):
    """Use comparable normalized BGE means for all research and personal PDFs."""
    papers={k:dict(v) for k,v in base.P.items()}
    records=dict(base.R);vec=dict(base.vector)
    meta=copy.deepcopy(base.meta);groups=copy.deepcopy(base.groups)
    if additions:
        groups.append(dict(code="personal",name="个人文库",color="#61ccd6",members=[]))
    for p,rs,vs in additions:
        pid=p["id"]
        papers[pid]=dict(title=p["title"],author=p["author"] or "作者未录入",
            short=p["title"][:10],topic="personal",pages=p["pages"],pdf="/pdf/"+pid,
            targets={},claims=[],parents={},units=list(rs))
        groups[-1]["members"].append(pid)
        records.update(rs);vec.update(vs)
    centers={}
    for key,p in papers.items():
        vv=[vec[u] for u in p["units"] if records[u]["kind"]=="原文"]
        if vv:
            centers[key]=normalize(np.mean(vv,axis=0,dtype=np.float64))
        p["neighbours"]=[]
    ids=list(centers)
    if ids:
        x=np.stack(list(centers.values()))
        sims=x@x.T
        for i,pid in enumerate(ids):
            ranked=sorted((j for j in range(len(ids)) if j!=i),key=lambda j:(-sims[i,j],ids[j]))
            papers[pid]["neighbours"]=[[ids[j],round(float(sims[i,j]),5)] for j in ranked[:3]]
    pairs=[[pid,other,s] for pid,p in papers.items() for other,s in p["neighbours"]
           if pid<other and pid in {n for n,_ in papers[other]["neighbours"]}]
    tally=meta["counts"]
    tally.update(papers=len(papers),similar=len(pairs),pages=sum(p["pages"] for p in papers.values()),
                 texts=sum(r["kind"]=="原文" for r in records.values()))
    return dict(meta=meta,topics=groups,papers=papers,records=records,claims=base.C,similar=pairs),vec


def graph_document(base,graph,mini=False):
    head,tail=base.template
    # Apply the reading-room theme only to the served copy of the verified snapshot.
    head=head.replace("信息安全学报 · 研究型论文","个人文库 · 已核实刊")
    tail=(tail.replace("研究型论文","在库论文").replace("研究论文","在库论文")
          .replace("学习集 · ","文库 · ").replace("题名归类","主题分组")
          .replace("标题分组是导航建议。","个人文库独立分组，实刊按主题导航。")
          .replace("论文库更新后运行同目录 rebuild.cmd，再刷新此页。","实刊快照更新后请重启工作台。个人资料在重新进入图谱时更新。")
          .replace("id.slice(0,5).toUpperCase()","id.slice(0,id.startsWith('U')?7:5).toUpperCase()"))
    if not mini:
        head=head.replace('data-theme="night" data-bs-theme="dark"','data-theme="day" data-bs-theme="light"')
        head=head.replace('切换至浅色','切换至深色').replace('data-icon="sun"','data-icon="moon"')
        head=head.replace('搜索论文、图表、主张或原文，如 R23 表8','搜索图谱中的论文、图表或原文')
        rail=re.search(r'<nav id="rail"[^>]*>.*?</nav>',head,re.S)
        if rail and '<div class="searchbar input-icon"' in head:
            head=head[:rail.start()]+head[rail.end():]
            head=head.replace('<div class="searchbar input-icon"',rail[0]+'\n<div class="searchbar input-icon"',1)
        css=(Path(__file__).parent/'graph.css').read_text('utf8')
        head=head.replace('</head>','<style>'+css+'</style><script>if(window.parent!==window)document.documentElement.classList.add("inside")</script></head>',1)
        daylight={"speech":"#4071a2","network":"#42877e","model":"#7077b1","privacy":"#9168a6",
                  "social":"#b96751","chain":"#ae7930","crypto":"#708656","system":"#457e96",
                  "personal":"#a65047","others":"#697581"}
        tail=re.sub(r"const daycolors=\{[^{}]*\};","const daycolors="+json_safe(daylight)+";",tail,count=1)
        tail=(tail.replace(".42+.71*d+.38*rim+.16*max(n.z,0.)",".66+.39*d+.16*rim+.07*max(n.z,0.)")
              .replace(".67*spec+.29*rim+.08*pow(d,4.)",".23*spec+.14*rim+.05*pow(d,4.)")
              .replace("n.strong?9.4:6.4","n.strong?6.1:3.8")
              .replace("if(!labels&&!strong)continue;",
                       "if(!strong&&(!labels||(all&&ww<460&&cam.k<1.15&&Object.keys(limits).length>=3)))continue;",1))
    if mini:
        extra="""<style>
        html,body,main,#map,#stage{height:100%!important;min-height:0!important;width:100%!important;
          border:0!important;margin:0!important;display:block!important;overflow:hidden!important}
        #top,#rail,.mapTop,#inspector,#legend,#zoomtools,#orbitTools,#hovercard{display:none!important}
        :root{color-scheme:light!important}
        #map.spatial,html,body{background:transparent!important}
        .caption,.edge-label{display:none!important}
        #nodes .vertex>g{opacity:.72!important}
        </style>"""
        head=head.replace("</head>",extra+"</head>",1)
    return (head+json_safe(graph)+tail).encode("utf8")
