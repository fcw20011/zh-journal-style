"""Versioned reading notes. Same SQLite snapshot, PDF identity and FTS/vector lifecycle as the corpus."""

from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path
import csv
import hashlib
import json
import re

from collection import Collection, ACTIVE, SELECT_ROW, decode
from corpus import sha
from figures import INDEX as FIGURES, CAPTION
from ingest import JOURNAL, RESEARCH
from releases import active_rules, dumps, members, publish, writer

REFS = Path(__file__).resolve().parents[1] / "references"
PACK = REFS / "reading-v3.json"
EXPERIMENTS = REFS / "experiment-cases.json"
LABEL = "实刊对读-3"
SECTIONS = ("摘要", "引言", "方法", "实验", "结论")


def published(lib, kind=None, paper=None):
    """Only notes present in this transaction. Never infer membership from release ID."""
    cond = " WHERE u.manual=1 AND json_extract(u.data,'$.package')=?"
    params = [LABEL]
    if kind:
        cond += " AND u.kind=?"
        params.append(kind)
    if paper:
        cond += " AND u.paper=?"
        params.append(paper)
    for row in lib.db.execute(SELECT_ROW + ACTIVE + cond + " ORDER BY u.uid", params):
        yield decode(row)


def _records(lib, docs):
    rows = defaultdict(lambda: defaultdict(list))
    for u in lib.excerpts():
        if u["kind"] == "原文" and u["paper"] in docs:
            rows[u["paper"]][u["section"]].append(u)
    for paper in rows.values():
        for sec in paper.values():
            sec.sort(key=lambda r: (r["first"], r.get("block") or 0, r["uid"]))
    return rows


def _source_label(flag, number):
    return re.compile(r"(?<![图表])" + flag + r"\s*" + str(number) + r"(?!\d)")


def _figure_links(rows, number, page):
    pattern = _source_label("图", number)
    match = [r for sec in rows.values() for r in sec if pattern.search(r["text"])]
    return [r["uid"] for r in sorted(match, key=lambda r: (abs(r["first"] - page), r["uid"]))[:2]]


def _guide_pages(guide):
    pages = []
    for s in (guide.get("起点", ""), guide.get("对照", "")):
        for a, b in re.findall(r"第\s*(\d+)(?:[–—-](\d+))?\s*页", s):
            pages.extend(range(int(a), int(b or a) + 1))
    return set(pages)


def _outline(buckets, linked, guide):
    """Selected sources are explicit. Legacy section candidates remain labelled as such."""
    result = []
    pages = _guide_pages(guide)
    for sec in SECTIONS:
        if sec in linked:
            v = linked[sec]
            result.append(dict(section=sec, uids=v["uids"], focus=v["observation"], basis="逐段对读"))
            continue
        actual = sec
        if sec == "实验" and not buckets.get(sec) and buckets.get("理论分析"):
            actual = "理论分析"
        candidates = buckets.get(actual, [])
        if not candidates:
            result.append(dict(section=sec, uids=[], focus="无对应章节片段，需回看 PDF", basis="未定位"))
            continue

        def priority(r):
            focus = {
                "摘要": "结果|目的|提出",
                "引言": "然而|不足|为此|问题|仍然|挑战",
                "方法": "框架|阶段|如图|首先|步骤",
                "实验": "如表|如图|实验结果|对比|比较|数据集",
                "结论": "本文|未来|局限|不足|后续|下一步",
            }.get(sec, "")
            answer = {
                "摘要": "结果表明|实验表明|结果显示|实验显示|实验结果|[%％]",
                "结论": "未来|今后|下一步|仍存在|局限|后续",
            }
            return (
                bool(pages.intersection(range(r["first"], r["last"] + 1))),
                sec in answer and bool(re.search(answer[sec], r["text"])),
                bool(re.search(focus, r["text"])),
                min(len(r["text"]), 70),
            )

        candidate = max(candidates, key=priority)
        selected = [candidate]
        if sec == "结论":
            finding = next(
                (
                    r
                    for r in candidates
                    if re.search("实验表明|实验结果|结果表明|结果显示|优于|提升了", r["text"])
                ),
                None,
            )
            if finding and finding != candidate:
                selected.append(finding)
        result.append(
            dict(
                section=actual,
                uids=[r["uid"] for r in candidates if r in selected],
                focus=candidate["loc"],
                basis="按章节和页码定位的候选",
            )
        )
    return result


def _index(items, key):
    found = {}
    for r in items:
        k = key(r)
        if k in found:
            raise ValueError("重复的对读条目 " + str(k))
        found[k] = r
    return found


