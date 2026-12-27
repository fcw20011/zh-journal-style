"""Immutable, content-checked per-paper reading indexes. No changes to the source SQLite file."""
from collections import Counter, defaultdict
import json
import os
import shutil
from uuid import uuid4

from corpus import sha
from figures import figures
import link_gallery
from page_links import collect, compact, LABEL
from papers import read_pdf
from readings import published
import supplement as v4

SCHEMA = 5
RECIPE = 2
REVIEWS = v4.REF / "evidence-v5.json"
ERRORS = (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError)


def home(lib):
    folder = lib.root / "写作库数据" / "关联"
    if not folder.resolve().is_relative_to(lib.root.resolve()) or folder.is_symlink():
        raise ValueError("关联索引目录不能指向库外")
    return folder


def directory(lib, key):
    if not isinstance(key, str) or not v4.HEX.fullmatch(key):
        raise ValueError("关联批次须为 64 位十六进制编号")
    d = home(lib) / key
    if d.resolve().parent != home(lib).resolve() or d.is_symlink():
        raise ValueError("关联批次路径异常")
    return d


def pointer(lib):
    path = home(lib) / "current"
    if path.is_symlink() or path.resolve().parent != home(lib).resolve():
        raise ValueError("关联指针路径异常")
    return path


def _checked(path, key):
    raw = path.read_bytes()
    if v4.digest(raw) != key:
        raise ValueError("关联索引指纹不符，须重新核对")
    return json.loads(raw)


def _manifest(lib, key):
    return _checked(v4.file_in(directory(lib, key), "manifest.json"), key)


def binding(lib, pack, key):
    if pack is None and (v4.home(lib) / "current").exists():
        raise ValueError("原增强批次不再适用，请先核验或停用旧增强")
    return {"recipe": RECIPE, "reviews": sha(REVIEWS), "enhancement": key if pack else None,
            "base": pack["binding"] if pack else v4.binding(lib)}


def read(lib, key):
    index = _manifest(lib, key)
    if (index["schema"] != SCHEMA or not v4.HEX.fullmatch(index.get("gallery", ""))
            or index["binding"] != binding(lib, *v4.active(lib))):
        raise ValueError("论文、笔记、图表或增强批次变化，需重新构建关联索引")
    return index


def active(lib):
    try:
        current = pointer(lib)
        if not current.is_file():
            return None, "未启用第 5 版关联索引"
        key = current.read_text("ascii").strip()
        return read(lib, key), key
    except ERRORS as exc:
        return None, "仅用原库检索。" + str(exc)


def _load(lib, key, entry):
    fingerprint = entry["digest"]
    if not v4.HEX.fullmatch(fingerprint):
        raise ValueError("论文关联指纹无效")
    return _checked(v4.file_in(directory(lib, key), fingerprint + ".json"), fingerprint)


def graph(lib, index, key, doc):
    """Return a single checked graph. Proof of the PDF is required even on a warm lookup."""
    paper = doc["id"]
    path = v4.original(lib, doc)
    g = _load(lib, key, index["papers"][paper])
    if g["paper"] != paper or g["sha"] != doc["sha256"]:
        raise ValueError("关联索引与论文不符")
    return g, path


def _reviews(lib, docs, pack):
    # Add reviewed records only to the active link edition. The old manifest
    # and its signatures remain valid, even if the new layer is disabled.
    if not pack:
        return []
    rows = v4.validate_claims(lib, docs, source=REVIEWS)
    existing = {r["id"] for r in pack["claims"]}
    for r in rows:
        if r["id"] in existing or not v4.valid_box(r.get("region")):
            raise ValueError("主张编号重复或缺少原页区域 " + r["id"])
    return rows


def _marks(docs):
    marks = {}
    for item in json.loads(REVIEWS.read_text("utf-8"))["marks"]:
        paper = item["paper"]
        if paper not in docs or docs[paper]["sha256"] != item["sha"]:
            continue
        name = "图" + str(item["number"])
        if name in marks.get(paper, {}) or not item["observed"].strip():
            raise ValueError("图面记录重复或缺少观察")
        marks.setdefault(paper, {})[name] = {"pages": item["pages"], "observed": item["observed"]}
    return marks


