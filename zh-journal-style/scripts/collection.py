"""Query a single consistent release. Archived records never enter live rankings."""
from collections import Counter, defaultdict
import json
import sqlite3

from corpus import sha, where
from ingest import JOURNAL, RESEARCH
from retrieval import DEPTH, Library, fuse, locate, tokens
from vector_store import Vectors, validate
from query_scope import query_vector
from vectors import SCHEMA, DIMS

VERSION = 2
JOIN_ACTIVE = """ JOIN documents d ON d.id=u.paper
            JOIN members m ON m.paper=d.id AND m.version=(SELECT active FROM state)
            AND (u.manual=0 OR EXISTS (SELECT 1 FROM rules r WHERE r.version=m.version AND r.uid=u.uid))"""
ACTIVE = "FROM units u" + JOIN_ACTIVE
SELECT_ROW = "SELECT u.data,d.journal,d.category,d.path "
SELECT_DOCS = """SELECT d.meta FROM documents d JOIN members m ON m.paper=d.id
                 WHERE m.version=(SELECT active FROM state)"""


def filename(root):
    return root / "写作库数据" / "文献索引.sqlite"


def decode(row):
    if not row:
        raise KeyError("当前版本没有这条记录")
    data, journal, category, path = row
    return dict(json.loads(data), journal=journal, paper_type=category, pdf=path)


