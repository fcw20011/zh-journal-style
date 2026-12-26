"""An inbox is a source of additions. Missing inbox files never imply deletion."""
import hashlib
import os
import re
from collections import Counter
from uuid import uuid4

from corpus import CONTEXT, NOISE, chunks, cues, sha
from papers import compact, cue, extract, read_pdf, sentences

KINDS = ("笔记", "结构", "精读", "证据", "规则", "原文", "全部", "章节笔记", "实验案例", "图解", "表解", "对读", "全部笔记")
JOURNAL = "信息安全学报"
RESEARCH = "研究型"
TYPES = (RESEARCH, "综述", "其他")
ALIASES = {"研究": RESEARCH, "研究型论文": RESEARCH, "综述型": "综述", "综述型论文": "综述"}
RESERVED = {"验证集": "validation", "排除": "excluded", "排除集": "excluded"}
PARSER = "cn-layout-v2.1"
FEATURES = {
    "本文": r"本文", "本节": r"本节", "本小节": r"本小节", "我们": r"我们",
    "分项编号": r"[（(]\s*[1-9]\d?\s*[）)]",
    "图表指引": r"[图表]\s*\d+", "附录指引": r"附录",
    "缩写括注": r"[（(][^（）()]{0,65}\b[A-Z][A-Z0-9-]{1,12}\s*[）)]",
}


def features(units):
    """Count only extracted excerpts. Do not infer journal policy from counts."""
    result = {}
    for unit in units:
        if unit["kind"] != "原文":
            continue
        for name, pattern in FEATURES.items():
            count = len(re.findall(pattern, unit["text"]))
            if count:
                row = result.setdefault(name, dict(count=0, uid=unit["uid"], page=unit["first"]))
                row["count"] += count
    return result


def discover(root, frozen, journal=None, paper_type=None):
    """Yield files deterministically. Explicit holdouts take priority over copies."""
    inbox = root / "待导入"
    old = root / JOURNAL / "论文PDF"
    files = []
    for base in (inbox, old):
        if not base.exists():
            continue
        paths = base.rglob("*") if base == inbox else base.iterdir()
        for path in paths:
            if path.suffix.lower() != ".pdf" or not path.is_file():
                continue
            if path.is_symlink() or not path.resolve().is_relative_to(base.resolve()):
                continue
            slot = path.relative_to(root).as_posix()
            folders = path.relative_to(base).parts[:-1]
            split = RESERVED.get(folders[0], "study") if folders else "study"
            if split != "study":
                folders = folders[1:]
            name = journal or (folders[0] if folders else JOURNAL)
            style = paper_type or (folders[1] if len(folders) >= 2 else "自动")
            style = ALIASES.get(style, style)
            if base == old:
                name, style = JOURNAL, "自动"
            files.append(dict(path=path, slot=slot, journal=name, style=style, split=split))
    for item in sorted(files, key=lambda d: (d["split"] == "study", d["slot"])):
        # Locked baseline files were already verified during migration. A changed
        # file in a locked slot is a baseline error, never a new study sample.
        if item["slot"] in frozen:
            continue
        yield item


def classify(style, name, rows):
    abstract = "".join(r["text"] for r in rows if r["section"] == "摘要")
    review = (re.search(r"综述|研究进展|研究述评|研究现状与展望", name)
              or re.search(r"(?:本文|本研究|文章).{0,16}(?:综述|系统梳理了|系统回顾了|系统性回顾)", abstract))
    if style == RESEARCH and review:
        raise ValueError("标为研究型，但题名或摘要提示综述，请复核分类")
    if style in TYPES:
        return style
    if style != "自动":
        raise ValueError("论文类型应为研究型、综述或其他")
    if review:
        return "综述"
    if (re.search(r"提出|设计|构建|实现|证明|建立|给出", abstract)
            and (any(r["section"] in ("方法", "实验", "理论分析") for r in rows)
                 or re.search(r"实验|结果表明|验证|证明", abstract))):
        return RESEARCH
    raise ValueError("类型不明确，请放入 待导入/期刊名/研究型、综述 或 其他 子目录")


