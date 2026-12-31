"""Local-only personal shelf. Immutable snapshots for readers and one PDF queue."""
from contextlib import contextmanager
import datetime as dt
import gzip
import hashlib
import json
import os
from pathlib import Path
import queue
import re
import sqlite3
import subprocess
import sys
import threading
import uuid
import unicodedata
import numpy as np

from baseline import Baseline, combined_graph, digest, graph_document, safe_file, short, check
from vectors import SCHEMA, DIMS, Encoder
from finder import Finder

HERE=Path(__file__).resolve().parent
MAX_FILE=48*1024*1024
MAX_QUEUE=24
ACTIVE=("queued","parse","vector")
DEFAULT_META={"reading":"待阅读","starred":False,"archived":False,"tags":[],"note":"","year":"","title":"","author":""}


def now():
    return dt.datetime.now().isoformat(timespec="seconds")


def field(s,size):
    if not isinstance(s,str) or len(s)>size or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff]",s):
        raise ValueError(f"请填写不超过 {size} 字的有效文字")
    return s.strip()


def validate_meta(delta,personal):
    if not isinstance(delta,dict) or not delta or set(delta)-DEFAULT_META.keys():
        raise ValueError("未识别的文献信息")
    plan={}
    for k,v in delta.items():
        if k in ("title","author","archived") and not personal:
            raise ValueError("实刊原始著录受保护")
        if k in ("archived","starred"):
            if type(v) is not bool:
                raise ValueError("无效状态")
        elif k=="reading":
            if v not in ("待阅读","在读","已读"):
                raise ValueError("阅读状态无效")
        elif k=="tags":
            if not isinstance(v,list) or len(v)>12:
                raise ValueError("最多可设置 12 个标签")
            v=list(dict.fromkeys(x for x in (field(item,22) for item in v) if x))
        elif k=="year":
            if not isinstance(v,str) or (v and not re.fullmatch(r"[12]\d{3}",v)):
                raise ValueError("年份应为空或四位数")
        else:
            v=field(v,{"title":180,"author":90,"note":8000}[k])
            if k=="title" and not v:
                raise ValueError("题名不能为空")
        plan[k]=v
    return plan


class Model:
    def __init__(self,root):
        self.root=root;self.lock=threading.Lock();self.impl=None
    def encode(self,texts,query=False):
        with self.lock:
            if self.impl is None:
                self.impl=Encoder(self.root)
            return self.impl.query(texts[0])[0] if query else self.impl.encode(texts)


class Snapshot:
    def __init__(self,base,extra):
        self.graph,vec=combined_graph(base,extra)
        self.finder=Finder(self.graph,vec,base.intent)
        self.cache={}
        self.lock=threading.Lock()
    def page(self,base,mini,compressed):
        with self.lock:
            key=(mini,compressed)
            if key not in self.cache:
                doc=graph_document(base,self.graph,mini)
                self.cache[key]=gzip.compress(doc,compresslevel=5,mtime=0) if compressed else doc
            return self.cache[key]