class Collection:
    overlap = Library.overlap

    def __init__(self, root, db=None, backend=None):
        self.root = root
        self.out = where(root)[1]
        self.db = db if db is not None else sqlite3.connect(filename(root).resolve().as_uri()+"?mode=ro", uri=True)
        if db is None:
            try:
                self.db.execute("BEGIN")
                self.check_schema()
            except Exception:
                self.close()
                raise
        self.vectors = Vectors(self.db, root, backend)
        self.cloud = None  # Only explicit, read-only queries install a per-call adapter.

    def check_schema(self):
        row = self.db.execute("SELECT format,encoder FROM state").fetchone()
        if row != (VERSION, SCHEMA):
            raise ValueError("库格式或向量模型版本不匹配，请使用对应版本，不能混用向量。")

    @property
    def version(self):
        return self.db.execute("SELECT active FROM state").fetchone()[0]

    def close(self):
        self.db.close()

    def excerpts(self):
        for row in self.db.execute(SELECT_ROW + ACTIVE):
            yield decode(row)

    def documents(self, journal="全部", paper_type="全部"):
        sql, args = SELECT_DOCS, []
        for field, val in (("journal", journal), ("category", paper_type)):
            if val != "全部":
                sql += " AND d." + field + "=?"
                args.append(val)
        for rec, in self.db.execute(sql + " ORDER BY d.id", args):
            yield json.loads(rec)

    def features(self, journal=JOURNAL, paper_type=RESEARCH):
        counts, papers = Counter(), Counter()
        samples = defaultdict(list)
        n = 0
        for doc in self.documents(journal, paper_type):
            n += 1
            for label, obs in doc["features"].items():
                counts[label] += obs["count"]
                papers[label] += 1
                if len(samples[label]) < 3:
                    samples[label].append({"编号": obs["uid"], "页": obs["page"]})
        return {"版本": self.version, "期刊": journal, "类型": paper_type, "论文数": n,
                "范围": "仅计已提取的原文片段。自动识别用于定位样本，不代表全文频率或期刊规定。",
                "特征": {k: {"出现论文数": papers[k], "次数": counts[k], "样本": samples[k]} for k in sorted(counts)}}

    def show(self, uid):
        row = self.db.execute(SELECT_ROW + ACTIVE + " WHERE u.uid=?", (uid,)).fetchone()
        rec = decode(row)
        result = {"记录": rec, "出处": locate(rec), "版本": self.version}
        if rec["kind"] == "原文":
            sql = ("SELECT n FROM units WHERE uid=?")
            i = self.db.execute(sql, (uid,)).fetchone()[0]
            adjacent = self.db.execute(SELECT_ROW + ACTIVE +
                " WHERE u.n IN (?,?) AND u.paper=? AND u.section=? AND u.kind='原文' ORDER BY u.n",
                (i-1, i+1, rec["paper"], rec["section"]))
            result["相邻入库片段"] = [{"id": x["uid"], "内容": x["text"], "页码": [x["first"], x["last"]]}
                                for x in map(decode, adjacent)]
        guide = self.out / "跨章节对读.md"
        if rec["paper"].startswith("R") and guide.is_file():
            link = "| [" + rec["paper"] + "]("
            line = next((s for s in guide.read_text(encoding="utf-8-sig").splitlines() if s.startswith(link)), "")
            if line:
                result["跨章节对读"] = dict(zip(("起点", "对照", "读者自检"),
                                           (x.strip() for x in line.strip("|").split("|")[1:])))
        if rec.get("source_uids"):
            result["关联原文"]=[{"编号":r["uid"],"章节":r["section"],"PDF页":[r["first"],r["last"]],
                "正文":r["text"]} for uid in rec["source_uids"] for r in
                [decode(self.db.execute(SELECT_ROW+ACTIVE+" WHERE u.uid=? AND u.paper=? AND u.kind='原文'",(uid,rec["paper"])).fetchone())]]
        return result

    def search(self, query, section=None, paper=None, kind="笔记", move=None, top=3,
               mode="hybrid", journal=JOURNAL, paper_type=RESEARCH, rank_by="diverse"):
        words = list(dict.fromkeys(tokens(query)))[:128]
        if not words:
            raise ValueError("请描述一个具体的写作问题。")
        conditions, params = " WHERE 1=1", []
        if self.cloud is not None:
            extra, bound = self.cloud.scope(journal, paper_type)
            conditions += " AND " + extra
            params.extend(bound)
        for field, value in (("d.journal", journal), ("d.category", paper_type),
                             ("u.section", section), ("u.paper", paper)):
            if value is not None and value != "全部":
                conditions += " AND " + field + "=?"
                params.append(value)
        if kind == "笔记":
            # General writing guidance has its own ranking. Detailed readings
            # have dedicated channels in examples, or can be searched together.
            conditions += " AND u.kind!='原文' AND json_extract(u.data,'$.package') IS NULL"
        elif kind == "全部笔记":
            conditions += " AND u.kind!='原文'"
        elif kind == "章节笔记":
            conditions += " AND u.kind='结构' AND json_extract(u.data,'$.package') IS NOT NULL"
        elif kind != "全部":
            conditions += " AND u.kind=?"
            params.append(kind)
        if move:
            conditions += " AND EXISTS (SELECT 1 FROM json_each(u.data,'$.moves') WHERE value=?)"
            params.append(move)
        sql = ACTIVE + conditions
        ranks = defaultdict(dict)
        if mode in ("hybrid", "bm25"):
            expr = " OR ".join('"' + t + '"' for t in words)
            # Make FTS the outer scan. Constraining its rowid to IN (all eligible
            # IDs) can cause SQLite to run MATCH once for every candidate.
            bm25 = ("SELECT words.rowid FROM words CROSS JOIN units u ON u.n=words.rowid "
                    + JOIN_ACTIVE + conditions +
                    " AND words MATCH ? ORDER BY bm25(words,1.0,1.3),words.rowid LIMIT ?")
            for rank, (n,) in enumerate(self.db.execute(bm25, [*params, expr, DEPTH]), 1):
                ranks[n]["BM25"] = rank
        if mode in ("hybrid", "vector"):
            vectors = self.cloud.vectors if self.cloud is not None else self.vectors
            qvec = query_vector(vectors.encoder, query)
            for field, label in (("content_id", "内容"), ("intent_id", "意图")):
                ids = vectors.nearest(qvec, field, sql, params, DEPTH)
                if not ids:
                    continue
                rank = {v: r for r, v in enumerate(ids, 1)}
                selected = sql + f" AND u.{field} IN (" + ",".join("?" * len(ids)) + ")"
                args = [*params, *ids]
                if label == "意图":
                    # Common intent phrases alone cannot qualify an original excerpt.
                    can_join = list(ranks)
                    selected += " AND (u.kind!='原文'"
                    if can_join:
                        selected += " OR u.n IN (" + ",".join("?" * len(can_join)) + ")"
                        args += can_join
                    selected += ")"
                for n, vid in self.db.execute(f"SELECT u.n,u.{field} " + selected, args):
                    ranks[n][label] = rank[vid]

        def fetch(n):
            return decode(self.db.execute(SELECT_ROW + ACTIVE + " WHERE u.n=?", (n,)).fetchone())
        reorder = None
        if self.cloud is not None and self.cloud.rerank:
            reorder = lambda hits: self.cloud.reorder(query, hits)
        return fuse(ranks, fetch, paper, kind, top, mode, rank_by, reorder=reorder)

    def summary(self):
        query = """SELECT d.journal,d.category,count(*) FROM documents d
                   JOIN members m ON m.paper=d.id WHERE m.version=?
                   GROUP BY d.journal,d.category"""
        groups = {j+"/"+t:n for j,t,n in self.db.execute(query,(self.version,))}
        checks = self.db.execute("SELECT checks FROM releases WHERE id=?", (self.version,)).fetchone()
        return {"版本": self.version, "论文数": sum(groups.values()), "期刊与类型": groups,
                "发布时验证": json.loads(checks[0]), "检查范围": "版本目录。原件和向量请用 status 完整核对。"}

    def verify(self, full=True):
        self.check_schema()
        db = self.db
        if db.execute("PRAGMA quick_check").fetchone()[0] != "ok" or db.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("数据库完整性检查失败")
        n = db.execute("SELECT count(*) " + ACTIVE).fetchone()[0]
        if (db.execute("SELECT count(*) FROM words").fetchone()[0] != n or
                db.execute("SELECT u.n " + ACTIVE + " EXCEPT SELECT rowid FROM words LIMIT 1").fetchone()):
            raise ValueError("全文索引与当前版本不一致")
        if db.execute("SELECT 1 FROM documents d JOIN protected p ON d.digest=p.digest LIMIT 1").fetchone():
            raise ValueError("验证或排除样本进入文献库")
        if db.execute("SELECT id FROM documents WHERE baseline=1 EXCEPT SELECT paper FROM members WHERE version=?",
                      (self.version,)).fetchone():
            raise ValueError("基准论文缺失")
        docs = list(self.documents())
        records = sum(d["records"] for d in docs)
        if db.execute("SELECT count(*) " + ACTIVE + " WHERE u.manual=0").fetchone()[0] != records:
            raise ValueError("论文与记录条数不符")
        if full:
            # A PDF reference may span other pages than its prose. Validate
            # both identities without confusing table pages with text pages.
            meta={d["id"]:d for d in docs}
            sources={uid:(paper,sec,kind) for uid,paper,sec,kind in
                     db.execute("SELECT u.uid,u.paper,u.section,u.kind "+ACTIVE)}
            for row in db.execute(SELECT_ROW+ACTIVE+" WHERE u.manual=1"):
                item=decode(row)
                if not item.get("package"): continue
                paper=item["paper"]
                doc=meta[paper]
                if (doc["sha256"]!=item.get("original_sha256") or doc["journal"]!=JOURNAL or doc["type"]!=RESEARCH
                    or not (1<=item["first"]<=item["last"]<=doc["pages"])):
                    raise ValueError("对读原件或页码不一致 "+item["uid"])
                if item.get("visual") and not 1<=item["visual"].get("mention_page",0)<=doc["pages"]:
                    raise ValueError("缺少图表对应的正文页 "+item["uid"])
                for uid in item["source_uids"]:
                    if uid not in sources or sources[uid][0]!=paper or sources[uid][2]!="原文":
                        raise ValueError("对读跨篇或原文失效 "+uid)
                    if item["kind"] in ("结构","实验案例") and sources[uid][1]!=item["section"]:
                        raise ValueError("对读章节不一致 "+uid)
            for doc in docs:
                if sha(self.root/doc["path"]) != doc["sha256"]:
                    raise ValueError("原件摘要变化 " + doc["id"])
            for digest, path in db.execute("SELECT digest,path FROM protected WHERE baseline=1"):
                if sha(self.root/path) != digest:
                    raise ValueError("基准验证或排除原件发生变化 " + path)
            for _, mat in self.vectors.blocks("SELECT id,value FROM embeddings", ()):
                validate(mat)
            self.vectors.encoder.query("说明统计口径")
        kinds = dict(db.execute("SELECT u.kind,count(*) " + ACTIVE + " GROUP BY u.kind"))
        classes = dict(Counter(d["journal"] + "/" + d["type"] for d in docs))
        held = dict(db.execute("SELECT split,count(*) FROM protected GROUP BY split"))
        report = db.execute("SELECT checks FROM releases WHERE id=?", (self.version,)).fetchone()
        return {"版本": self.version, "学习集核对": "通过", "分组": {"study": len(docs), **held},
                "期刊与类型": classes, "检索单元": kinds, "单元合计": n,
                "向量库": {k: [n, DIMS] for k in ("text", "logic")},
                "去重后向量数（含历史版本）": db.execute("SELECT count(*) FROM embeddings").fetchone()[0],
                "发布时验证": json.loads(report[0]) if report else {}}
