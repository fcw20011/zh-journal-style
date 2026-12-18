"""Two exact cosine searches and Chinese FTS5. RRF uses ranks within the requested subset."""
import json
import re
import sqlite3
import unicodedata
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from corpus import where, sha, inputs, prepare, load_json, partition
from papers import compact
from vectors import Encoder, embed, DIMS, SCHEMA
import numpy as np
import faiss

faiss.omp_set_num_threads(1)
DB_NAME = "写作检索.sqlite"
K = 60
# With only dozens of notes, two first-place matches should be able to outweigh
# three weak ones. Keep the wider rank smoothing for full-text and vector search.
NOTE_K = 5
DEPTH = 50
KINDS = ("笔记", "结构", "精读", "证据", "规则", "原文", "全部")


def tokens(text):
    for part in re.findall(r"[\u3400-\u9fff]+|[a-z0-9]+", unicodedata.normalize("NFKC", text).lower()):
        if part.isascii() or len(part) == 1:
            yield part
        else:
            yield from (part[j:j + 2] for j in range(len(part) - 1))


def fingerprint(out):
    files = inputs(out) + [Path(__file__).with_name(n) for n in ("papers.py", "corpus.py", "vectors.py")]
    return {p.name: sha(p) for p in files}


def build(root):
    _, out = where(root)
    docs, units = prepare(root)
    matrices = embed(root, units)
    meta = dict(schema=SCHEMA, sources=fingerprint(out), size=len(units), dims=DIMS,
                kinds=dict(Counter(u["kind"] for u in units)),
                papers={d["id"]: d["sha256"] for d in docs})
    dest = out / DB_NAME
    tmp = dest.with_suffix(".building")
    with closing(sqlite3.connect(tmp)) as db:
        db.executescript("""
        DROP TABLE IF EXISTS notes;
        DROP TABLE IF EXISTS words;
        DROP TABLE IF EXISTS vectors;
        DROP TABLE IF EXISTS settings;
        CREATE TABLE notes(id INTEGER PRIMARY KEY, uid TEXT UNIQUE, data TEXT NOT NULL);
        CREATE VIRTUAL TABLE words USING fts5(content, intent, tokenize='unicode61', detail=column);
        CREATE TABLE vectors(name TEXT PRIMARY KEY, value BLOB NOT NULL);
        CREATE TABLE settings(json TEXT NOT NULL);
        """)
        with db:
            paths = {d["id"]: d["file"] for d in docs}
            for i, unit in enumerate(units, 1):
                data = dict(unit, file=paths[unit["paper"]])
                db.execute("INSERT INTO notes VALUES(?,?,?)", (i, unit["uid"], json.dumps(data, ensure_ascii=False)))
                db.execute("INSERT INTO words(rowid,content,intent) VALUES(?,?,?)",
                           (i, " ".join(tokens(unit["text"])), " ".join(tokens(unit["logic"]))))
            for key, matrix in matrices.items():
                db.execute("INSERT INTO vectors VALUES(?,?)", (key, matrix.tobytes()))
            db.execute("INSERT INTO settings VALUES(?)", (json.dumps(meta, ensure_ascii=False),))
        if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise ValueError("SQLite 校验失败")
    tmp.replace(dest)
    return meta


def locate(r):
    pages = str(r["first"]) if r["first"] == r["last"] else f"{r['first']}–{r['last']}"
    journal = f"{r['journal']} · {r['paper_type']} · " if "journal" in r else ""
    return f"{r['uid']} · {r['kind']} · {journal}{r['file']} · PDF 第 {pages} 页 · {r['loc']}"


def eligible(rec, section, paper, kind, move):
    return ((not section or section == rec["section"]) and (not paper or paper == rec["paper"])
            and (kind == "全部" or kind == rec["kind"] or (kind == "笔记" and rec["kind"] != "原文"))
            and (not move or move in rec["moves"]))


def fuse(ranks, fetch, paper, kind, top, mode):
    smoothing = NOTE_K if mode == "hybrid" and kind not in ("原文", "全部") else K
    hits = []
    for i, contributions in ranks.items():
        r = fetch(i)
        if set(contributions) == {"意图"} and r["kind"] == "原文":
            continue
        score = sum(1/(smoothing+rank) for rank in contributions.values())
        hits.append(dict(r, score=round(score, 8), ranks=contributions, source=locate(r)))
    hits.sort(key=lambda v: (-v["score"], v["uid"]))
    if not paper:
        seen, unique, extra = set(), [], []
        for row in hits:
            (extra if row["paper"] in seen else unique).append(row)
            seen.add(row["paper"])
        hits = unique + extra
    return hits[:top]