def _load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def compile_pack(lib):
    """Generate a bounded, content-addressed delta from the bundled, reviewed sources."""
    obj = _load(PACK)
    if (obj.get("format"), obj.get("journal"), obj.get("type")) != (1, JOURNAL, RESEARCH):
        raise ValueError("对读包类型错误")
    pack = obj["papers"]
    docs = {d["id"]: d for d in lib.documents(JOURNAL, RESEARCH) if d["id"] in pack}
    raw = _records(lib, docs)
    experiments = _index(_load(EXPERIMENTS), lambda e: e["paper"])
    with FIGURES.open(encoding="utf-8-sig", newline="") as fp:
        figure_map = _index(csv.DictReader(fp), lambda f: (f["库内编号"], int(f["图号"])))
    todo = []
    for k, d in docs.items():
        packet = pack[k]
        if d["sha256"] != packet["sha256"] or sha(lib.root / d["path"]) != d["sha256"]:
            raise ValueError("论文身份与对读包不符 " + k)
        buckets = raw[k]
        source = {r["uid"]: r for values in buckets.values() for r in values}
        if not source:
            raise ValueError("缺少原文 " + k)

        def add(slot, kind, sec, info, *, visual=None, details=None):
            captions = [info[x] for x in ("topic", "question", "observation", "advice")]
            if not all(isinstance(s, str) and s.strip() for s in captions):
                raise ValueError("缺少写作问题或样本观察 " + k)
            topic, ask, obs, tip = captions
            uids = info["uids"]
            if any(u not in source for u in uids) or (not uids and kind != "图解"):
                raise ValueError("原文缺失或不属于同篇 " + k + " " + slot)
            if kind in ("结构", "实验案例") and any(source[u]["section"] != sec for u in uids):
                raise ValueError("原文章节不符 " + k + " " + slot)
            page_nums = sorted({n for u in uids for n in range(source[u]["first"], source[u]["last"] + 1)})
            if visual:
                start, end = visual["first"], visual["last"]
                label = ("图" if kind == "图解" else "表") + str(visual["number"])
                cited = packet.get("mention_pages", {}).get(label)
                if type(cited) is not int or not 1 <= cited <= d["pages"]:
                    raise ValueError("缺少图表正文定位 " + k + label)
                visual["mention_page"] = cited
                loc = label + " · " + topic
            else:
                start, end = min(page_nums), max(page_nums)
                loc = info.get("locator") or (source[uids[0]]["loc"] if kind != "对读" else "跨章节对读")
            if not 1 <= start <= end <= d["pages"]:
                raise ValueError("页码错误 " + k + slot)
            text = "【观察】" + obs + " 【迁移】" + tip
            if info.get("limit"):
                text += " 【范围】" + info["limit"]
            row = dict(
                paper=k,
                file=d["file"],
                package=LABEL,
                slot=slot,
                kind=kind,
                section=sec,
                block=None,
                first=start,
                last=end,
                loc=loc,
                source_uids=uids,
                source_pages=page_nums,
                original_sha256=d["sha256"],
                moves=[kind, topic],
                logic=topic + " · " + ask,
                text=text,
                topic=topic,
                question=ask,
                observation=obs,
                advice=tip,
            )
            if uids:
                row["source_uid"] = uids[0]
            if visual:
                row["visual"] = visual
            if details:
                row.update(details)
            if info.get("risk"):
                row["risk"] = info["risk"]
            signature = hashlib.sha256(
                json.dumps(row, ensure_ascii=False, sort_keys=True).encode()
            ).hexdigest()[:18]
            row["uid"] = k + "-V3" + signature
            todo.append(row)

        linked = dict(packet.get("chapters", {}))
        for sec, info in linked.items():
            add("章-" + sec, "结构", sec, info)
        if linked:
            exp = experiments[k]
            if set(linked) != set(SECTIONS) - {"实验"} or exp["sha256"] != d["sha256"]:
                raise ValueError("新增论文的章节对读不完整 " + k)
            linked["实验"] = exp
            add("实验", "实验案例", "实验", exp, details={"case": exp})
        guide = packet.get("guide", {})
        trail = _outline(buckets, linked, guide)
        ids = [u for part in trail for u in part["uids"]]
        if guide:
            ask = guide["读者自检"]
            obs = guide["起点"] + "。" + guide["对照"]
            tip = "对照相应章节的原页，区分设计理由、验证结果与适用范围。"
        else:
            ask = linked["引言"]["question"] + " " + linked["实验"]["question"]
            obs = linked["引言"]["observation"] + linked["方法"]["observation"]
            tip = linked["结论"]["advice"]
        add(
            "跨章",
            "对读",
            "通用",
            dict(topic="问题到证据", question=ask, observation=obs, advice=tip, uids=ids),
            details={"trail": trail, "guide": guide},
        )
        extras = _index(packet.get("figures", []), lambda e: e["number"])
        for n, extra in extras.items():
            if (k, n) not in figure_map or int(figure_map[k, n]["PDF图题页"]) != extra["page"]:
                raise ValueError("图号或页码错误 " + k)
        for (paper, n), f in figure_map.items():
            if paper != k or not (f["精读主题"] or n in extras):
                continue
            if f["原件SHA256"] != d["sha256"]:
                raise ValueError("图示原件不匹配 " + k)
            first, last = int(f["PDF起页"]), int(f["PDF图题页"])
            info = extras.get(n)
            if info is None:
                info = dict(
                    topic=f["精读主题"],
                    question=f["读图问题"],
                    observation=f["观察"],
                    advice=f["迁移建议"],
                    uids=_figure_links(buckets, n, first),
                )
            if info["topic"] == "图文冲突":
                info = {**info, "risk": "图与文字的比较方向不一致，禁止用作结果依据。"}
            mentions = any(_source_label("图", n).search(source[u]["text"]) for u in info["uids"])
            sec = source[info["uids"][0]]["section"] if info["uids"] else "通用"
            add(
                "图-" + str(n),
                "图解",
                sec,
                info,
                visual=dict(
                    number=n,
                    first=first,
                    last=last,
                    caption=f[CAPTION],
                    shape=f["主图形"],
                    layout=f["版位"],
                    mentioned=mentions,
                    added=n in extras,
                ),
            )
        for info in packet.get("tables", []):
            n, p = info["number"], info["page"]
            if type(n) is not int or n < 1:
                raise ValueError("无效表号")
            mentions = any(_source_label("表", n).search(source[u]["text"]) for u in info["uids"])
            sec = source[info["uids"][0]]["section"]
            add("表-" + str(n), "表解", sec, info, visual=dict(number=n, first=p, last=p, mentioned=mentions))
    _index(todo, lambda row: (row["paper"], row["slot"]))
    return todo, sorted(set(pack) - set(docs))