def add_marks(lib, rows):
    """The catalogue has already verified each available original."""
    index, _ = active(lib)
    if index:
        for h in rows:
            m = index["marks"].get(h["编号"], {}).get("图" + str(h["图号"]))
            if m and m["pages"] == h["PDF页"]:
                h["图面复核"] = m["observed"]


def _inputs(lib, docs, pack, reviewed):
    targets, units = defaultdict(dict), defaultdict(list)
    result = figures(lib, top=10**9, previews=False)
    if result["原件缺失或不符"]:
        raise ValueError("有原件缺失，不能发布关联索引")
    for h in result["结果"]:
        targets[h["编号"]]["图" + str(h["图号"])] = {
            "first": h["PDF页"][0], "last": h["PDF页"][-1], "caption": h["图题"],
            "shape": h["主图形"], "layout": h["版位"], "claims": [],
        }
    for paper, labels in _marks(docs).items():
        for name, label in labels.items():
            t = targets[paper].get(name)
            if not t or label["pages"] != list(range(t["first"], t["last"] + 1)):
                raise ValueError("图面复核与目录不一致 " + paper + name)
            t["observed"] = label["observed"]
    for item in (pack or {}).get("approved", []):
        if item["类型"] == "表":
            targets[item["论文编号"]]["表" + str(item["编号"])] = {
                "first": item["起页"], "last": item["题页"], "caption": item["题名"], "claims": [],
            }
    for row in published(lib):
        p = row["paper"]
        if p not in docs or row["kind"] not in ("图解", "表解"):
            continue
        v = row["visual"]
        name = row["kind"][0] + str(v["number"])
        t = targets[p].setdefault(name, {"first": v["first"], "last": v["last"], "claims": []})
        if (t["first"], t["last"]) != (v["first"], v["last"]) or docs[p]["sha256"] != row["original_sha256"]:
            raise ValueError("图表登记与对读原件不一致 " + p + name)
        t.update(note=row["uid"], mention=v["mention_page"], linked=row["source_uids"],
                 indexed=v["mentioned"], topic=row["topic"], question=row["question"])
    for row in reviewed:
        if "table" not in row:
            continue
        p, name = row["paper"], row["target"]
        t = row["table"]
        if name in targets[p]:
            raise ValueError("表格已由其他来源登记，请核对 " + p + name)
        targets[p][name] = {
            "first": row["page"], "last": row["page"], "caption": t["caption"], "claims": [],
            "mention": t["mention"], "topic": t["topic"], "question": row["question"],
            "note": row["visual_uid"], "review": row["id"], "linked": [s["uid"] for s in row["sources"]],
        }
    for claim in (pack or {}).get("claims", []) + reviewed:
        t = targets[claim["paper"]][claim["target"]]
        if claim["visual_uid"] != t.get("note"):
            raise ValueError("主张与图表不符 " + claim["id"])
        t["claims"].append(claim["id"])
    for u in lib.excerpts():
        if u["kind"] == "原文" and u["paper"] in docs:
            units[u["paper"]].append(u)
    for p in sorted(docs):
        records = sorted(units[p], key=lambda u: u["uid"])
        stamp = v4.digest(v4.encode([RECIPE, p, docs[p]["sha256"], targets[p], records]))
        yield p, targets[p], records, stamp