def excerpts(row):
    parts = list(chunks(row))
    if parts:
        yield from parts
        return
    # Short, self-contained sentences are common in step lists and conclusions.
    for sentence in sentences(row["text"]):
        if (8 <= len(compact(sentence)) < 24 and sentence.endswith(("。", "！", "？"))
                and not NOISE.search(sentence) and len(re.findall("[一-龥]", sentence)) >= 8):
            moves = [k for k in [cue(sentence), *cues(sentence)] if k != "待判定"]
            yield sentence, list(dict.fromkeys(moves))


def parse(item, digest):
    data = item["path"].read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("读取时原件有变化，请重试")
    pages, engine = read_pdf(data)
    if not pages:
        raise ValueError("PDF 未提取到页面")
    rows = extract(pages, journal=item["journal"] == JOURNAL)
    sections = {r["section"] for r in rows}
    if item["journal"] == JOURNAL and not {"摘要", "引言", "结论"} <= sections:
        general = extract(pages)
        if len({r["section"] for r in general}) >= len(sections):
            rows = general
    if not rows or not any(r["section"] != "摘要" for r in rows):
        raise ValueError("没有可识别的中文正文，请复核扫描件、文字层或章节标题")
    key = "P" + digest[:16]
    filename = item["path"].name
    kind = classify(item["style"], filename, rows)
    units, seen = [], set()
    first = {}
    for i, r in enumerate(rows, 1):
        sec = r["section"]
        context = CONTEXT.get(sec, "说明正文内容及其与研究问题的关系")
        for text, moves in excerpts(r):
            if compact(text) in seen:
                continue
            seen.add(compact(text))
            first.setdefault(sec, (r["first"], r["heading"]))
            units.append(dict(uid=f"{key}-{len(units)+1:04d}", paper=key, section=sec,
                              file=filename, first=r["first"], last=r["last"], loc=r["heading"],
                              kind="原文", block=i, text=text, moves=moves,
                              logic=f"{sec} {context}。" + "、".join(moves)))
    if not units:
        raise ValueError("正文片段过短或噪声过多，请复核 PDF")
    feats = features(units)
    counts = Counter(move for u in units for move in u["moves"])
    for page, page_lines in enumerate(pages, 1):
        for line in page_lines:
            if re.match(r"^\d{1,2}[.．]\d{1,2}[.．]\d{1,2}(?![.．\d])\s*[一-龥A-Za-z]", line.text) and len(line.text) < 45:
                row = feats.setdefault("疑似三级标题", dict(count=0, uid=key+"-A01", page=page))
                row["count"] += 1
    labels = list(first)
    abstract = "".join(r["text"] for r in rows if r["section"] == "摘要")
    seq = "、".join(k for k, _ in counts.most_common(5))
    overview = "识别到的章节为" + "、".join(labels) + "。"
    if seq:
        overview += "片段中的主要写作功能包括" + seq + "。"
    if feats:
        overview += "可回查的表达包括" + "、".join(feats) + "。"
    units.append(dict(uid=key + "-A01", paper=key, file=filename, kind="观察", block=None,
                      first=units[0]["first"], last=units[-1]["last"], section=labels[0],
                      loc="自动提取的篇章结构", text=overview,
                      logic="章节结构与写作功能 " + seq + " " + " ".join(feats),
                      moves=["结构", *counts, *feats]))
    doc = dict(id=key, sha256=digest, file=filename, journal=item["journal"], type=kind,
               split="study", source=item["slot"], parser=PARSER, engine=engine,
               path=f"写作库数据/原件/{digest}.pdf", pages=len(pages),
               features=feats, outline=first, abstract_sentences=len(sentences(abstract)))
    return doc, units


def archive(root, doc, data):
    """An immutable PDF survives inbox rename, replacement and removal."""
    path = root / doc["path"]
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if sha(path) != doc["sha256"]:
            raise ValueError("归档文件校验失败 " + doc["id"])
        return
    tmp = path.with_suffix("." + uuid4().hex + ".building")
    try:
        tmp.write_bytes(data)
        if sha(tmp) != doc["sha256"]:
            raise ValueError("归档摘要不一致")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