class Shelf:
    def __init__(self,root,folder):
        self.base=Baseline(root)
        self.model=Model(root)
        self.folder=folder.resolve()
        self.folder.mkdir(parents=True,exist_ok=True)
        self.database=self.folder/"personal.sqlite"
        self.pdfs=self.folder/"pdf"
        self.inbox=self.folder/"inbox"
        for d in (self.pdfs,self.inbox):
            d.mkdir(exist_ok=True)
            check(d.resolve().parent==self.folder,"个人目录路径异常")
        check(not self.database.is_symlink(),"个人数据库不能是符号链接")
        ignore=self.folder/".gitignore"
        if not ignore.exists():
            with ignore.open("x",encoding="utf8") as f:
                f.write("*\n!.gitignore\n")
        self.tasks=queue.Queue()
        self.pending_lock=threading.Lock()
        self.mutation=threading.RLock()
        self.stopping=threading.Event()
        with self.connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY,v TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS papers(pid TEXT PRIMARY KEY, sha TEXT UNIQUE NOT NULL, filename TEXT,
                    title TEXT NOT NULL, author TEXT NOT NULL, pages INTEGER, blanks TEXT, created TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS parts(pid TEXT, idx INTEGER,page INTEGER, section TEXT,
                    body TEXT,embedding BLOB NOT NULL,PRIMARY KEY(pid,idx),FOREIGN KEY(pid) REFERENCES papers(pid));
                CREATE TABLE IF NOT EXISTS preferences(pid TEXT PRIMARY KEY,meta TEXT,rev INTEGER,updated TEXT);
                CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,name TEXT,sha TEXT,status TEXT,progress INTEGER,
                    pid TEXT,info TEXT,created TEXT,updated TEXT);
                CREATE INDEX IF NOT EXISTS jobs_digest ON jobs(sha,status);
                CREATE INDEX IF NOT EXISTS jobs_status ON jobs(status);
            """)
            db.execute("INSERT OR IGNORE INTO settings VALUES('schema',?)",("desk-1/"+SCHEMA,))
            check(db.execute("SELECT v FROM settings WHERE k='schema'").fetchone()[0]=="desk-1/"+SCHEMA,
                  "个人文库的结构或模型版本不一致，请先备份并迁移")
            for row in db.execute("SELECT id,sha FROM jobs WHERE status IN ('queued','parse','vector') ORDER BY rowid").fetchall():
                done=db.execute("SELECT pid FROM papers WHERE sha=?",(row["sha"],)).fetchone()
                if done:
                    db.execute("UPDATE jobs SET status='done',progress=100,pid=?,info='原件与索引已恢复',updated=? WHERE id=?",
                               (done["pid"],now(),row["id"]))
                elif self.pending(row["id"]).is_file():
                    db.execute("UPDATE jobs SET status='queued',progress=0,info='重新排队' WHERE id=?",(row["id"],))
                    self.tasks.put(row["id"])
                else:
                    db.execute("UPDATE jobs SET status='failed',info='任务中断，请重新导入' WHERE id=?",(row["id"],))
        # A completed transaction may have been interrupted just before unlinking the staging file.
        with self.connection() as db:
            for row in db.execute("SELECT id,sha FROM jobs WHERE status IN ('done','failed')"):
                path=self.pending(row["id"])
                if path.is_file() and not path.is_symlink() and digest(path)==row["sha"]:
                    path.unlink(missing_ok=True)
        self._data=None
        self.rebuild()
        self.worker=threading.Thread(target=self.work,name="paper-import",daemon=True)
        self.worker.start()

    @contextmanager
    def connection(self):
        conn=sqlite3.connect(self.database,timeout=15.0)
        conn.row_factory=sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def pending(self,job):
        check(bool(re.fullmatch("[0-9a-f]{32}",job)),"任务编号异常")
        return self.inbox/(job+".part")

    def rebuild(self,full=True,overrides=None):
        with self.mutation,self.connection() as db:
            pref={r["pid"]:(json.loads(r["meta"]),r["rev"],r["updated"])
                  for r in db.execute("SELECT * FROM preferences")}
            if overrides:
                pref.update(overrides)
            def info(pid,title,author,extra):
                defaults,rev,date=pref.get(pid,({},0,""))
                row={**DEFAULT_META,**defaults}
                row.update(id=pid,code=short(pid),updated=date,rev=rev)
                row.update(extra)
                row["title"]=row["title"] or title
                row["author"]=row["author"] if "author" in defaults else author
                return row
            rows={};paths=dict(self.base.paths)
            for pid,p in self.base.P.items():
                t=self.base.topics[p["topic"]]
                rows[pid]=info(pid,p["title"],p["author"],dict(
                    source="journal",topic=t,category=p["topic"],pages=p["pages"],figures=len(p["targets"]),
                    claims=len(p["claims"]),created="",blanks=[],units=len(p["units"]),short=p["short"]))
            extra=[]
            for p in db.execute("SELECT * FROM papers ORDER BY created DESC,rowid DESC"):
                pid=p["pid"]
                check(pid=="U"+p["sha"][:16] and re.fullmatch("[0-9a-f]{64}",p["sha"]),"个人论文编号异常")
                file=safe_file(self.pdfs/(p["sha"]+".pdf"),self.pdfs)
                if full:
                    check(digest(file)==p["sha"],"个人原件与索引不符 "+pid)
                paths[pid]=file
                n=db.execute("SELECT count(*) FROM parts WHERE pid=?",(pid,)).fetchone()[0]
                row=info(pid,p["title"],p["author"],dict(source="private",topic="个人文库",category="personal",
                    pages=p["pages"],short=short(pid),created=p["created"],blanks=json.loads(p["blanks"]),
                    units=n,figures=0,claims=0))
                rows[pid]=row
                if not full or row["archived"]:
                    continue
                records={};vectors={}
                for part in db.execute("SELECT * FROM parts WHERE pid=? ORDER BY idx",(pid,)):
                    uid=pid+"-"+str(part["idx"]).zfill(4)
                    page=part["page"]
                    records[uid]=dict(paper=pid,section=part["section"],first=page,last=page,
                        loc="第 "+str(page)+" 页",kind="原文",text=part["body"])
                    vector=np.frombuffer(part["embedding"],dtype="<f4")
                    check(vector.shape==(DIMS,) and abs(np.linalg.norm(vector)-1)<1.e-4,"个人向量异常")
                    vectors[uid]=vector
                check(records,"个人论文缺少原文")
                extra.append((row,records,vectors))
            snap=Snapshot(self.base,extra) if full else self._data[0]
            if overrides:
                return (snap,rows,paths)
            self._data=(snap,rows,paths)

    def state(self):
        snap,rows,_=self._data
        counts=snap.graph["meta"]["counts"]
        return dict(papers=list(rows.values()),counts=counts,similar=snap.graph["similar"],baseline=self.base.meta["version"],
                    date=self.base.meta["date"],sources=len(self.base.P),stale=self.base.changed(),
                    model="BGE-base-zh-v1.5",dims=DIMS,limit=MAX_FILE//(1024*1024))

    def detail(self,pid):
        snap,rows,_=self._data
        if pid not in rows:
            raise KeyError(pid)
        p=snap.graph["papers"].get(pid,{})
        source=snap.graph["records"]
        ids=[uid for uid in p.get("units",[]) if source[uid]["kind"]=="原文"]
        first=next((uid for uid in ids if source[uid]["section"]=="摘要"),ids[0] if ids else None)
        return dict(paper=rows[pid],near=p.get("neighbours",[]),claims=[{"id":c,**self.base.C[c]} for c in p.get("claims",[])],
                    excerpt=source[first] if first else None,
                    parts=list(dict.fromkeys(source[uid]["section"] for uid in ids)))

    def edit(self,pid,patch,expected):
        with self.mutation:
            row=self._data[1].get(pid)
            if not row:
                raise KeyError(pid)
            delta=validate_meta(patch,row["source"]=="private")
            if type(expected) is not int or expected!=row["rev"]:
                raise RevisionError("这篇文献已在另一处更新，请刷新后重新编辑")
            with self.connection() as db:
                old=db.execute("SELECT meta FROM preferences WHERE pid=?",(pid,)).fetchone()
                values=json.loads(old[0]) if old else {}
                values.update(delta)
                stamp=now()
                changed=any(k in delta and row[k]!=delta[k] for k in ("title","author","archived"))
                updated=self.rebuild(changed,{pid:(values,expected+1,stamp)})
                db.execute("INSERT OR REPLACE INTO preferences VALUES(?,?,?,?)",
                           (pid,json.dumps(values,ensure_ascii=False),expected+1,stamp))
            self._data=updated
            return self._data[1][pid]

    def get_pdf(self,pid):
        _,items,paths=self._data
        if pid not in items:
            raise KeyError(pid)
        path=paths[pid]
        root=self.base.root if pid in self.base.P else self.pdfs
        if path!=safe_file(path,root):
            raise ValueError("资料路径发生变化")
        if pid in self.base.P and self.base.stamp(path)!=self.base.files[path]:
            raise ValueError("原件发生变化，请先核验并重启工作台")
        if pid not in self.base.P and digest(path)!=path.stem:
            raise ValueError("个人原件发生变化，请先核验备份")
        return path

    def graph(self,mini,compressed):
        return self._data[0].page(self.base,mini,compressed)

    def search(self,query,scope,kind):
        q=field(query,260)
        if not q:
            raise ValueError("请输入关键词或问题")
        snap,rows,_=self._data
        if not isinstance(scope,str) or (scope not in ("all","journal","private","starred") and scope not in rows):
            raise ValueError("请选择在库论文或文库")
        if kind not in ("all","text","note","claim","figure"):
            raise ValueError("请选择正确的来源类型")
        selected={k for k,r in rows.items() if not r["archived"] and
                   (scope=="all" or scope==k or scope==r["source"] or scope=="starred" and r["starred"])}
        return snap.finder.ask(q,selected,kind,self.model)

    def jobs(self):
        with self.connection() as db:
            return [dict(row) for row in db.execute(
                "SELECT id,name,status,progress,pid,info,created,updated FROM jobs "
                "ORDER BY status IN ('parse','vector','queued') DESC,rowid DESC LIMIT 100")]

    def event(self,job,status,progress,info,pid=""):
        with self.connection() as db:
            db.execute("UPDATE jobs SET status=?,progress=?,info=?,pid=?,updated=? WHERE id=?",
                       (status,int(progress),info,pid,now(),job))

    def add(self,name,blob):
        if self.stopping.is_set() or self.base.changed():
            raise ValueError("主库已变更或工作台即将关闭，请刷新图谱并重启")
        name=field(unicodedata.normalize("NFC",name),235)
        if not name.lower().endswith(".pdf") or any(s in name for s in ('/','\\',':','\r','\n')) or not name[:-4].strip():
            raise ValueError("请选择 PDF 文件，文件名不能包含路径")
        if not 0<len(blob)<=MAX_FILE or not blob[:1024].lstrip().startswith(b"%PDF-"):
            raise ValueError("需要有效的 PDF 文件，最大 48 MB")
        job=uuid.uuid4().hex;sha=hashlib.sha256(blob).hexdigest()
        instant=now()
        with self.pending_lock:
            with self.connection() as db:
                if db.execute("SELECT count(*) FROM jobs WHERE status IN ('queued','parse','vector')").fetchone()[0]>=MAX_QUEUE:
                    raise ValueError("导入队列已满，请等待当前批次完成")
                prev=db.execute("SELECT pid FROM papers WHERE sha=?",(sha,)).fetchone()
                pid=self.base.existing.get(sha,"") or (prev[0] if prev else "")
                if pid:
                    status="duplicate";message="已有同一份 PDF，保留原有记录"
                elif sha in self.base.protected:
                    status="blocked";message="该原件已由原库管理，未加入个人检索"
                elif db.execute("SELECT id FROM jobs WHERE sha=? AND status IN ('queued','parse','vector')",(sha,)).fetchone():
                    status="duplicate";message="这份 PDF 已在队列中"
                else:
                    status="queued";message="等待解析"
                    with self.pending(job).open("xb") as stream:
                        stream.write(blob)
                db.execute("INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?,?)",
                           (job,name,sha,status,0 if status=="queued" else 100,pid,message,instant,instant))
            if status=="queued":
                self.tasks.put(job)
        return dict(id=job,name=name,pid=pid,status=status,info=message)

    def work(self):
        while not self.stopping.is_set():
            try:
                job=self.tasks.get(timeout=.35)
            except queue.Empty:
                continue
            retry=False
            try:
                self.process(job)
            except InterruptedError:
                retry=True
                self.event(job,"queued",0,"已暂停，下次启动后继续")
            except (ImportProblem,subprocess.TimeoutExpired) as exc:
                msg=str(exc) if isinstance(exc,ImportProblem) else "解析超时，请检查 PDF 或拆分后重试"
                self.event(job,"failed",0,msg)
            except Exception as exc:
                self.event(job,"failed",0,"未能完成建库，请检查原件、磁盘与模型后重试（"+type(exc).__name__+"）")
            finally:
                if not retry:
                    try:
                        self.pending(job).unlink(missing_ok=True)
                    except OSError:
                        pass
                self.tasks.task_done()

    def process(self,job):
        with self.connection() as db:
            row=db.execute("SELECT * FROM jobs WHERE id=?",(job,)).fetchone()
        incoming=safe_file(self.pending(job),self.inbox)
        sha=row["sha"]
        if digest(incoming)!=sha or sha in self.base.protected:
            raise ImportProblem("原件发生变化或不属于可导入范围")
        self.event(job,"parse",5,"正在逐页提取文字")
        child=subprocess.run([sys.executable,"-I","-B","-X","utf8",str(HERE/"extract_pdf.py"),str(incoming)],
                         capture_output=True,timeout=90,cwd=HERE,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),
                         env={k:v for k,v in os.environ.items() if k.upper() in
                              ("SYSTEMROOT","WINDIR","LOCALAPPDATA","PATH","TEMP","TMP","LANG","HOME","USERPROFILE")})
        if child.returncode:
            raise ImportProblem("解析进程异常，原件未加入索引")
        doc=json.loads(child.stdout)
        if doc.get("error"):
            raise ImportProblem(doc["error"])
        pid="U"+sha[:16]
        stem=row["name"][:-4]
        title=doc["title"] or stem[:180]
        units=doc["units"];n=len(units)
        self.event(job,"vector",12,f"提取 {doc['pages']} 页，准备计算 {n} 条向量")
        chunks=[];step=12
        for i in range(0,n,step):
            if self.stopping.is_set():
                raise InterruptedError
            batch=units[i:i+step]
            vec=self.model.encode([r[2] for r in batch])
            for j,((page,section,text),vector) in enumerate(zip(batch,vec,strict=True),i+1):
                chunks.append((pid,j,page,section,text,vector.astype("<f4",copy=False).tobytes()))
            self.event(job,"vector",12+82*len(chunks)//n,f"本地向量化 {len(chunks)} / {n}")
        if self.base.changed():
            raise ImportProblem("主库已变更，请重启后再导入")
        final=self.pdfs/(sha+".pdf")
        with self.mutation:
            if final.exists():
                check(not final.is_symlink() and digest(final)==sha,"个人原件冲突")
            else:
                # Both directories live in one local volume. Link the fully written
                # file atomically without replacing anything at the destination.
                os.link(incoming,final)
                check(digest(final)==sha,"原件保存失败")
            with self.connection() as db:
                db.execute("INSERT INTO papers VALUES(?,?,?,?,?,?,?,?)",
                           (pid,sha,row["name"],title,doc["author"],doc["pages"],json.dumps(doc["empty"]),now()))
                db.executemany("INSERT INTO parts VALUES(?,?,?,?,?,?)",chunks)
            try:
                self.rebuild()
            except Exception:
                with self.connection() as db:
                    db.execute("DELETE FROM parts WHERE pid=?",(pid,))
                    db.execute("DELETE FROM papers WHERE pid=?",(pid,))
                raise
            extra=("，"+str(len(doc["empty"]))+" 页缺少有效文字") if doc["empty"] else ""
            self.event(job,"done",100,f"已收录 {doc['pages']} 页、{n} 条原文"+extra,pid)

    def close(self):
        self.stopping.set()
        self.worker.join(timeout=95)


class RevisionError(ValueError):
    pass


class ImportProblem(Exception):
    pass