def _inspect(g, doc, targets, units):
    if g["paper"] != doc["id"] or g["sha"] != doc["sha256"] or set(g["targets"]) != set(targets):
        raise ValueError("关联论文或图表目录不符")
    stats = Counter({"论文": 1, "页数": doc["pages"], "原文片段": len(units),
                     "已定位父段": len(g["unit_parent"]), "父段": len(g["parents"])})
    by_id = {u["uid"]: u for u in units}
    for uid, pid in g["unit_parent"].items():
        u, b = by_id[uid], g["parents"][pid]
        if ((u["section"], u["first"], u["last"], u["loc"]) !=
                (b["section"], b["first"], b["last"], b["heading"]) or
                compact(b["text"]).count(compact(u["text"])) != 1):
            raise ValueError("片段不属于所指父段 " + uid)
    for name, t in g["targets"].items():
        if {k: v for k, v in t.items() if k != "anchors"} != targets[name]:
            raise ValueError("图表来源发生变化 " + name)
        stats[name[0] + "目"] += 1
        stats["图面复核"] += "observed" in t
        stats["主张与图表关系"] += len(t["claims"])
        for a in t["anchors"]:
            m = LABEL.match(a["line"], a["offset"])
            if (not m or compact(m[0]) != name or not 1 <= a["page"] <= doc["pages"]
                    or not v4.valid_box(a["line_box"])
                    or ("continuation" in a and not v4.valid_box(a["continuation"]))
                    or ("number_box" in a and not v4.valid_box(a["number_box"]))):
                raise ValueError("编号或位置与原件不符 " + name)
            if "parent" in a:
                b = g["parents"][a["parent"]]
                if (a["role"] != "正文提及" or not b["first"] <= a["page"] <= b["last"]
                        or compact(a["line"]) not in compact(b["text"])):
                    raise ValueError("图表正文所属段落异常 " + name)
            stats["页内编号"] += 1
            stats["编号框"] += "number_box" in a
        body = [a for a in t["anchors"] if a["role"] == "正文提及"]
        stats["有正文定位的图表"] += bool(body)
        if "review" in t:
            stats["新增核对表"] += 1
            stats["新表异页"] += t["first"] != t["mention"]
            if not any(a["page"] == t["mention"] and "number_box" in a for a in body):
                raise ValueError("新增表格无法定位正文 " + doc["id"] + name)
            stats["新表提及页与父段吻合"] += any(
                a["page"] == t["mention"] and "parent" in a for a in body)
        elif "note" in t:
            stats["精读图表"] += 1
            stats["异页精读"] += t["first"] != t["mention"]
            verified = [a for a in body if a["page"] == t["mention"] and "parent" in a]
            stats["精读提及页与父段吻合"] += bool(verified)
            stats["精读提及页有编号框"] += any("number_box" in a for a in verified)
            stats["原关联未含编号"] += not t["indexed"]
            stats["补回提及与父段"] += bool(verified) and not t["indexed"]
    return stats


def describe(index, key):
    if not index:
        return {"启用": False, "说明": key}
    return {"启用": True, "关联版": SCHEMA, "批次": key, "依赖增强": index["binding"]["enhancement"],
            "新增核对": len(index["reviewed"]), "主张覆盖论文": index["coverage"],
            "关系": index["relations"], **index["counts"], "范围": "研究型论文。提及与父段只供定位，主张仍以已核条件和比较位置为准。"}


def verify(lib, key):
    index = read(lib, key)
    pack, vkey = v4.active(lib)
    if pack:
        v4.verify(lib, vkey)
    docs = v4.docs_for(lib)
    if set(index["papers"]) != set(docs):
        raise ValueError("关联论文范围异常")
    reviewed = _reviews(lib, docs, pack)
    all_claims = (pack or {}).get("claims", []) + reviewed
    if (index["marks"] != _marks(docs) or index["reviewed"] != reviewed or index["relations"] != Counter(r["relation"] for r in all_claims)
            or index["coverage"] != len({r["paper"] for r in all_claims})):
        raise ValueError("原页核对记录已变化")
    counts = Counter()
    for paper, targets, units, stamp in _inputs(lib, docs, pack, reviewed):
        g, _ = graph(lib, index, key, docs[paper])
        if g["stamp"] != stamp:
            raise ValueError("索引来源变化 " + paper)
        counts.update(_inspect(g, docs[paper], targets, units))
    if dict(counts) != index["counts"] or read(lib, key) != index:
        raise ValueError("核验期间索引或统计发生变化")
    page = v4.file_in(directory(lib, key), "index.html")
    if sha(page) != index["gallery"]:
        raise ValueError("图表回读目录已变化")
    return {**describe(index, key), "回读目录": str(page), "核验": "通过", "启用": active(lib)[1] == key}


