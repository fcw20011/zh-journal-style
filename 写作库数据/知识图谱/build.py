"""Build an offline graph of the published research corpus. No writes to the RAG databases."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from urllib.parse import quote
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True


def check(ok, hint):
    if not ok:
        raise ValueError(hint)


def read_file(name):
    return (HERE / name).read_text(encoding="utf-8-sig")


def compact(o):
    return json.dumps(o, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def encode_json(o):
    return compact(o).replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")


def choose(o, keys):
    return {k: o[k] for k in keys if o.get(k) is not None}


def rel_url(root, path):
    path = path.resolve(strict=True)
    check(path.is_relative_to(root), "图谱仅允许链接库内文件")
    return quote(Path(os.path.relpath(path, HERE)).as_posix(), safe="/-_.~")


def topic_tags(docs):
    tags, cat = {}, []
    for code, title, color, rows in json.loads(read_file("topics.json")):
        check(re.fullmatch(r"[a-z]+", code) and re.fullmatch(r"#[0-9a-fA-F]{6}", color), "主题定义无效")
        check(code not in {x["code"] for x in cat}, "主题编号重复")
        members = []
        for key, short in rows.items():
            if key not in docs:
                continue
            check(key not in tags, "同一篇论文重复归类")
            tags[key] = (code, short)
            members.append(key)
        if members:
            cat.append(dict(code=code, name=title, color=color, members=members))
    others = sorted(set(docs) - set(tags))
    if others:
        cat.append(dict(code="others", name="待归类", color="#a9bace", members=others))
        for k in others:
            tags[k] = ("others", Path(docs[k]["file"]).stem[:9])
    return cat, tags


def read_neighbours(lib, ids, article_rows):
    """One embedding family per build. Compare normalized means of original passages."""
    from qwen_index import Snapshot, _load, file_for, CloudError, MODEL
    from vectors import DIMS
    cache = None
    try:
        snap = Snapshot(lib)
        ready, rows = _load(file_for(lib.root), snap)
        if ready:
            cache = {i: rows[k] for i, k in snap.by_id.items()}
    except CloudError:
        pass
    if cache is None:
        backend = "本地 BGE"
        wanted = {vid for seq in article_rows.values() for vid in seq}
        cache = {i: np.frombuffer(v, dtype="<f4") for i, v in
                 lib.db.execute("SELECT id, value FROM embeddings") if i in wanted}
    else:
        backend = MODEL
    emb = {}
    for key in ids:
        vecs = article_rows[key]
        if not vecs:
            continue
        v = np.stack([cache[j] for j in vecs]).mean(axis=0, dtype=np.float64)
        norm = np.linalg.norm(v)
        check(v.shape == (DIMS,) and np.isfinite(norm) and norm > 1e-8, "无效论文向量 " + key)
        emb[key] = v / norm
    res = {}
    for key, v in emb.items():
        ranked = sorted(((other, float(v @ w)) for other, w in emb.items() if key != other),
                        key=lambda x: (-x[1], x[0]))
        res[key] = [[k, round(score, 5)] for k, score in ranked[:3]]
    mutual = [[a, b, score] for a, near in res.items() for b, score in near
              if a < b and a in {k for k, _ in res[b]}]
    return backend, DIMS, res, mutual


def cutout(path, row):
    """Optional local rendering of a confirmed region on the original PDF page."""
    if not row.get("region") or not shutil.which("pdftoppm"):
        return None
    import pypdfium2 as pdfium
    left, top, right, bottom = row["region"]
    # The approved attention box can end inside the final table row. Keep the bottom rule visible.
    if row["id"] == "C25" and row["paper"] == "R23":
        bottom = max(bottom, .333)
    check(0 <= left < right <= 1 and 0 <= top < bottom <= 1, "PDF 区域超出原页")
    with closing(pdfium.PdfDocument(str(path))) as doc:
        with closing(doc[row["page"] - 1]) as pg:
            width, height = pg.get_size()
    dpi = min(300, round(72 * 1140 / (width * (right - left))))
    x, y, x2, y2 = [int(k * dpi / 72) for k in (left * width, top * height, right * width, bottom * height)]
    n = str(row["page"])
    result = subprocess.run(["pdftoppm", "-f", n, "-l", n, "-singlefile", "-jpeg", "-jpegopt",
                             "quality=88,optimize=y", "-r", str(dpi), "-x", str(x), "-y", str(y),
                             "-W", str(x2-x), "-H", str(y2-y), str(path)],
                            capture_output=True, timeout=30, check=True)
    check(result.stdout.startswith(b"\xff\xd8"), "无法渲染核对区域")
    return "data:image/jpeg;base64," + base64.b64encode(result.stdout).decode("ascii")


def collect(root):
    from collection import Collection, ACTIVE
    import link_index as links
    import supplement as v4
    import qwen_index as qi

    with closing(Collection(root)) as lib:
        lib.verify(full=False)
        pack, key4 = v4.active(lib)
        idx, key5 = links.active(lib)
        check(pack and idx, "第 4 或第 5 版批次未就绪。请先核验工作库。")
        report = links.verify(lib, key5)
        check(report["核验"] == "通过" and report["启用"], "关联索引核对未通过")
        docs = {d["id"]: d for d in lib.documents(*qi.FILTER)}
        check(set(idx["papers"]) == set(docs) and docs, "研究型论文清单不匹配")
        cat, tags = topic_tags(docs)
        records, originals, parsed = {}, defaultdict(list), {}
        by_article = defaultdict(list)
        sql = "SELECT u.uid,u.paper,u.data,u.content_id " + ACTIVE + " WHERE " + qi.PUBLIC + " ORDER BY u.paper,u.uid"
        for uid, key, payload, vid in lib.db.execute(sql, qi.FILTER):
            u = json.loads(payload)
            check(key in docs and u["uid"] == uid and key == u["paper"], "条目指纹与原文索引不符")
            check(uid not in records and 1 <= u["first"] <= u["last"] <= docs[key]["pages"], "原文页码无效")
            row = choose(u, ("paper", "kind", "section", "first", "last", "loc", "text"))
            if u["kind"] == "原文":
                originals[key].append(vid)
            else:
                row["logic"] = u.get("logic", "")
                row["refs"] = list(dict.fromkeys([*u.get("source_uids", []),
                                                 *([u["source_uid"]] if u.get("source_uid") else [])]))
            records[uid] = row
            by_article[key].append(uid)
        for uid, r in records.items():
            for target in r.get("refs", []):
                check(target in records and records[target]["paper"] == r["paper"], "笔记来源不属于同篇研究论文")
        backend, dim, nearest, mutual = read_neighbours(lib, sorted(docs), originals)
        crows = list(pack["claims"]) + list(idx["reviewed"])
        claims = {}
        for row in crows:
            key, cid = row["paper"], row["id"]
            check(row["sha"] == docs[key]["sha256"] and cid not in claims, "已核主张与原件不匹配")
            obj = choose(row, ("paper", "page", "claim", "question", "target", "condition", "part", "relation",
                               "observed", "advice", "limit"))
            obj["refs"] = [v["uid"] for v in row["sources"]]
            check(all(records[x]["paper"] == key for x in obj["refs"]), "主张证据指向其他论文")
            claims[cid] = obj
        previews = {}
        for pic in pack["plates"]:
            src = pic["paper"], "图" + str(pic["number"])
            parts = []
            for part in pic["parts"]:
                image = v4.home(lib) / key4 / part["path"]
                check(sha256(image.read_bytes()).hexdigest() == part["file_sha"], "图像摘要不符")
                parts.append([part["page"], rel_url(root, image)])
            previews[src] = parts
        for row in idx["reviewed"]:
            src = row["paper"], row["target"]
            if src not in previews:
                cut = cutout(root / docs[row["paper"]]["path"], row)
                if cut:
                    previews[src] = [[row["page"], cut]]

        totals = Counter()
        for key, d in docs.items():
            g, path = links.graph(lib, idx, key5, d)
            title = Path(d["file"]).stem
            title, _, author = title.rpartition("_") if "_" in title else (title, "", "")
            targets = {}
            parents = {}
            for name, t in sorted(g["targets"].items(), key=lambda e: (e[0][0], int(e[0][1:]))):
                obj = choose(t, ("caption", "topic", "question", "first", "last", "shape", "layout",
                                 "linked", "claims", "observed", "note"))
                check(all(x in records and records[x]["paper"] == key for x in t.get("linked", [])),
                      "图表关联条目异常 " + key + name)
                for cid in obj["claims"]:
                    check((claims[cid]["paper"], claims[cid]["target"]) == (key, name), "主张绑定不一致")
                # Keep only actual body mentions, not captions, tentative labels or proximity guesses.
                body = []
                for e in t["anchors"]:
                    if e["role"] != "正文提及":
                        continue
                    part = choose(e, ("page", "line", "parent", "number_box"))
                    if "parent" in part:
                        pk = str(part["parent"])
                        parents[pk] = choose(g["parents"][pk], ("text", "section", "heading", "first", "last"))
                        part["parent"] = pk
                    body.append(part)
                obj["mentions"] = body
                if (key, name) in previews:
                    obj["previews"] = previews[key, name]
                    totals["previews"] += 1
                targets[name] = obj
                totals["figures" if name.startswith("图") else "tables"] += 1
                totals["withBody"] += bool(body)
                totals["mentions"] += len(body)
                totals["reviewedTargets"] += int("note" in t and "review" not in t)
            for uid, parent in g["unit_parent"].items():
                if uid in records and str(parent) in parents:
                    records[uid]["parent"] = str(parent)
            group, short = tags[key]
            parsed[key] = dict(title=title.replace("_", " "), author=author, short=short, topic=group,
                               pages=d["pages"], pdf=rel_url(root, Path(path)), targets=targets,
                               claims=[cid for cid, c in claims.items() if c["paper"] == key],
                               parents=parents, neighbours=nearest.get(key, []), units=by_article[key])
            totals["pages"] += d["pages"]
        for cid, c in claims.items():
            check(cid in parsed[c["paper"]]["targets"][c["target"]]["claims"], "反向主张关联丢失")
        totals.update(papers=len(parsed), claims=len(claims), texts=sum(map(len, originals.values())),
                      similar=len(mutual), notes=len(records)-sum(map(len, originals.values())))
        for key, new_key in [("图目","figures"),("表目","tables"),("原文片段","texts"),("精读图表","reviewedTargets"),("有正文定位的图表","withBody")]:
            check(idx["counts"][key] == totals[new_key], "图谱计数与 V5 不一致 " + key)
        check(v4.active(lib)[1] == key4 and links.active(lib)[1] == key5, "生成期间索引已切换，取消发布")
        meta = dict(version=lib.version, v4=key4, v5=key5, encoder=backend, dim=dim,
                    date=datetime.now().strftime("%Y-%m-%d"), counts=dict(totals),
                    gallery=rel_url(root, v4.home(lib)/key4/"index.html"),
                    catalog=rel_url(root, links.home(lib)/key5/"index.html"))
        return dict(meta=meta, topics=cat, papers=parsed, claims=claims, records=records, similar=mutual)


def vendor(name, checksum):
    raw = (HERE / "vendor" / name).read_bytes()
    check(sha256(raw).hexdigest() == checksum, "前端依赖摘要不匹配 " + name)
    return raw.decode("utf8")


def render(obj):
    tabler = vendor("tabler.min.css", "cff61f9ab4757ffdaa68a7969c7a44141bd038338c4635eb07c972fc302328bc")
    tabler = re.sub(r'@charset "UTF-8";|/\*# sourceMappingURL=[^*]+\*/', '', tabler)
    d3 = vendor("d3.min.js", "912111098ea99503a6f4967361d2bbdc9dbf58cf9c678c8e27e5b02d1a07f0c1")
    three = vendor("three.cjs", "2980c5831824f46d79a39a93feb70dd851538ce5b5480a6463883b319022c51f")
    check("</script" not in three.lower() and "require(" not in three, "Three.js 文件不是可内嵌的独立包")
    notices = "\n\n".join(read_file("vendor/" + n + "-LICENSE.txt").strip()
                          for n in ("TABLER", "BOOTSTRAP", "D3", "THREE"))
    check("*/" not in notices and "</script" not in notices.lower(), "第三方声明无效")
    template = read_file("shell.html")
    css = '@layer tabler {\n' + tabler + '\n}\n' + "\n".join(read_file(n) for n in ("atlas.css","desk.css","space.css"))
    js = "(() => {\n'use strict';\n" + "\n".join(read_file(name) for name in
            ("ui.js", "desk.js", "network.js", "space.js", "events.js")) + "\n})();"
    for token in ("__STYLE__", "__APP__", "__PAYLOAD__", "__D3__"):
        check(template.count(token) == 1, "模板占位符异常 " + token)
    vendor_js = "/*!\n" + notices + "\n*/\n" + d3
    vendor_js += "\n;const THREE = {};\n((exports) => {\n" + three + "\n})(THREE);\n"
    document = (template.replace("__STYLE__", css).replace("__D3__", vendor_js)
                .replace("__APP__", js).replace("__PAYLOAD__", encode_json(obj)))
    check(not re.search(r"(?i)\bsk-[a-z0-9_.\-]{12,}|-----BEGIN (?:RSA )?PRIVATE KEY", document), "发现疑似凭据，停止生成")
    return document


def generate(root):
    scripts = root / "zh-journal-style" / "scripts"
    check((scripts / "journal.py").is_file(), "没有找到本地写作库")
    sys.path.insert(0, str(scripts))
    obj = collect(root)
    document = render(obj)
    result = HERE / "index.html"
    check(not result.is_symlink(), "导出目标不能是符号链接")
    if result.exists():
        with result.open("rb") as fh:
            check(b"journal-graph-snapshot" in fh.read(450), "目标不是本工具生成的页面，拒绝覆盖")
    if result.exists() and result.read_text("utf-8") == document:
        status = "无变化"
    else:
        with tempfile.NamedTemporaryFile("w", encoding="utf8", newline="\n", dir=HERE,
                                         prefix="graph-", suffix=".part", delete=False) as fp:
            fp.write(document)
            temp = Path(fp.name)
        os.replace(temp, result)
        status = "已生成"
    print(compact({"结果": status, "文件": str(result), "模型": obj["meta"]["encoder"], **obj["meta"]["counts"]}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="从本机当前学习集生成论文知识图谱，不联网。")
    parser.add_argument("--root", type=Path, default=HERE.parent.parent)
    generate(parser.parse_args().root.resolve())
