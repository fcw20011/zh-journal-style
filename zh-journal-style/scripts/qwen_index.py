"""A resumable, content-addressed Qwen index kept outside the BGE database."""
from contextlib import closing
from hashlib import sha256
from itertools import batched
import json
import sqlite3

import numpy as np

from collection import ACTIVE, Collection
from corpus import sha
from ingest import JOURNAL, RESEARCH
from qwen_client import BATCH, HOST, MODEL, CloudError, check_input
from vector_store import ExactSearch, key as local_key, validate
from vectors import DIMS

SCHEMA = f"{HOST}/{MODEL}/document/dense/{DIMS}/l2-f32-v1"
# This predicate is shared by upload planning and every cloud-enabled search.
# User-added rules, validation examples, retired entries and reviews stay out.
PUBLIC = """d.journal=? AND d.category=?
    AND (u.manual=0 OR json_extract(u.data,'$.package')='实刊对读-3')
    AND NOT EXISTS (SELECT 1 FROM protected p WHERE p.digest=d.digest)"""
FILTER = (JOURNAL, RESEARCH)


def file_for(root):
    base = (root / "写作库数据").resolve()
    path = base / "千问向量" / "research.sqlite"
    if base.parent != root.resolve() or path.resolve() != path:
        raise CloudError("千问索引目录不能指向库外或其他文件。")
    return path


def fingerprint(text):
    return sha256((SCHEMA + "\0" + text).encode()).digest()


class Snapshot:
    """Only text and intent are sent. Local row numbers are joins, never stored as vectors."""

    def __init__(self, lib, *, verify_sources=False):
        self.version = lib.version
        self.by_id = {}
        self.texts = {}
        self.papers = {}
        self.units = 0
        signature = sha256(SCHEMA.encode())
        sql = ("SELECT u.uid,u.paper,u.data,u.content_id,u.intent_id,d.digest,d.path,"
               "ec.digest,ei.digest " + ACTIVE +
               " LEFT JOIN embeddings ec ON ec.id=u.content_id"
               " LEFT JOIN embeddings ei ON ei.id=u.intent_id"
               " WHERE " + PUBLIC + " ORDER BY u.uid")
        for uid, paper, raw, cid, iid, digest, path, chash, ihash in lib.db.execute(sql, FILTER):
            row = json.loads(raw)
            if row.get("uid") != uid or row.get("paper") != paper:
                raise CloudError("本地条目与来源不一致。")
            if paper not in self.papers:
                self.papers[paper] = digest
                if verify_sources:
                    pdf = (lib.root / path).resolve()
                    if not pdf.is_relative_to(lib.root.resolve()) or sha(pdf) != digest:
                        raise CloudError("研究型论文原件已变化，取消建库。")
            signature.update(json.dumps([uid, paper, digest]).encode())
            for vid, expected, text in ((cid, chash, row["text"]), (iid, ihash, row["logic"])):
                check_input(text)
                if local_key(text) != expected:
                    raise CloudError("本地索引中的文本与向量引用不一致。")
                key = fingerprint(text)
                self.texts[key] = text
                self.by_id[vid] = key
                signature.update(key)
            self.units += 1
        self.signature = signature.hexdigest()

    def summary(self):
        return {"主库版本": self.version, "模型": MODEL, "维度": DIMS,
                "期刊": JOURNAL, "类型": RESEARCH, "论文": len(self.papers),
                "检索单元": self.units, "去重文本": len(self.texts),
                "去重字符": sum(map(len, self.texts.values())), "计划码": self.signature[:16]}


def _load(path, snapshot):
    """Validate cached rows before reuse. Corrupt/missing rows become explicit build work."""
    try:
        return _read_rows(path, snapshot)
    except (sqlite3.Error, OSError):
        raise CloudError("无法读取本地千问索引。请检查文件、权限或备份，原有 BGE 检索仍可使用。") from None


def _read_rows(path, snapshot):
    ready, rows = False, {}
    if not path.is_file():
        return ready, rows
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        if db.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise CloudError("千问向量库完整性检查失败。")
        ready = db.execute("SELECT schema_id, signature FROM published WHERE slot=1").fetchone() == (
            SCHEMA, snapshot.signature)
        for digest, value, checksum in db.execute("SELECT digest, value, checksum FROM vectors"):
            if digest not in snapshot.texts or not isinstance(value, bytes) or len(value) != DIMS * 4:
                continue
            if sha256(digest + value).digest() != checksum:
                continue
            rows[digest] = np.frombuffer(value, dtype="<f4")
    if rows:
        try:
            validate(np.stack(list(rows.values())))
        except ValueError:
            raise CloudError("千问向量存在非法范数。") from None
    return bool(snapshot.units and ready and len(rows) == len(snapshot.texts)), rows