def enrich(root, dry_run=False, strict=True):
    """One idempotent release. Never re-encode original text or silently discard local rules."""
    with closing(Collection(root)) if dry_run else writer(root) as lib:
        db, version = lib.db, lib.version
        todo, missing = compile_pack(lib)
        enabled = active_rules(db, version)
        known = {r["uid"] for r in todo}
        covered = {r["paper"] for r in todo}
        obsolete = {r["uid"] for r in published(lib) if r["paper"] in covered} - known
        additions = known - enabled
        report = {
            "预览": dry_run,
            "原版本": version,
            "有效论文数": len({r["paper"] for r in todo}),
            "跳过不在库的论文": missing,
            "对读单元": dict(Counter(r["kind"] for r in todo)),
            "新增笔记": len(additions),
            "替代旧笔记": len(obsolete),
        }
        if dry_run or not (additions or obsolete):
            return {**report, "变更": False, "版本": version}
        new = []
        for row in todo:
            hit = db.execute("SELECT data FROM units WHERE uid=?", (row["uid"],)).fetchone()
            if not hit:
                new.append(row)
            elif json.loads(hit[0]) != row:
                raise ValueError("同一编号对应多个内容 " + row["uid"])
        ids = lib.vectors.intern(new)
        for row in new:
            db.execute(
                "INSERT INTO units(uid,paper,kind,section,content_id,intent_id,data,manual) VALUES(?,?,?,?,?,?,?,1)",
                (
                    row["uid"],
                    row["paper"],
                    row["kind"],
                    row["section"],
                    ids[row["text"]],
                    ids[row["logic"]],
                    dumps(row),
                ),
            )
        result = publish(
            lib,
            members(db, version),
            members(db, version, "retired"),
            "发布实刊章节、图表和实验对读",
            strict,
            (enabled - obsolete) | known,
        )
        lib.verify()
        if not known <= {r["uid"] for r in published(lib)}:
            raise ValueError("对读索引缺少目标条目，取消发布")
        return {**report, **result}