class Library:
    def __init__(self, root):
        self.root = root
        _, self.out = where(root)
        self.db = sqlite3.connect((self.out / DB_NAME).resolve().as_uri()+"?mode=ro", uri=True)
        self.meta = json.loads(self.db.execute("SELECT json FROM settings").fetchone()[0])
        if self.meta["schema"] != SCHEMA or self.meta["sources"] != fingerprint(self.out):
            self.db.close()
            raise ValueError("输入文件或解析版本已变化，请重新执行 build。")
        self.units = {i: json.loads(s) for i, s in self.db.execute("SELECT id,data FROM notes ORDER BY id")}
        self.uids = {v["uid"]: i for i, v in self.units.items()}
        self.indexes = {}
        self.encoder = None

    def close(self):
        self.db.close()

    def verify(self):
        records = partition(self.root)
        train = {r["id"]: r for r in records if r["split"] == "study"}
        if self.meta["papers"] != {i: r["sha256"] for i, r in train.items()}:
            raise ValueError("学习集摘要校验不一致")
        if set(train) != {r["paper"] for r in self.units.values()}:
            raise ValueError("发现缺失或越界来源")
        if any(train[r["paper"]]["file"] != r["file"] for r in self.units.values()):
            raise ValueError("PDF 文件名已变动，请执行 build 刷新路径。")
        if (self.db.execute("PRAGMA quick_check").fetchone()[0] != "ok"
                or self.db.execute("SELECT count(*) FROM words").fetchone()[0] != len(self.units)
                or self.meta["size"] != len(self.units)):
            raise ValueError("索引条数异常")
        self._load()
        # Verify the installed encoder too, independent of any cached vectors.
        self.encoder.query("说明该组实验的统计单位")
        return {"分组": dict(Counter(d["split"] for d in records)), "学习集核对": "通过",
                "检索单元": self.meta["kinds"], "单元合计": len(self.units),
                "向量库": {name: [idx.ntotal, idx.d] for name, idx in self.indexes.items()},
                "摘要与章节": load_json(self.out/"统计.json")}

    def _load(self):
        if self.encoder is not None:
            return
        self.encoder = Encoder(self.root)
        for name, blob in self.db.execute("SELECT name,value FROM vectors"):
            mat = np.frombuffer(blob, dtype=np.float32).reshape(len(self.units), DIMS)
            if not np.allclose(np.linalg.norm(mat, axis=1), 1, atol=1e-5):
                raise ValueError(f"{name} 向量异常")
            idx = faiss.IndexFlatIP(DIMS)
            idx.add(mat)
            self.indexes[name] = idx
        if set(self.indexes) != {"text", "logic"}:
            raise ValueError("未找到内容和意图两组向量")

    def search(self, query, section=None, paper=None, kind="笔记", move=None, top=5, mode="hybrid"):
        words = list(dict.fromkeys(tokens(query)))[:128]
        if not words:
            raise ValueError("请描述一个具体的写作问题。")
        valid = {i for i,r in self.units.items() if eligible(r, section, paper, kind, move)}
        if not valid:
            return []
        ranks = defaultdict(dict)
        if mode in ("hybrid", "bm25"):
            expr = " OR ".join('"' + t + '"' for t in words)
            sql = "SELECT rowid FROM words WHERE words MATCH ? ORDER BY bm25(words,1.0,1.3),rowid"
            ids = [i for i, in self.db.execute(sql, (expr,)) if i in valid]
            for rank, i in enumerate(ids[:DEPTH], 1):
                ranks[i]["BM25"] = rank
        if mode in ("hybrid", "vector"):
            self._load()
            v = self.encoder.query(query)
            for field, idx in self.indexes.items():
                _, labels = idx.search(v, idx.ntotal)
                # Repeated intent descriptions share a rank, including after section filtering.
                by_text = {}
                for label in labels[0]:
                    i = int(label)+1
                    if i not in valid:
                        continue
                    phrase = self.units[i][field]
                    rank = by_text.setdefault(phrase, len(by_text)+1)
                    if rank > DEPTH:
                        break
                    ranks[i]["内容" if field == "text" else "意图"] = rank
        return fuse(ranks, self.units.__getitem__, paper, kind, top, mode)

    def show(self, uid):
        i = self.uids[uid]
        rec = self.units[i]
        result = {"记录": rec, "出处": locate(rec)}
        guide = self.out / "跨章节对读.md"
        if guide.exists():
            link = f"| [{rec['paper']}]("
            row = next((s for s in guide.read_text(encoding="utf8").splitlines() if s.startswith(link)), "")
            if row:
                cells = [s.strip() for s in row.strip("|").split("|")][1:]
                result["跨章节对读"] = dict(zip(("起点", "对照", "读者自检"), cells))
        if rec["kind"] == "原文":
            result["相邻入库片段"] = [dict(id=r["uid"], 内容=r["text"], 页码=[r["first"],r["last"]])
                for j in (i-1,i+1) if (r := self.units.get(j)) and r["paper"] == rec["paper"]
                and r["kind"] == "原文" and r["section"] == rec["section"]]
        return result

    def excerpts(self):
        return self.units.values()

    def overlap(self, text, size=16):
        """Only flag literal spans present in the indexed excerpts, never a plagiarism percentage."""
        draft = compact(text)
        anchors = {draft[j:j+size] for j in range(len(draft) - size + 1)}
        matches = []
        if not anchors:
            return matches
        for row in self.excerpts():
            s = compact(row["text"])
            best, j = "", 0
            while j + size <= len(s):
                if s[j:j+size] not in anchors:
                    j += 1
                    continue
                k = j + size
                while k < len(s) and s[j:k + 1] in draft:
                    k += 1
                if k - j > len(best):
                    best = s[j:k]
                j = k - size + 1
            if best:
                matches.append({"来源": locate(row), "连续字符数": len(best), "片段开头": best[:32]})
        return sorted(matches, key=lambda x: -x["连续字符数"])


