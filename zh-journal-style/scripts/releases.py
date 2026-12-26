"""Append-only documents and per-release membership. SQLite publishes a batch atomically."""
from contextlib import closing, contextmanager
import csv
import json
import sqlite3
from datetime import datetime, timezone
import hashlib
from pathlib import Path

import numpy as np

from collection import Collection, VERSION, filename
from corpus import load_json, sha, where
from ingest import JOURNAL, PARSER, RESEARCH, archive, discover, features, parse
from retrieval import DB_NAME, Library, tokens
from vectors import SCHEMA, DIMS


SCHEMA_SQL = """
CREATE TABLE state(format INTEGER, encoder TEXT, active INTEGER);
CREATE TABLE releases(id INTEGER PRIMARY KEY, parent INTEGER, created TEXT, action TEXT, checks TEXT,
                      manifest TEXT, FOREIGN KEY(parent) REFERENCES releases(id));
CREATE TABLE protected(digest TEXT PRIMARY KEY, split TEXT NOT NULL, path TEXT, baseline INTEGER);
CREATE TABLE documents(id TEXT PRIMARY KEY, digest TEXT UNIQUE, journal TEXT, category TEXT,
                       source TEXT, path TEXT, baseline INTEGER, meta TEXT);
CREATE INDEX doc_groups ON documents(journal,category);
CREATE TABLE members(version INTEGER REFERENCES releases, paper TEXT REFERENCES documents,
                     PRIMARY KEY(version,paper)) WITHOUT ROWID;
CREATE TABLE retired(version INTEGER REFERENCES releases, paper TEXT REFERENCES documents,
                     PRIMARY KEY(version,paper)) WITHOUT ROWID;
CREATE TABLE embeddings(id INTEGER PRIMARY KEY, digest TEXT UNIQUE, value BLOB NOT NULL);
CREATE TABLE units(n INTEGER PRIMARY KEY, uid TEXT UNIQUE, paper TEXT REFERENCES documents,
                   kind TEXT, section TEXT, content_id INTEGER NOT NULL REFERENCES embeddings,
                   intent_id INTEGER NOT NULL REFERENCES embeddings, data TEXT NOT NULL,
                   manual INTEGER NOT NULL DEFAULT 0);
CREATE TABLE rules(version INTEGER REFERENCES releases, uid TEXT REFERENCES units(uid),
                   PRIMARY KEY(version,uid)) WITHOUT ROWID;
CREATE INDEX by_doc ON units(paper,kind,section);
CREATE INDEX by_kind ON units(kind,paper,section);
CREATE INDEX by_text ON units(content_id);
CREATE INDEX by_intent ON units(intent_id);
CREATE VIRTUAL TABLE words USING fts5(content, intent, tokenize='unicode61', detail=column);
CREATE TABLE scanned(slot TEXT PRIMARY KEY, stamp TEXT, digest TEXT);
CREATE TABLE cases(name TEXT, suite TEXT, question TEXT, targets TEXT, PRIMARY KEY(suite,name));
"""