def status(lib, *, full=False):
    snapshot = Snapshot(lib, verify_sources=full)
    ready, vectors = _load(file_for(lib.root), snapshot)
    remaining = [k for k in snapshot.texts if k not in vectors]
    if full and not ready:
        raise CloudError("本地千问索引缺失、损坏或版本过期。请先查看 cloud plan。")
    return {**snapshot.summary(), "就绪": ready, "复用文本": len(vectors),
            "待编码文本": len(remaining), "待发送字符": sum(len(snapshot.texts[k]) for k in remaining),
            "预计批次": (len(remaining) + BATCH - 1) // BATCH,
            "范围": "仅当前研究型学习集原文、随库笔记和意图。个人偏好、私稿、手工追加规则和 PDF 文件不发送。"}


def build(root, client, confirm, progress=None):
    # Do not keep a read lock on the main library across network calls.
    with closing(Collection(root)) as lib:
        lib.verify(full=False)
        snap = Snapshot(lib, verify_sources=True)
    if not snap.units or confirm != snap.signature[:16]:
        raise CloudError("计划码不匹配或没有可用单元，请重新运行 cloud plan。")
    path = file_for(root)
    ready, rows = _load(path, snap)
    if ready:
        return {**snap.summary(), "就绪": True, "新增向量": 0, "用量": client.usage}
    pending = [k for k in snap.texts if k not in rows]
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=10)) as target:
        target.executescript("""
            CREATE TABLE IF NOT EXISTS vectors(
                digest BLOB PRIMARY KEY, value BLOB NOT NULL, checksum BLOB NOT NULL) WITHOUT ROWID;
            CREATE TABLE IF NOT EXISTS published(
                slot INTEGER PRIMARY KEY CHECK(slot=1), schema_id TEXT NOT NULL, signature TEXT NOT NULL);
        """)
        count = 0
        for keys in batched(pending, BATCH):
            matrix = client.embed([snap.texts[k] for k in keys])
            if matrix.shape != (len(keys), DIMS) or not np.isfinite(matrix).all():
                raise CloudError("向量返回数量、维度或数值异常。")
            validate(matrix)
            with target:
                for k, vector in zip(keys, matrix, strict=True):
                    blob = vector.astype("<f4", copy=False).tobytes()
                    target.execute("INSERT OR REPLACE INTO vectors VALUES (?,?,?)",
                                   (k, blob, sha256(k + blob).digest()))
            count += len(keys)
            if progress:
                progress(count, len(pending), client.usage)
        # A partial batch is resumable but can never be selected by a query.
        with closing(Collection(root)) as current:
            if Snapshot(current, verify_sources=True).signature != snap.signature:
                raise CloudError("建库期间研究型学习集发生变化，未发布。已完成的批次可复用。")
            _, updated = _load(path, snap)
            if len(updated) != len(snap.texts):
                raise CloudError("未通过逐条校验，未发布。")
            with target:
                target.execute("INSERT OR REPLACE INTO published VALUES (1,?,?)", (SCHEMA, snap.signature))
    return {**snap.summary(), "就绪": True, "新增向量": count, "用量": client.usage}


class QwenVectors:
    """Read-only view. Use the main database only to obtain filtered join identifiers."""

    def __init__(self, lib, client):
        snap = Snapshot(lib)
        ready, self.rows = _load(file_for(lib.root), snap)
        if not ready:
            raise CloudError("本地千问索引未就绪或已过期。请先执行 cloud plan 或改用本地检索。")
        self.by_id = snap.by_id
        self.db = lib.db
        self.encoder = self
        self.client = client
        self.backend = ExactSearch()

    def query(self, text):
        return self.client.embed([text], query=True)

    def nearest(self, query, field, candidates, params, limit):
        if field not in ("content_id", "intent_id"):
            raise ValueError("未知向量列")
        sql = f"SELECT DISTINCT u.{field} {candidates} ORDER BY u.{field}"

        def blocks():
            for batch in batched(self.db.execute(sql, params), 1024):
                ids = [r[0] for r in batch]
                mat = np.stack([self.rows[self.by_id[i]] for i in ids])
                yield ids, mat

        return self.backend.nearest(blocks(), query, limit)