_BOUNDS = {
    "不超过": "≤", "不大于": "≤", "至多": "≤", "<=": "≤", "≤": "≤",
    "不少于": "≥", "不小于": "≥", "不低于": "≥", "至少": "≥", ">=": "≥", "≥": "≥",
    "大于": ">", "超过": ">", "高于": ">", ">": ">",
    "小于": "<", "低于": "<", "少于": "<", "不足": "<", "<": "<",
}
_MEASURE = re.compile(
    r"(?:(?P<bound>" + "|".join(map(re.escape, _BOUNDS)) + r")\s*)?"
    r"(?<![\d.])(?P<number>[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)(?!\d|\.\d)\s*"
    r"(?P<unit>个百分点|%|毫秒|微秒|秒|分钟|分贝|赫兹|帧|块|条|段|张|次|位|比特|样本|"
    r"(?:[kMG]?Hz|[kMG]?B|[kMG]?bit/s|fps|dB|μs|ns|ms|min|s|h)(?![a-zA-Z]))?"
)
_UNIT_MAP = {"毫秒": "ms", "秒": "s", "微秒": "μs", "分钟": "min", "分贝": "dB", "赫兹": "Hz"}


def measurement_changes(a, b):
    """Surface changed contexts of retained numeric literals, without judging semantics."""
    def groups(text):
        text = unicodedata.normalize("NFKC", text).replace("−", "-").replace(r"\%", "%")
        text = text.replace(r"\,", "").replace("~", " ").replace("$", "")
        text = re.sub(r"\\(leq?|geq?)\b", lambda m: "≤" if m[1][0] == "l" else "≥", text)
        values = defaultdict(Counter)
        for m in _MEASURE.finditer(text):
            bound, number, unit = m.groups()
            key = _BOUNDS.get(bound, "") + number + _UNIT_MAP.get(unit, unit or "")
            values[number][key] += 1
        return values

    before, after = groups(a), groups(b)
    notes = []
    for number, old in before.items():
        if number not in after:
            continue
        new = after[number]
        if old.keys() == new.keys():
            continue
        if any(v != number for v in set(old) | set(new)):
            notes.append({"数值": number, "改前": list(old), "改后": list(new)})
    return notes


def changes(a, b):
    def values(text):
        t = unicodedata.normalize("NFKC", text).replace(r"\%", "%").replace(r"\,", "").replace("−","-")
        return Counter(re.findall(r"\\(?:eqref|ref|cite\w*)\{[^}]+\}|\[[0-9,\s–-]+\]|(?:图|表|式)?[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?(?:%|[a-zA-Z]+)?", t))
    before, after = values(a), values(b)
    return {"减少": dict(before-after), "增加": dict(after-before)}