def _reuse(lib, previous, paper, stamp):
    if not previous:
        return None
    old, key = previous
    try:
        item = _load(lib, key, old["papers"][paper])
        if item["paper"] == paper and item["stamp"] == stamp:
            return item
    except ERRORS:
        pass
    return None


def build(lib, *, fresh=False):
    pack, vkey = v4.active(lib)
    index = {"schema": SCHEMA, "binding": binding(lib, pack, vkey), "papers": {}}
    if pack:
        v4.verify(lib, vkey)
    docs = v4.docs_for(lib)
    if not docs:
        raise ValueError("当前研究型学习集为空")
    index["reviewed"] = _reviews(lib, docs, pack)
    index["marks"] = _marks(docs)
    all_claims = (pack or {}).get("claims", []) + index["reviewed"]
    index["relations"] = dict(Counter(r["relation"] for r in all_claims))
    index["coverage"] = len({r["paper"] for r in all_claims})
    previous = None
    if not fresh and pointer(lib).is_file():
        try:
            old = pointer(lib).read_text("ascii").strip()
            previous = (_manifest(lib, old), old)
        except ERRORS:
            pass
    base = home(lib)
    base.mkdir(parents=True, exist_ok=True)
    scratch = base / (".building-" + uuid4().hex)
    scratch.mkdir()
    reused = 0
    counts = Counter()
    rows = []
    plates = link_gallery.previews(pack, vkey)
    try:
        for p, targets, units, stamp in _inputs(lib, docs, pack, index["reviewed"]):
            path = v4.original(lib, docs[p])
            g = _reuse(lib, previous, p, stamp)
            if g is None:
                data = path.read_bytes()
                if v4.digest(data) != docs[p]["sha256"]:
                    raise ValueError("建库时原件变化 " + p)
                pages, engine = read_pdf(data)
                if len(pages) != docs[p]["pages"]:
                    raise ValueError("提取页数不一致 " + p)
                payload = collect(data, pages, {n: dict(t) for n, t in targets.items()}, units)
                g = dict(paper=p, sha=docs[p]["sha256"], stamp=stamp, parser=engine, **payload)
            else:
                reused += 1
            counts.update(_inspect(g, docs[p], targets, units))
            data = v4.encode(g)
            entry = v4.digest(data)
            (scratch / (entry + ".json")).write_bytes(data)
            index["papers"][p] = {"digest": entry}
            rows.extend(link_gallery.entries(docs[p], g, plates))
        page = link_gallery.render(rows, all_claims)
        (scratch / "index.html").write_bytes(page)
        index["gallery"] = v4.digest(page)
        index["counts"] = dict(counts)
        data = v4.encode(index)
        key = v4.digest(data)
        if directory(lib, key).exists():
            try:
                info = verify(lib, key)
                return {**info, "复用论文": reused, "说明": "相同内容已存在，未切换。"}
            except ERRORS:
                # Keep the damaged copy for inspection. A repair never overwrites history.
                index["repair"] = uuid4().hex
                data = v4.encode(index)
                key = v4.digest(data)
        (scratch / "manifest.json").write_bytes(data)
        scratch.rename(directory(lib, key))
        return {**verify(lib, key), "复用论文": reused, "说明": "核验后用 links --use 批次号切换。"}
    finally:
        if (scratch.is_dir() and not scratch.is_symlink() and scratch.resolve().parent == base.resolve()
                and scratch.name.startswith(".building-")):
            shutil.rmtree(scratch)


def switch(lib, key):
    current = pointer(lib)
    if key is None:
        current.unlink(missing_ok=True)
        return {"启用": False, "说明": "已停用关联索引，保留全部历史和原增强批次。"}
    report = verify(lib, key)
    tmp = current.with_name(".next-" + uuid4().hex)
    try:
        with tmp.open("xb") as f:
            f.write(key.encode("ascii"))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, current)
    finally:
        tmp.unlink(missing_ok=True)
    return {**report, "启用": True}


def status(lib, full=False):
    index, key = active(lib)
    if not index:
        return describe(index, key)
    if full:
        return verify(lib, key)
    return {**describe(index, key), "回读目录": str(directory(lib, key) / "index.html")}
