"""Local, immutable supplements to a snapshot of active research papers.

The primary SQLite library remains the sole authority on membership. No writer here
publishes an extraction as a claim or edits a manuscript, model or private profile.
"""

import csv
import hashlib
import json
import os
import re
import shutil
import tempfile
from collections import Counter
from pathlib import Path
from uuid import uuid4

from collection import ACTIVE
from corpus import sha
from ingest import JOURNAL, RESEARCH

REF = Path(__file__).resolve().parents[1] / "references"
CATALOG = REF / "figures-v2.csv"
CLAIMS = REF / "evidence-v4.json"
PLATES = REF / "plates-v4.json"
RECIPE = 1
HEX = re.compile("[0-9a-f]{64}")


def encode(record):
    return json.dumps(
        record, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def home(lib):
    return lib.root / "写作库数据" / "增强"


def docs_for(lib):
    return {d["id"]: d for d in lib.documents(JOURNAL, RESEARCH)}


def binding(lib):
    """Bind content, including notes and original text, not an increasing release number."""
    sig = hashlib.sha256()
    for key, d in sorted(docs_for(lib).items()):
        sig.update(encode([key, d["sha256"], d["pages"], d["path"]]))
    sql = "SELECT u.uid,u.data " + ACTIVE + " WHERE d.journal=? AND d.category=? ORDER BY u.uid"
    for uid, data in lib.db.execute(sql, (JOURNAL, RESEARCH)):
        sig.update(uid.encode() + b"\0" + data.encode() + b"\0")
    return {
        "corpus": sig.hexdigest(),
        "catalog": sha(CATALOG),
        "claims": sha(CLAIMS),
        "plates": sha(PLATES),
        "recipe": RECIPE,
    }


def original(lib, doc):
    path = (lib.root / doc["path"]).resolve()
    if not path.is_relative_to(lib.root.resolve()) or not path.is_file() or sha(path) != doc["sha256"]:
        raise ValueError("原件缺失或已变更 " + doc["id"])
    return path


def batch_path(lib, key):
    if not isinstance(key, str) or not HEX.fullmatch(key):
        raise ValueError("增强批次编号无效")
    folder = home(lib) / key
    if folder.resolve().parent != home(lib).resolve():
        raise ValueError("增强目录越界")
    return folder


def file_in(folder, filename):
    f = (folder / filename).resolve()
    if not f.is_relative_to(folder.resolve()):
        raise ValueError("文件不属于当前批次")
    return f


def read_batch(lib, key):
    folder = batch_path(lib, key)
    data = file_in(folder, "manifest.json").read_bytes()
    if digest(data) != key:
        raise ValueError("增强清单校验失败")
    pack = json.loads(data)
    if pack.get("binding") != binding(lib):
        raise ValueError("有效论文、原文、笔记或图目已变，请重新构建增强批次")
    return pack


def active(lib):
    """Read through a query's own transaction. A stale manifest never supplies results."""
    path = home(lib) / "current"
    if not path.is_file():
        return None, "未启用本地增强批次"
    try:
        key = path.read_text(encoding="ascii").strip()
        # A Collection pins one SQLite read transaction. Check the pointer on every
        # request, and validate the manifest bytes even for a cached transaction.
        prev = getattr(lib, "_supplement", None)
        if prev and prev[0] == key and prev[1] == lib.db.total_changes:
            data = file_in(batch_path(lib, key), "manifest.json").read_bytes()
            if digest(data) != key:
                raise ValueError("增强清单已变化")
            return prev[2], key
        pack = read_batch(lib, key)
        if lib.db.in_transaction:
            lib._supplement = (key, lib.db.total_changes, pack)
        return pack, key
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return None, "仅保留原库检索。" + str(exc)


def describe(lib, pack, key):
    if pack is None:
        return {"启用": False, "说明": key}
    return {
        "启用": True,
        "增强版": 4,
        "批次": key,
        "基础库版本": lib.version,
        "主张": len(pack["claims"]),
        "主张覆盖论文": len({x["paper"] for x in pack["claims"]}),
        "关系": dict(Counter(x["relation"] for x in pack["claims"])),
        "已核预览": len(pack["plates"]),
        "分片": sum(len(x["parts"]) for x in pack["plates"]),
        "校正图数": sum(any(u["adjusted"] for u in x["parts"]) for x in pack["plates"]),
        "新增图表": len(pack["approved"]),
        "批次图册": str(batch_path(lib, key) / "index.html") if pack["plates"] else None,
        "范围": "仅供本地对读，稿件中的比较和读数仍须回查作者原始材料。",
    }


def validate_claims(lib, docs, *, source=None):
    from readings import published

    notes = {r["uid"]: r for r in published(lib) if r["kind"] in ("图解", "表解")}
    checked = []
    seen = set()
    for row in json.loads((source or CLAIMS).read_text("utf-8"))["claims"]:
        paper = row["paper"]
        if paper not in docs or docs[paper]["sha256"] != row["sha"]:
            continue
        v = notes.get(row["visual_uid"])
        if source is not None and "table" in row:
            # Supplementary table records bind directly to a reviewed PDF
            # region and source excerpts, without adding anything to SQLite.
            t = row["table"]
            if (not re.fullmatch(r"表[1-9]\d{0,2}", row["target"]) or not t["caption"] or not t["topic"]
                    or row["visual_uid"] != paper + "-V5-T" + row["target"][1:]
                    or not 1 <= t["mention"] <= docs[paper]["pages"]
                    or not 1 <= row["page"] <= docs[paper]["pages"]
                    or not valid_box(row["region"]) or v is not None):
                raise ValueError("独立表格核对记录无效 " + row["id"])
            v = {"paper": paper, "kind": "表解", "original_sha256": row["sha"],
                 "visual": {"number": int(row["target"][1:]), "first": row["page"]}}
        if not v:  # v2, or a deliberate removal
            continue
        if (
            v["paper"] != paper
            or v["original_sha256"] != row["sha"]
            or v["kind"][0] + str(v["visual"]["number"]) != row["target"]
            or v["visual"]["first"] != row["page"]
            or row["id"] in seen
        ):
            raise ValueError("图表关联错误 " + row["id"])
        if not row["sources"] or not all(
            row.get(k) for k in ("condition", "limit", "question", "claim", "part", "observed", "advice")
        ):
            raise ValueError("主张证据不完整")
        if row["relation"] not in {"支持", "限制", "冲突", "待核"} or (
            v.get("risk") and row["relation"] != "冲突"
        ):
            raise ValueError("冲突或证据状态异常 " + row["id"])
        for src in row["sources"]:
            u = lib.show(src["uid"])["记录"]
            if (
                u["paper"] != paper
                or u["kind"] != "原文"
                or u["section"] != src["section"]
                or [u["first"], u["last"]] != src["pages"]
                or digest(u["text"].encode()) != src["digest"]
            ):
                raise ValueError("关联原文有变，须复核 " + src["uid"])
        seen.add(row["id"])
        checked.append(row)
    return checked


def valid_box(box):
    return (
        isinstance(box, list)
        and len(box) == 4
        and all(type(x) in (int, float) for x in box)
        and 0 <= box[0] < box[2] <= 1
        and 0 <= box[1] < box[3] <= 1
    )


def render_plates(lib, docs, folder):
    import pdfplumber
    from importlib.metadata import version

    seed = json.loads(PLATES.read_text("utf-8"))
    with CATALOG.open(encoding="utf-8-sig", newline="") as f:
        rows = {(r["库内编号"], int(r["图号"])): r for r in csv.DictReader(f)}
    used = set()
    checked = []
    index = 0
    (folder / "plates").mkdir()
    for obj in seed["plates"]:
        p, n = obj["paper"], obj["number"]
        if p not in docs or docs[p]["sha256"] != obj["sha"]:
            continue
        r = rows[p, n]
        pages = list(range(int(r["PDF起页"]), int(r["PDF图题页"]) + 1))
        if (
            (p, n) in used
            or obj["sha"] != r["原件SHA256"]
            or [v["page"] for v in obj["parts"]] != pages
            or not 1 <= pages[0] <= pages[-1] <= docs[p]["pages"]
        ):
            raise ValueError("图号、页码或跨页分片不一致")
        used.add((p, n))
        record = dict(
            obj,
            parts=[],
            title=r["中文图题（检索用）"],
            author=r["第一作者"],
            shape=r["主图形"],
            layout=r["版位"],
            pdf=docs[p]["path"],
        )
        with pdfplumber.open(lib.root / docs[p]["path"]) as pdf:
            for order, part in enumerate(obj["parts"], 1):
                page = pdf.pages[part["page"] - 1]
                if not valid_box(part["bbox"]) or page.rotation != part["rotation"]:
                    raise ValueError("裁切边界或旋转方向异常")
                im = page.to_image(resolution=seed["resolution"], antialias=True).original.convert("RGB")
                bounds = tuple(round(a * z) for a, z in zip(im.size * 2, part["bbox"]))
                crop = im.crop(bounds)
                if list(crop.size) != part["size"] or digest(crop.tobytes()) != part["pixels"]:
                    raise ValueError(f"{p} 图 {n} 渲染与已核样本不符，需复核。可用 --text-only")
                index += 1
                f = folder / "plates" / f"{index:03d}.png"
                crop.save(f)
                record["parts"].append(dict(part, order=order, path="plates/" + f.name, file_sha=sha(f)))
                page.close()
        checked.append(record)
    return checked, {
        "engine": {name: version(name) for name in seed["engine"]},
        "resolution": seed["resolution"],
    }


def build(lib, *, text_only=False, approved=None):
    from chart_registry import registrations
    from gallery import gallery

    target = home(lib)
    if not target.resolve().is_relative_to(lib.root.resolve()):
        raise ValueError("增强路径不能指向库外")
    target.mkdir(parents=True, exist_ok=True)
    # Inherit the library ACL on Windows, including sandbox identities.
    staging = target / (".building-" + uuid4().hex)
    staging.mkdir()
    try:
        docs = docs_for(lib)
        for d in docs.values():
            original(lib, d)
        claims = validate_claims(lib, docs)
        extra = registrations(lib, docs, approved)
        plates, render = ([], {}) if text_only else render_plates(lib, docs, staging)
        if not (claims or plates or extra):
            raise ValueError("没有可使用的已核材料，原库保持不变")
        index = staging / "index.html"
        index.write_text(gallery(plates, claims), encoding="utf-8", newline="\n")
        pack = dict(
            binding=binding(lib),
            schema=4,
            primary_format=2,
            claims=claims,
            plates=plates,
            approved=extra,
            renderer=render,
            gallery=sha(index),
        )
        data = encode(pack)
        key = digest(data)
        (staging / "manifest.json").write_bytes(data)
        folder = batch_path(lib, key)
        if not folder.exists():
            staging.rename(folder)
        info = verify(lib, key)
        return {
            **info,
            "启用": active(lib)[1] == key,
            "说明": "已构建并核验。使用 enhance --use 批次号 切换。",
        }
    finally:
        if (
            staging.is_dir()
            and staging.parent.resolve() == target.resolve()
            and staging.name.startswith(".building-")
        ):
            shutil.rmtree(staging)


def verify(lib, key):
    pack = read_batch(lib, key)
    folder = batch_path(lib, key)
    docs = docs_for(lib)
    for doc in docs.values():
        original(lib, doc)
    if pack["claims"] != validate_claims(lib, docs):
        raise ValueError("主张与当前对读材料不一致")
    for plate in pack["plates"]:
        if docs[plate["paper"]]["sha256"] != plate["sha"]:
            raise ValueError("预览对应的原件已经改变")
        for part in plate["parts"]:
            if sha(file_in(folder, part["path"])) != part["file_sha"]:
                raise ValueError("单图预览校验失败 " + part["path"])
    if sha(file_in(folder, "index.html")) != pack["gallery"]:
        raise ValueError("本地批次图册已变化")
    return {**describe(lib, pack, key), "核验": "通过", "启用": active(lib)[1] == key}


def switch(lib, key):
    info = verify(lib, key) if key else {"启用": False}
    dest = home(lib) / "current"
    if key:
        with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as f:
            f.write(key.encode("ascii"))
            f.flush()
            os.fsync(f.fileno())
        tmp = Path(f.name)
        try:
            os.replace(tmp, dest)
        finally:
            tmp.unlink(missing_ok=True)
        info["启用"] = True
    else:
        dest.unlink(missing_ok=True)
    return info


def attach_plates(lib, items):
    pack, key = active(lib)
    refs = {(p["paper"], p["number"]): p for p in pack["plates"]} if pack else {}
    for h in items:
        p = refs.get((h["编号"], h["图号"]))
        if not p:
            h["预览状态"] = "仅原页" if pack else key
            continue
        try:
            parts = []
            for s in p["parts"]:
                file = file_in(batch_path(lib, key), s["path"])
                if sha(file) != s["file_sha"]:
                    raise ValueError("图像校验失败")
                parts.append(
                    {
                        "顺序": s["order"],
                        "PDF页": s["page"],
                        "路径": str(file),
                        "归一化边界": s["bbox"],
                        "分片SHA256": s["file_sha"],
                    }
                )
            if [s["PDF页"] for s in parts] != h["PDF页"] or not parts:
                raise ValueError("跨页分片不完整")
            h["预览状态"] = "原页已核"
            h["预览"] = parts
        except (OSError, ValueError):
            h["预览状态"] = "预览校验失败，已退回原页，跨页图不返回残片"
    return describe(lib, pack, key)
