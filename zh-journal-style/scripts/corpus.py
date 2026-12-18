"""Reproducible, split-aware extraction and writing notes for the local journal corpus."""
import csv
import hashlib
import json
import re
import statistics
from collections import Counter
from pathlib import Path
from urllib.parse import quote

from papers import HAN, sentences, cue, read_pdf, extract, compact

ROLES = dict(zip("背问旧标方机设果归界", "背景 问题 已有工作 目标 方案 机制 设置 结果 归纳 边界".split()))
CONTEXT = {
    "摘要": "用有限篇幅交代问题、方案和主要发现",
    "引言": "研究动机与研究问题，现有方法的局限如何引出贡献",
    "相关工作": "按同一标准组织文献比较并限定缺口",
    "问题定义": "交代适用条件、任务、假设和符号",
    "方法": "从已知现象推到设计选择，说明输入、步骤、输出和理由",
    "实验": "说明比较对象、评估条件与统计单位，解释实验结果",
    "理论分析": "区分前提、推导与适用范围，说明理论比较的依据",
    "讨论": "区分观察、推断、尚未检验的场景与后续工作",
    "结论": "回扣研究问题，明确证据所支持的结论和适用范围",
    "附录": "判断正文需要的证据和可单独复核的细节",
    "通用": "跨章节的用词、标题、层级和图表表达",
}
NOISE = re.compile(r"致谢|资助|基金项目|特别感谢|在此.{0,8}感谢|^感谢|这项工作得到|作者简介|This work was supported|收稿日期|通讯作者|@|https?://|表\s*\d+\s*续表|[\uFFFD\uE000-\uF8FF]|[□■]|[∑∈∫∂∏]|(?:[a-zA-Z]\s+){6}", re.I)
LOCK_COUNTS = {"study": 33, "validation": 8, "excluded": 18}


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save_json(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf8")


def where(root):
    journal = root / "信息安全学报"
    return journal / "论文PDF", journal / "分析结果" / "研究型论文库"


def inputs(out):
    return [out / "分组锁定.json", out / "叙述标注.psv", out.parent / "研究型论文试读" / "试读标注.json",
            out / "分组复核.json", out / "写作规则标注.psv"]


def partition(root):
    pdfs, out = where(root)
    records = load_json(inputs(out)[0])
    if Counter(r["split"] for r in records) != LOCK_COUNTS:
        raise ValueError("论文分组与本版 33/8/18 不一致，请另建版本。")
    for key in ("id", "file", "sha256"):
        if len({r[key] for r in records}) != len(records):
            raise ValueError(f"分组中出现重复的 {key}")
    for r in records:
        if (r["kind"] == "综述") != (r["split"] == "excluded") or (r["pilot"] and r["split"] != "study"):
            raise ValueError("分组冲突 " + r["id"])
    for fix in load_json(inputs(out)[3]):
        r = next((r for r in records if r["id"] == fix["id"]), None)
        if (not r or r["sha256"] != fix["sha256"] or r["split"] != "validation" or
                fix["old"] != r["split"] or fix["new"] != "excluded" or fix["kind"] != "综述"):
            raise ValueError("复核只允许将验证集中的综述移出。")
        r.update(split=fix["new"], kind=fix["kind"])
    by_hash = {}
    for file in pdfs.glob("*.pdf"):
        digest = sha(file)
        if digest in by_hash:
            raise ValueError("PDF 存在完全重复的副本 " + file.name)
        by_hash[digest] = file
    if set(by_hash) != {r["sha256"] for r in records}:
        raise ValueError("PDF 和分组锁定清单不一致。请核对增删和修改，不能将新文件自动纳入学习集。")
    return [dict(r, file=by_hash[r["sha256"]].name) for r in records]


def annotations(out, study):
    with inputs(out)[1].open(encoding="utf-8-sig") as f:
        reader = csv.reader(f, delimiter="|")
        next(reader)
        notes = {}
        for key, labels, span, ask, observe, advice, limit in reader:
            if key in notes:
                raise ValueError(key + " 多次标注")
            notes[key] = dict(roles=[ROLES[c] for c in labels], span=list(map(int, span.split("-"))),
                              ask=ask, observe=observe, advice=advice, limit=limit)
    pilots = {t["sha256"]: t for t in load_json(inputs(out)[2])["papers"]}
    if set(notes) != {r["id"] for r in study} or set(pilots) != {r["sha256"] for r in study if r["pilot"]}:
        raise ValueError("标注集合没有对应到学习集。")
    return notes, pilots


def cues(s):
    labels = []
    for label, pattern in [
        ("比较基准", r"相比|相较|优于|基线|作为对照|对比"),
        ("统计口径", r"统计|平均|占比|次数|总数|样本数|成功率|定义为|比例"),
        ("限制条件", r"条件下|未能|局限|仅限|前提|假设|有待|尚未"),
        ("解释结果", r"原因|由于|表明|可能是|这说明|这意味着"),
        ("代价", r"开销|时间|延迟|速度|耗时|计算量|内存"),
        ("论证过渡", r"为此|针对上述|在此基础上|综上|然而|因此|基于此"),
    ]:
        if re.search(pattern, s):
            labels.append(label)
    return labels


def chunks(row):
    """Retain complete sentences, grouped within an extracted paragraph. No overlap."""
    group, moves = [], []
    for s in sentences(row["text"]) + [""]:
        skip = (not s.endswith(("。", "？", "！", "?", "!")) or len(s) > 236 or
                len(HAN.findall(s)) < max(8, .51 * len(s)) or NOISE.search(s) or
                re.search(r"^[,，;；.．、]|^\s*\d\.\d\s|^[a-zA-Z]?\d+\)\s*$", s))
        if group and (skip or sum(map(len, group)) + len(s) > 220):
            text = "".join(group)
            if len(compact(text)) >= 24:
                yield text, list(dict.fromkeys([m for m in moves if m != "待判定"] + cues(text)))
            group, moves = [], []
        if not skip:
            group.append(s)
            moves.append(cue(s))


def paper_data(source, record, note, pilot):
    pages, engine = read_pdf((source / record["file"]).read_bytes())
    rows = extract(pages, journal=True)
    abstract = [r for r in rows if r["section"] == "摘要"]
    abstract_text = "".join(row["text"] for row in abstract)
    ss = sentences(abstract_text)
    key = record["id"]
    if len(ss) != len(note["roles"]) or not 1 <= note["span"][0] <= note["span"][1] <= len(ss):
        raise ValueError(f"{key} 摘要对应失败，抽出 {len(ss)} 句，标注 {len(note['roles'])} 句")
    if pilot and [s["role"] for s in pilot["sentences"]] != note["roles"]:
        raise ValueError(key + " 试读标注未对齐")
    sections, units = [], []
    for row in rows:
        if not sections or sections[-1]["title"] != row["heading"]:
            sections.append(dict(title=row["heading"], page=row["first"], section=row["section"]))
    if not {"摘要", "引言", "结论"} <= {s["section"] for s in sections}:
        raise ValueError(f"{key} 未可靠识别摘要、引言和结论，请复核 PDF 版式。")

    def unit(kind, section, start, end, loc, text, logic, moves, block=None):
        if start < 1 or end > len(pages) or end < start:
            raise ValueError("页码越界 " + key)
        units.append(dict(uid=f"{key}-{len(units)+1:03d}", paper=key, kind=kind, section=section,
                          first=start, last=end, loc=loc, text=text, logic=logic, moves=moves, block=block))

    start, end = note["span"]
    unit("结构", "摘要", abstract[0]["first"], abstract[-1]["last"], f"摘要 S{start}–S{end}",
         note["observe"] + " " + note["advice"] + " " + note["limit"],
         note["ask"] + note["advice"], ["结构", *dict.fromkeys(note["roles"][start-1:end])])
    if pilot:
        reader = pilot["reader_check"]
        sec = "方法" if pilot["id"] == "C" else "实验"
        unit("精读", sec, reader["page"], reader["page"], reader["loc"], reader["rationale"] + reader["bridge"],
             reader["ask"] + reader["focus"] + reader["test"], ["精读", reader["focus"]])
        for rule in pilot["rules"]:
            sec = rule["intent"].split(" · ")[0]
            unit("规则", "实验" if sec == "结果" else sec, rule["page"], rule["page"], rule["loc"],
                 rule["observe"] + rule["reason"] + rule["advice"] + rule["avoid"],
                 rule["intent"] + " " + rule["advice"] + rule["reason"], ["规则", rule["id"]])
        for e in pilot["evidence"]:
            sec = "方法" if e["loc"].startswith("§3") else "实验"
            unit("证据", sec, e["page"], e["page"], e["loc"], e["record"] + " " + e["boundary"],
                 e["claim"] + " " + e["boundary"], ["证据", *cues(e["record"]+e["boundary"])])
    seen = set()
    for i, row in enumerate(rows, 1):
        for text, moves in chunks(row):
            if not moves or compact(text) in seen:
                continue
            seen.add(compact(text))
            section = row["section"]
            logic = section + " " + CONTEXT[section] + "。" + "、".join(moves)
            unit("原文", section, row["first"], row["last"], row["heading"], text, logic, moves, i)
    rec = {**record, "engine": engine, "pages": len(pages), "outline": sections, "note": note,
           "abstract": ss, "abstract_page": abstract[0]["first"], "chars": len(re.sub(r"\s", "", abstract_text)),
           "units": len(units), "pilot_key": pilot["id"] if pilot else ""}
    return rec, units


def md(s):
    return s.replace("|", "｜").replace("\n", " ")


def card(rec, pilot):
    n = rec["note"]
    key = rec["id"]
    source = "../../../论文PDF/" + quote(rec["file"])
    p = rec["abstract_page"]
    lines = [f"# {key}　{n['ask']}", "",
             f"[{rec['file']}]({source}#page={p})　·　{rec['pages']} 页　·　" +
             ("网络首发" if rec["issue"] == "网络首发" else "第 " + rec["issue"] + " 期"),
             "", f"**观察**　{n['observe']} 对照 PDF 第 {p} 页摘要第 {n['span'][0]}–{n['span'][1]} 句。",
             "", "**写作时**　" + n["advice"], "", "**注意**　" + n["limit"], ""]
    if pilot:
        full = {"A":"A-语音命令识别", "B":"B-功率谱熵信号检测", "C":"C-视频隐写分析"}[pilot["id"]]
        lines += [f"[打开逐段精读、图表和改写前后对照](../../研究型论文试读/{full}.md)", "",
                  "## 从问题回查证据", ""]
        for label, desc in zip(("问题","设计","检验","边界"), pilot["reader_check"]["track"]):
            lines += [f"- **{label}**　{desc}"]
        lines.append("")
    lines += ["## 摘要如何推进", "",
              f"共 {len(rec['abstract'])} 句，去空白后 {rec['chars']} 字符。每句只记一项主要功能，短语用于回查原文。", "",
              "| 句序 | 主功能 | 句首定位 |", "|---|---|---|"]
    for i, (s, role) in enumerate(zip(rec["abstract"], n["roles"]), 1):
        lines.append(f"| S{i} | {role} | {md(s[:12])}… |")
    lines += ["", "## 正文位置", "", "| 章标题 | PDF 起页 | 检索分类 |", "|---|---:|---|"]
    for sec in rec["outline"][1:]:
        lines.append(f"| {md(sec['title'])} | [{sec['page']}]({source}#page={sec['page']}) | {sec['section']} |")
    lines += ["", "章标题和页码由版面解析得到，分栏、跨页、复杂公式可能影响定位。检索分类只作导航。"
              + ("" if pilot else "本卡覆盖摘要与章节结构，正文段落未逐段精读。"),
              "", f"原件 SHA-256　`{rec['sha256']}`"]
    return "\n".join(lines) + "\n"


def stats(records):
    series = [r["note"]["roles"] for r in records]
    counts = Counter(role for row in series for role in set(row))
    return dict(papers=len(records), pages=sum(r["pages"] for r in records),
                sentences=sum(map(len, series)), median_sentences=statistics.median(map(len, series)),
                chars_median=statistics.median(r["chars"] for r in records),
                role_coverage={label: counts[label] for label in ROLES.values()},
                starts=dict(Counter(row[0] for row in series)), ends=dict(Counter(row[-1] for row in series)),
                annotated_sections=dict(Counter(s for r in records for s in sorted({e["section"] for e in r["outline"]}))),
                early_result=[r["id"] for r in records if ("结果" in r["note"]["roles"] and "方案" in r["note"]["roles"][r["note"]["roles"].index("结果")+1:])])


def writing_rules(out, docs):
    """Keep new editorial notes separate from excerpts and preserve their existing IDs."""
    study = {d["id"]: d for d in docs}
    seen = set()
    with (out / "写作规则标注.psv").open(encoding="utf-8-sig") as f:
        rows = csv.reader(f, delimiter="|")
        if next(rows, []) != "编号|章节|页码|位置|主题|读者问题|样本观察|写作建议".split("|"):
            raise ValueError("写作规则标注表头不正确")
        for row in rows:
            if len(row) != 8 or not all(s.strip() for s in row):
                raise ValueError(f"写作规则标注第 {rows.line_num} 行字段不全")
            uid, section, page, loc, topic, ask, observation, advice = row
            key = uid.split("-")[0]
            if (not re.fullmatch(r"R\d+-W\d+", uid) or uid in seen or key not in study
                    or section not in CONTEXT or not re.fullmatch(r"\d+(-\d+)?", page)):
                raise ValueError("写作规则编号重复、来源越界或字段错误 " + uid)
            bounds = page.split("-")
            first, last = int(bounds[0]), int(bounds[-1])
            if not 1 <= first <= last <= study[key]["pages"]:
                raise ValueError("写作规则页码越界 " + uid)
            seen.add(uid)
            yield dict(uid=uid, paper=key, kind="规则", section=section, first=first, last=last,
                       loc=loc, text=f"【样本观察】{observation} 【写作建议】{advice}",
                       logic=f"{topic} · {ask}", moves=["规则", topic], block=None)


def prepare(root):
    records = partition(root)
    study = [r for r in records if r["split"] == "study"]
    source, out = where(root)
    save_json(out / "实际分组.json", records)
    notes, pilots = annotations(out, study)
    docs, units = [], []
    for rec in study:
        doc, rows = paper_data(source, rec, notes[rec["id"]], pilots.get(rec["sha256"]))
        docs.append(doc)
        units.extend(rows)
    # Append after the existing rows so previous links and neighbouring excerpts stay intact.
    extra = list(writing_rules(out, docs))
    units.extend(extra)
    by_paper = Counter(r["paper"] for r in extra)
    for doc in docs:
        doc["units"] += by_paper[doc["id"]]
    cards = out / "结构卡"
    cards.mkdir(exist_ok=True)
    for doc in docs:
        (cards / (doc["id"] + ".md")).write_text(card(doc, pilots.get(doc["sha256"])), encoding="utf8")
    save_json(out / "结构与句序.json", docs)
    save_json(out / "统计.json", stats(docs))
    summary = ["# 研究型论文写作问题索引", "", "按读者遇到的困难选例。带 ★ 的三篇另有逐段精读和图表核对。", "",
               "| 结构卡 | 读者问题 | 句数 | PDF 页数 |", "|---|---|---:|---:|"]
    for doc in docs:
        key = doc["id"]
        summary.append(f"| [{key}](结构卡/{key}.md){' ★' if doc['pilot'] else ''} | {doc['note']['ask']} | {len(doc['abstract'])} | {doc['pages']} |")
    (out / "问题索引.md").write_text("\n".join(summary) + "\n", encoding="utf8")
    return docs, units