def dumps(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


@contextmanager
def writer(root, create=False):
    path = filename(root)
    if create:
        path.parent.mkdir(parents=True, exist_ok=True)
        # Reserve the name without replacing an existing or concurrently created DB.
        path.open("xb").close()
    try:
        with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=rw", uri=True, timeout=30)) as db:
            db.execute("PRAGMA foreign_keys=ON")
            if create:
                db.executescript("BEGIN IMMEDIATE;\n" + SCHEMA_SQL)
                db.execute("INSERT INTO state VALUES(?,?,NULL)", (VERSION, SCHEMA))
            else:
                db.execute("BEGIN IMMEDIATE")
            lib = Collection(root, db)
            lib.check_schema()
            yield lib
            db.commit()
    except BaseException:
        if create:
            path.unlink(missing_ok=True)
        raise


def insert(lib, doc, units, saved=None):
    if not units:
        raise ValueError("禁止发布空论文 " + doc["id"])
    db = lib.db
    ids = lib.vectors.intern(units, saved)
    doc["records"] = len(units)
    db.execute("INSERT INTO documents VALUES(?,?,?,?,?,?,?,?)",
               (doc["id"], doc["sha256"], doc["journal"], doc["type"], doc["source"],
                doc["path"], int(saved is not None), dumps(doc)))
    for u in units:
        if not (u["paper"] == doc["id"] and u["file"] == doc["file"]
                and 1 <= u["first"] <= u["last"] <= doc["pages"]):
            raise ValueError("记录来源或页码异常 " + u["uid"])
        db.execute("INSERT INTO units(uid,paper,kind,section,content_id,intent_id,data) VALUES(?,?,?,?,?,?,?)",
                   (u["uid"], doc["id"], u["kind"], u["section"], ids[u["text"]], ids[u["logic"]], dumps(u)))


def seed(lib):
    """One-time import, without parsing or encoding any baseline document."""
    root, db = lib.root, lib.db
    pdfs, out = where(root)
    if not (out / DB_NAME).is_file():
        if (out / "分组锁定.json").exists():
            raise ValueError("发现基准分组但缺少索引，请先恢复基准库，避免混入验证论文")
        return set()
    with closing(Library(root)) as old:
        # Compare just the frozen digest set. Extra inbox files in the legacy
        # folder are handled by sync, never by baseline migration.
        records = load_json(out/"实际分组.json")
        locked = {r["sha256"]:r for r in load_json(out/"分组锁定.json")}
        excluded = {r["sha256"] for r in load_json(out/"分组复核.json") if r["new"] == "excluded"}
        if len(records) != len(locked) or {r["sha256"] for r in records} != set(locked):
            raise ValueError("实际分组与基准清单不符")
        for r in records:
            original = locked[r["sha256"]]
            target = "excluded" if r["sha256"] in excluded else original["split"]
            if original["id"] != r["id"] or r["split"] != target or Path(r["file"]).name != r["file"]:
                raise ValueError("基准分组不一致 " + r["id"])
        if old.meta["papers"] != {r["id"]:r["sha256"] for r in records if r["split"] == "study"}:
            raise ValueError("原索引与学习集不同")
        if old.db.execute("PRAGMA quick_check").fetchone()[0] != "ok" or len(old.units) != old.meta["size"]:
            raise ValueError("旧版数据库不完整")
        meta = {d["id"]: d for d in load_json(out/"结构与句序.json")}
        by_paper = {}
        saved = {}
        if {k for k, in old.db.execute("SELECT name FROM vectors")} != {"text", "logic"}:
            raise ValueError("基准向量列缺失")
        for name, blob in old.db.execute("SELECT name,value FROM vectors"):
            mat = np.frombuffer(blob, dtype=np.float32).reshape(len(old.units), DIMS)
            for n, u in old.units.items():
                prior = saved.setdefault(u[name], mat[n-1])
                if not np.array_equal(prior, mat[n-1]):
                    raise ValueError("同一文本的基准向量不一致 " + u["uid"])
        for u in old.units.values():
            by_paper.setdefault(u["paper"], []).append(u)
        if set(by_paper) != set(old.meta["papers"]):
            raise ValueError("基准记录存在来源缺失或越界")
        for d in records:
            path = (pdfs/d["file"]).relative_to(root).as_posix()
            if d["split"] != "study":
                db.execute("INSERT INTO protected VALUES(?,?,?,1)", (d["sha256"], d["split"], path))
                continue
            rec = meta[d["id"]]
            units = by_paper[d["id"]]
            if rec["sha256"] != d["sha256"] or rec["units"] != len(units):
                raise ValueError("基准论文元数据不匹配 " + d["id"])
            doc = dict(d, journal=JOURNAL, type=RESEARCH, path=path, source=path,
                       engine=rec["engine"], pages=rec["pages"], parser="baseline-v1",
                       features=features(units), abstract_sentences=len(rec["abstract"]))
            insert(lib, doc, units, saved)
        # Preserve baseline row order even when the original annotations were appended
        # after the last document. Stable row IDs break BM25 ties deterministically.
        db.execute("UPDATE units SET n=-n")
        db.executemany("UPDATE units SET n=? WHERE uid=?", ((i, r["uid"]) for i, r in old.units.items()))
        for path, suite, qi, ti in [(root/"测试/写作检索用例.psv", "开发", 2, 3),
                                     (out/"验证问题.psv", "验证", 4, 5)]:
            with path.open(encoding="utf-8-sig") as fp:
                reader = csv.reader(fp, delimiter="|")
                next(reader)
                for row in reader:
                    db.execute("INSERT INTO cases VALUES(?,?,?,?)", (row[0], suite, row[qi], row[ti]))
        return set(by_paper)


def members(db, version, table="members"):
    return {row[0] for row in db.execute(f"SELECT paper FROM {table} WHERE version=?", (version,))}


def evaluate(lib):
    results = {}
    for name, suite, query, targets in lib.db.execute("SELECT * FROM cases ORDER BY suite,name"):
        hits = lib.search(query, top=3)
        field = "uid" if suite == "开发" else "paper"
        rank = next((i for i, r in enumerate(hits, 1) if r[field] in targets.split()), None)
        d = results.setdefault(suite, {"题数": 0, "首条": 0, "前三": 0, "未命中": []})
        d["题数"] += 1
        d["首条"] += int(rank == 1)
        d["前三"] += int(bool(rank))
        if not rank:
            d["未命中"].append(name)
    return results


def active_rules(db, version):
    return {uid for uid, in db.execute("SELECT uid FROM rules WHERE version=?", (version,))}


def publish(lib, chosen, disabled, action, strict=False, rules=None):
    db, previous = lib.db, lib.version
    old = members(db, previous)
    prior_rules = active_rules(db, previous)
    if rules is None:
        rules = prior_rules
    if chosen & disabled:
        raise ValueError("撤回和启用列表冲突")
    if previous and chosen == old and rules == prior_rules and disabled == members(db, previous, "retired"):
        return {"版本": previous, "变更": False}
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    manifest = dict(parser=PARSER, encoder=SCHEMA, added=sorted(chosen-old), removed=sorted(old-chosen),
                    rules_added=sorted(rules-prior_rules), rules_removed=sorted(prior_rules-rules))
    version = db.execute("INSERT INTO releases(parent,created,action,checks,manifest) VALUES(?,?,?,?,?)",
                         (previous, stamp, action, "{}", dumps(manifest))).lastrowid
    db.executemany("INSERT INTO members VALUES(?,?)", ((version, key) for key in sorted(chosen)))
    db.executemany("INSERT INTO retired VALUES(?,?)", ((version, key) for key in sorted(disabled)))
    db.executemany("INSERT INTO rules VALUES(?,?)", ((version, uid) for uid in sorted(rules)))
    # Only active records contribute to FTS statistics. No old document is embedded again.

    def update_fts(n, data):
        u = json.loads(data)
        db.execute("INSERT INTO words(rowid,content,intent) VALUES(?,?,?)",
                   (n, " ".join(tokens(u["text"])), " ".join(tokens(u["logic"]))))
    for key in sorted(old-chosen):
        db.execute("DELETE FROM words WHERE rowid IN (SELECT n FROM units WHERE paper=?)", (key,))
    for uid in prior_rules-rules:
        db.execute("DELETE FROM words WHERE rowid=(SELECT n FROM units WHERE uid=?)", (uid,))
    for key in sorted(chosen-old):
        for n, data in db.execute("SELECT n,data FROM units WHERE paper=? AND manual=0 ORDER BY n", (key,)):
            update_fts(n, data)
    for uid in rules:
        n, data, pid = db.execute("SELECT n,data,paper FROM units WHERE uid=?", (uid,)).fetchone()
        if pid in chosen and (pid not in old or uid not in prior_rules):
            update_fts(n, data)
    db.execute("UPDATE state SET active=?", (version,))
    lib.verify(full=False)
    checks = evaluate(lib)
    if previous:
        last = json.loads(db.execute("SELECT checks FROM releases WHERE id=?", (previous,)).fetchone()[0])
        drop = [s for s in checks if checks[s]["前三"] < last[s]["前三"] or checks[s]["首条"] < last[s]["首条"]]
        if drop:
            if strict:
                raise ValueError("检索回归下降，已取消发布 " + str(checks))
            checks["下降提醒"] = drop
    db.execute("UPDATE releases SET checks=? WHERE id=?", (dumps(checks), version))
    return {"版本": version, "变更": True, "新增": manifest["added"], "移出": manifest["removed"],
            "论文数": len(chosen), "新编码文本数": lib.vectors.encoded, "检索回归": checks}


def initialize(root):
    if filename(root).exists():
        with closing(Collection(root)) as lib:
            return {"版本": lib.version, "变更": False, "说明": "已有文献索引，使用 sync 追加"}
    with writer(root, create=True) as lib:
        chosen = seed(lib)
        result = publish(lib, chosen, set(), "初始化")
        lib.verify()
        return result


def history(lib):
    return [{"版本": v, "当前": v == lib.version, "上一版": parent, "时间": created,
             "操作": action, "检索回归": json.loads(checks), **json.loads(manifest)}
            for v, parent, created, action, checks, manifest in
            lib.db.execute("SELECT * FROM releases ORDER BY id DESC")]


def switch(root, action, key, strict=False):
    with writer(root) as lib:
        db = lib.db
        if action == "rollback":
            if not db.execute("SELECT 1 FROM releases WHERE id=?", (key,)).fetchone():
                raise ValueError("版本不存在")
            chosen, disabled = members(db, key), members(db, key, "retired")
        else:
            chosen, disabled = members(db, lib.version), members(db, lib.version, "retired")
            row = db.execute("SELECT baseline,source FROM documents WHERE id=?", (key,)).fetchone()
            if not row or row[0]:
                raise ValueError("只能撤回或恢复增量论文，基准库保持冻结")
            if action == "remove":
                if key not in chosen:
                    raise ValueError("当前版本没有该论文")
                chosen.remove(key)
                disabled.add(key)
            elif action == "restore":
                if any(d["source"] == row[1] and d["id"] != key for d in lib.documents()):
                    raise ValueError("已有同路径的其他版本，请先撤回冲突条目")
                disabled.discard(key)
                chosen.add(key)
            else:
                raise ValueError("未知操作")
        rules = active_rules(db, key) if action == "rollback" else None
        result = publish(lib, chosen, disabled, action + " " + str(key), strict, rules)
        lib.verify()
        return result


def file_digest(db, item, dry_run, rehash):
    path = item["path"]
    stat = path.stat()
    stamp = dumps([stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns])
    if not rehash:
        hit = db.execute("SELECT digest FROM scanned WHERE slot=? AND stamp=?", (item["slot"], stamp)).fetchone()
        if hit:
            return hit[0]
    digest = sha(path)
    if not dry_run:
        db.execute("INSERT OR REPLACE INTO scanned VALUES(?,?,?)", (item["slot"], stamp, digest))
    return digest


def sync(root, journal=None, paper_type=None, dry_run=False, strict=False, rehash=False):
    """Rejected PDFs are reported individually. Encoding/DB errors abort the transaction."""
    if not filename(root).exists():
        raise ValueError("请先执行 init 初始化文献索引")
    with (closing(Collection(root)) if dry_run else writer(root)) as lib:
        db = lib.db
        existing = {digest: (key, src, is_base) for key, digest, src, is_base in
                    db.execute("SELECT id,digest,source,baseline FROM documents")}
        protected = {d: split for d, split in db.execute("SELECT digest,split FROM protected")}
        frozen = {s for _, s, base in existing.values() if base}
        frozen.update(row[0] for row in db.execute("SELECT path FROM protected WHERE baseline=1"))
        active, disabled = members(db, lib.version), members(db, lib.version, "retired")
        slots = {src: key for key, src, _ in existing.values() if key in active}
        todo, skipped, rejected, reserved = [], [], [], []
        archives = []
        for item in discover(root, frozen, journal, paper_type):
            slot = item["slot"]
            try:
                digest = file_digest(db, item, dry_run, rehash)
            except OSError as exc:
                rejected.append([slot, str(exc)])
                continue
            if digest in protected:
                skipped.append([slot, "隔离样本 " + protected[digest]])
                continue
            known = existing.get(digest)
            if item["split"] != "study":
                if known:
                    rejected.append([slot, "该论文曾经入库，不能再用作独立验证"])
                    continue
                protected[digest] = item["split"]
                if not dry_run:
                    db.execute("INSERT INTO protected VALUES(?,?,?,0)", (digest, item["split"], slot))
                reserved.append(slot)
                continue
            if known:
                key, origin, _ = known
                if key in active or key in disabled or origin != slot:
                    skipped.append([slot, "已撤回 " + key if key in disabled else "重复 " + key])
                    continue
                doc = json.loads(db.execute("SELECT meta FROM documents WHERE id=?", (key,)).fetchone()[0])
                if sha(root/doc["path"]) != digest:
                    raise ValueError("历史原件校验失败 " + key)
            else:
                if not item["journal"].strip() or item["journal"] == "全部":
                    rejected.append([slot, "缺少有效期刊名"])
                    continue
                try:
                    doc, units = parse(item, digest)
                except Exception as exc:
                    # PDF readers expose several independent exception hierarchies.
                    if isinstance(exc, (MemoryError, AssertionError, TypeError, AttributeError, KeyError)):
                        raise
                    rejected.append([slot, str(exc)[:220] or type(exc).__name__])
                    continue
                key = doc["id"]
                if not dry_run:
                    insert(lib, doc, units)
                    archives.append((item["path"], doc))
                existing[digest] = (key, slot, False)
            prior = slots.get(slot)
            if prior:
                active.remove(prior)
            active.add(key)
            slots[slot] = key
            todo.append({"文件": slot, "编号": key, "期刊": doc["journal"], "类型": doc["type"], "替换": prior})
        report = {"预览": dry_run, "导入": todo, "跳过": skipped, "待复核": rejected, "新增隔离": reserved}
        if dry_run:
            return dict(report, 版本=lib.version)
        if strict and rejected:
            raise ValueError("有待复核文件，已取消本批导入 " + str(rejected))
        result = publish(lib, active, disabled, "增量导入", strict)
        for path, doc in archives:
            archive(root, doc, path.read_bytes())
        selected={r["编号"] for r in todo if r["期刊"]==JOURNAL and r["类型"]==RESEARCH}
        if selected:
            from readings import pending_notes
            report["新增论文待核笔记"]=pending_notes(lib,selected)
        return {**report, **result}


def edit_rule(root, action, value, strict=False):
    """Only an explicit editorial action can turn an observation into a rule."""
    with writer(root) as lib:
        db, version = lib.db, lib.version
        enabled = active_rules(db, version)
        if action == "add-rule":
            data = load_json(value)
            keys = ("原文编号", "主题", "读者问题", "样本观察", "写作建议")
            if (not isinstance(data, dict) or
                    any(not isinstance(data.get(k), str) or not data[k].strip() for k in keys)):
                raise ValueError("规则 JSON 须包含非空字符串 " + "、".join(keys))
            source, topic, ask, obs, advice = (data[k].strip() for k in keys)
            rec = lib.show(source)["记录"]
            if rec["kind"] != "原文":
                raise ValueError("请将规则关联到一条原文记录")
            signature = dumps([source, topic, ask, obs, advice])
            uid = rec["paper"] + "-U" + hashlib.sha256(signature.encode()).hexdigest()[:16]
            if not db.execute("SELECT 1 FROM units WHERE uid=?", (uid,)).fetchone():
                row = {k: rec[k] for k in ("paper", "file", "first", "last", "section", "loc")}
                row.update(uid=uid, kind="规则", block=None, source_uid=source,
                           moves=["规则", topic], logic=topic + " · " + ask,
                           text=f"【样本观察】{obs} 【写作建议】{advice}")
                ids = lib.vectors.intern([row])
                db.execute("""INSERT INTO units(uid,paper,kind,section,content_id,intent_id,data,manual)
                              VALUES(?,?,?,?,?,?,?,1)""",
                           (uid, rec["paper"], "规则", rec["section"], ids[row["text"]], ids[row["logic"]], dumps(row)))
            enabled.add(uid)
        else:
            uid = value
            if uid not in enabled or not db.execute("SELECT 1 FROM units WHERE uid=? AND kind='规则' AND manual=1",(uid,)).fetchone():
                raise ValueError("只能撤回当前版本中人工追加的规则")
            enabled.remove(uid)
        result = publish(lib, members(db, version), members(db, version, "retired"),
                         action + " " + uid, strict, enabled)
        return dict(result, 规则编号=uid)