def trail(lib, paper, *, claim=None, question="", target=None):
    row = next(published(lib, "对读", paper), None)
    if not row:
        raise ValueError("当前版本没有该论文的跨章节对读。用 learn --paper 查看候选位置。")
    if sha(lib.root / row["pdf"]) != row["original_sha256"]:
        raise ValueError("原件已变更")
    links = []
    for part in row["trail"]:
        refs = []
        for uid in part["uids"]:
            src = lib.show(uid)["记录"]
            if src["paper"] != paper or src["kind"] != "原文" or src["section"] != part["section"]:
                raise ValueError("跨章节来源异常 " + uid)
            refs.append({"编号": uid, "位置": src["loc"], "PDF页": [src["first"], src["last"]]})
        links.append({"章节": part["section"], "读法": part["focus"], "依据": part["basis"], "原文": refs})
    from claim_links import links as claim_links
    pending = [a["章节"] for a in links if not a["原文"]]
    return {
        "主张回查": claim_links(lib,paper,question,claim=claim,target=target),
        "未定位章节": pending,
        "阅读路径": "理论分析" if any(a["章节"]=="理论分析" for a in links) else "实验",
        "边界": "未定位只说明索引缺口，不能推断原文没有该章节。" if pending else "按章节定位的候选须复核。",
        "版本": lib.version,
        "论文编号": paper,
        "对读编号": row["uid"],
        "论文": row["file"],
        "原件": str(lib.root / row["pdf"]),
        "问题": row["question"],
        "核对方法": row["advice"],
        "对读指引": row["guide"],
        "章节": links,
        "范围": "按问题、设计、依据及边界回看原文。候选只供定位，不表示该段已证明主张。",
    }


def coverage(lib):
    docs = list(lib.documents(JOURNAL, RESEARCH))
    enrolled = {d["id"] for d in docs}
    records = list(published(lib))
    fields = {}
    for kind in ("结构", "实验案例", "对读", "图解", "表解"):
        subset = [r for r in records if r["kind"] == kind]
        fields[kind] = {"条数": len(subset), "论文数": len({r["paper"] for r in subset})}
    notes = {r["paper"] for r in lib.excerpts() if r["kind"] == "结构" and r["paper"] in enrolled}
    return {
        "版本": lib.version,
        "研究型论文数": len(docs),
        "结构笔记覆盖篇数": len(notes),
        "对读包记录": len(records),
        "分类": fields,
        "图表来源": {
            "正文提及页已定位": sum(bool(r.get("visual", {}).get("mention_page")) for r in records),
            "关联片段含图表号": sum(bool(r.get("visual", {}).get("mentioned")) for r in records),
            "片段不含图表号": sum(
                bool(r.get("source_uids")) and not r["visual"]["mentioned"]
                for r in records
                if r.get("visual")
            ),
            "仅定位原页": sum(not r.get("source_uids") for r in records if r.get("visual")),
        },
        "未覆盖结构笔记": sorted(enrolled - notes),
        "范围": "仅统计当前《信息安全学报》研究型学习集。结构笔记按文章去重，图表解读是选例。",
    }


def pending_notes(lib, only=None):
    """Read-only queue built from active originals. No automatic promotion."""
    docs = {d["id"]: d for d in lib.documents(JOURNAL, RESEARCH) if only is None or d["id"] in only}
    covered = {r["paper"] for r in lib.excerpts() if r["kind"] == "结构" and r["paper"] in docs}
    wanted = {k: d for k, d in docs.items() if k not in covered}
    raw = _records(lib, wanted) if wanted else {}
    hints = dict(
        zip(
            SECTIONS,
            [
                "摘要选取了哪项主要发现和条件？",
                "具体困难如何引出方案？",
                "哪一步解释了设计取舍？",
                "先写对照、趋势还是转折？哪些读数留在图表？",
                "结论有没有把现象扩大到未测范围？",
            ],
        )
    )
    results = []
    for k, doc in wanted.items():
        if sha(lib.root / doc["path"]) != doc["sha256"]:
            raise ValueError("待审原件已变更 " + k)
        items = []
        for part in _outline(raw[k], {}, {}):
            if not part["uids"]:
                continue
            s = part["section"]
            rec = lib.show(part["uids"][0])["记录"]
            cues = rec.get("moves", [])
            items.append(
                {
                    "原文编号": rec["uid"],
                    "章节": s,
                    "PDF页": [rec["first"], rec["last"]],
                    "写作问题": hints.get(s, "哪些结论依赖分析所用的假设？"),
                    "原文线索": rec["text"][:120],
                    "候选观察": "片段涉及" + "、".join(cues) if cues else "需要人工判断片段功能",
                    "图表线索": list(dict.fromkeys(re.findall(r"[图表]\s*\d+", rec["text"]))),
                }
            )
        from chart_registry import candidates
        results.append(
            {
                "待核图表目录": candidates(lib.root/doc["path"]),
                "论文编号": k,
                "原件": str(lib.root / doc["path"]),
                "文献SHA256": doc["sha256"],
                "待核笔记": items,
                "未定位章节": [sec for sec in SECTIONS if not raw[k].get(sec)],
            }
        )
    return {
        "版本": lib.version,
        "待核篇数": len(results),
        "论文": results,
        "说明": "仅按当前原文生成候选，不写规则、不修改作者偏好。回查原页和适用范围后再决定是否采纳。",
    }
