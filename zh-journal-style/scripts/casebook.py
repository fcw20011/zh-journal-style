"""Read-only, edition-aware links between writing questions, notes, text and figures."""

import json
import re
from collections import defaultdict
from statistics import median
from pathlib import Path

from corpus import sha
from figures import figures
from ingest import JOURNAL, RESEARCH
from retrieval import tokens

CARDS = Path(__file__).resolve().parents[1] / "references" / "experiment-cases.json"
PLOTS = {
    "框架与流程": ("架构图", "框架图", "流程图", "结构图", "图标", "框内", "连线", "模块图"),
    "折线与波形": ("折线图", "曲线图", "波形图", "趋势图"),
    "柱条与直方图": ("柱状图", "条形图", "直方图"),
    "场景与装置": ("场景图", "实物图", "装置图", "实验布置"),
}
KEYS = ("图标", "箭头", "语谱图", "热图", "热力图", "灰度", "图例", "散点", "消融", "箱线图", "波形")
# Source section and applicability serve different purposes. Do not relabel the source.
INTENTS = {
    "引言": ("开篇", "研究问题", "引言", "研究动机", "背景太长"),
    "实验": (
        "消融",
        "实验",
        "配置",
        "开销",
        "数据集",
        "对比结果",
        "读数",
        "达标",
        "饱和",
        "报数",
        "表格",
        "指标",
        "漏检",
        "样本量",
        "耗时",
        "误差线",
    ),
    "摘要": ("摘要",),
    "结论": ("结论", "展望"),
    "方法": ("设计原理", "方法段"),
}
SUGGEST = {
    "摘要": ("报告结果", "提出方法"),
    "引言": ("研究不足", "贡献"),
    "方法": ("解释原因", "论证过渡"),
    "实验": ("解释结果", "代价", "统计口径", "比较基准"),
    "讨论": ("研究不足", "解释原因"),
    "结论": ("后续工作", "报告结果"),
}


def active_cards(lib, paper=None):
    """An annotation may follow its exact source to later releases, never to a replacement."""
    docs = {d["id"]: d for d in lib.documents(JOURNAL, RESEARCH)}
    for c in json.loads(CARDS.read_text(encoding="utf-8")):
        key = c["paper"]
        if key not in docs or (paper and paper != key):
            continue
        doc = docs[key]
        path = lib.root / doc["path"]
        if doc["sha256"] != c["sha256"] or not path.is_file() or sha(path) != c["sha256"]:
            continue
        if not c["uids"] or not c["pages"] or not all(1 <= n <= doc["pages"] for n in c["pages"]):
            continue
        try:
            sources = [lib.show(u)["记录"] for u in c["uids"]]
        except KeyError:
            continue
        if all(
            r["paper"] == key
            and r["kind"] == "原文"
            and r["section"] == "实验"
            and any(r["first"] <= n <= r["last"] for n in c["pages"])
            for r in sources
        ):
            yield {**c, "原件": str(path), "原文章节": sorted({r["section"] for r in sources})}


def reading_plan(sections):
    """Observed cues and page anchors, with no automatic promotion to author rules."""
    plan = {}
    for section, rows in sections.items():
        ordered = sorted(rows, key=lambda r: (r["first"], r.get("block") or 0, r["uid"]))
        anchors = {}
        for u in ordered:
            for tag in u["moves"]:
                if tag not in anchors:
                    anchors[tag] = [u["uid"], u["first"]]
        plan[section] = {
            "首段编号": ordered[0]["uid"],
            "末段编号": ordered[-1]["uid"],
            "功能首次出现": anchors,
            "含数字片段数": sum(bool(re.search(r"\d", u["text"])) for u in rows),
        }
    return plan


def learn(lib, paper=None):
    """Propose reading targets, never publish rules or claim that a person read them."""
    docs = {d["id"]: d for d in lib.documents(JOURNAL, RESEARCH) if not paper or d["id"] == paper}
    if paper and not docs:
        raise ValueError("当前研究型学习集中没有此论文")
    by_paper = defaultdict(lambda: defaultdict(list))
    notes = defaultdict(list)
    for r in lib.excerpts():
        if r["paper"] in docs and r["kind"] not in ("原文", "观察"):
            notes[r["paper"]].append(r)
        if r["paper"] in docs and r["kind"] == "原文":
            by_paper[r["paper"]][r["section"]].append(r)
    cards = {c["paper"]: c for c in active_cards(lib, paper)}
    report = []
    for key, doc in docs.items():
        sections = by_paper[key]
        item = {
            "编号": key,
            "论文": doc["file"],
            "章节片段数": {k: len(v) for k, v in sections.items()},
            "实验案例主题": cards.get(key, {}).get("topic"),
            "专题笔记数": len(notes[key]),
        }
        if paper:
            path = lib.root / doc["path"]
            if not path.is_file() or sha(path) != doc["sha256"]:
                raise ValueError("原件缺失或内容已变，无法定位")
            item.update({"原件": str(path), "候选段落": [], "实验案例": cards.get(key)})
            for section, rows in sections.items():

                def relevance(r):
                    moves = set(r["moves"])
                    return (
                        len(moves.intersection(SUGGEST.get(section, ()))),
                        bool(re.search(r"[图表]\s*\d", r["text"])),
                        min(len(r["text"]), 130),
                    )

                r = max(rows, key=relevance)
                item["候选段落"].append(brief(r))
            item["写作笔记"] = [{**brief(n), "写作问题": n["logic"]} for n in notes[key]]
            item["章节对读"] = reading_plan(sections)
            rows = [r for rr in sections.values() for r in rr]
            mentions = defaultdict(list)
            for r in rows:
                for k, n in set(re.findall(r"(?<![图表])([图表])\s*(\d{1,3})(?!\d)", r["text"])):
                    mentions[k + n].append(r["uid"])
            item["正文图表指引"] = dict(mentions)
            item["表达线索"] = {
                "片段汉字数中位数": median(len(re.findall("[一-龥]", r["text"])) for r in rows)
                if rows
                else None,
                "自称出现次数": {s: sum(r["text"].count(s) for r in rows) for s in ("我们", "本文", "本节")},
            }
            item["配图"] = figures(lib, paper=key, top=5)["结果"]
            item["提示"] = (
                "章节范围和表达线索仅覆盖已入库片段。配图至多展示五幅。原件图表与入库片段分开核对。"
            )
        report.append(item)
    return {
        "库版本": lib.version,
        "范围": "当前期刊研究型学习集。原文片段仅供定位，自动观察须回查原页。",
        "篇数": len(docs),
        "实验案例篇数": len(cards),
        "论文": report,
    }


def brief(r):
    return {
        "编号": r["uid"],
        "原文章节": r["section"],
        "类型": r["kind"],
        "PDF页": [r["first"], r["last"]],
        "位置": r["loc"],
        "原件": r.get("pdf", ""),
        "片段": r["text"][:260] + ("…" if len(r["text"]) > 260 else ""),
    }


def plot_query(q):
    shape = next((k for k, terms in PLOTS.items() if any(t in q for t in terms)), "")
    if not shape and any(s in q for s in ("图中文字", "图内文字", "图里字", "遮字", "图像内文字")):
        shape = "框架与流程"
    features = [k for k in KEYS if k in q]
    if shape == "框架与流程" and "图标" not in features and re.search(
        "减字|少字|文字太多|字太多|字太密|字太挤|简化|遮字", q
    ):
        features.append("图标")
    return shape, features


def related_plots(lib, query, paper=None, top=3, number=None, cases=False):
    shape, terms = plot_query(query)
    # Prefer directly mentioned features, but retain the broader type as a fallback.
    queries = [f"{shape} {s}".strip() for s in terms] + ([shape] if shape else [])
    if not queries:
        queries = [query]
    hits, bad = {}, set()
    for term in queries:
        part = figures(lib, term, paper=paper, number=number, cases=cases, top=10000)
        bad.update(part["原件缺失或不符"])
        for h in part["结果"]:
            row = hits.setdefault((h["编号"], h["图号"]), {**h, "匹配依据": []})
            row["匹配依据"].append(term)
    for h in hits.values():
        h["特征出处"] = {
            t: [k for k in ("图题", "主要内容", "主图形", "观察", "迁移建议", "读图问题") if t in h.get(k, "")]
            for t in terms
            if t in " ".join(h["匹配依据"])
        }

    def priority(h):
        visible = sum(
            bool(set(v) & {"图题", "主要内容", "主图形", "观察"}) for v in h["特征出处"].values()
        )
        return (-visible, -len(h["匹配依据"]), "精读主题" not in h)

    ordered = sorted(hits.values(), key=priority)
    selected = ordered[:top]
    if selected:
        links = defaultdict(list)
        targets = {(h["编号"], h["图号"]) for h in selected}
        for u in lib.excerpts():
            if u["kind"] != "原文":
                continue
            for n in set(re.findall(r"图\s*([0-9]{1,3})(?!\d)", u["text"])):
                pair = (u["paper"], int(n))
                if pair in targets:
                    links[pair].append(u)
        for h in selected:
            rows = sorted(links[h["编号"], h["图号"]], key=lambda u: abs(u["first"] - h["PDF页"][0]))
            h["同篇提及该图的候选原文"] = [brief(u) for u in rows[:2]]
            # Only follow an explicit cross-reference in a curated observation.
            # Preserve the requested primary figure and never assume adjacency.
            refs = {int(n) for n in re.findall(r"图\s*(\d{1,3})(?!\d)", h.get("观察", ""))} - {h["图号"]}
            h["同篇对照图"] = []
            for n in sorted(refs):
                other = figures(lib, paper=h["编号"], number=n, cases=cases, top=1)
                bad.update(other["原件缺失或不符"])
                for match in other["结果"]:
                    h["同篇对照图"].append({k: match[k] for k in ("编号", "图号", "图题", "PDF页")})
    return {
        "当前库版本": lib.version,
        "展开关键词": queries,
        "匹配图数": len(hits),
        "匹配篇数": len({k for k, _ in hits}),
        "原件缺失或不符": sorted(bad),
        "结果": selected,
    }


# Colloquial writing questions often describe an action, without the journal term.
# Only expand the writing intent. Never turn the added terms into manuscript facts.
def writing_hints(q):
    hints = []
    if re.search("读数|表格|数字|指标|结果|数据|报数|对比方法", q) and re.search(
        "每个|每项|全[部写说列报]|都[得要需写报列]|一遍|逐[个行一项]|堆|太多|少报|罗列|复述|简写", q
    ):
        hints += ["精简报数", "表格复述"]
    if re.search("两组|分组|白天|夜间|数据集|子组", q) and re.search(
        "不同|相反|不一[样致]|反过来|例外|先升|反转", q
    ):
        hints += ["分组趋势"]
    if re.search("分母|按[句帧段]|统计对象|统计单位|语句.*帧|帧.*语句|覆盖率.*恢复率|恢复率.*覆盖率", q):
        hints += ["统计单位", "分母"]
    if re.search("参数|配置|强度|步长", q) and re.search("越大|选取|选哪|饱和|收益|代价|取舍|转折", q):
        hints += ["参数选择", "取舍"]
    return hints


def score_cards(query, cards, encoder):
    """Rank page-linked cases independently, with no chat or network dependency."""
    if not cards:
        return []
    q = set(tokens(query))
    hints = writing_hints(query)
    phrases = [c["question"] + " " + c["topic"] + " " + " ".join(c["tags"]) for c in cards]
    scores = (
        [0.0] * len(cards)
        if encoder is None
        else encoder.encode(phrases) @ encoder.query(query + " " + " ".join(hints))[0]
    )
    hits = []
    for c, phrase, score in zip(cards, phrases, scores):
        matches = q.intersection(tokens(phrase))
        direct = [t for t in c["tags"] if t.casefold() in query.casefold() and t not in ("语音", "对照")]
        inferred = sorted(set(hints) & set(c["tags"]))
        useful = matches - {
            "如何",
            "怎么",
            "能否",
            "是否",
            "怎样",
            "正文",
            "需要",
            "哪些",
            "什么",
            "实验",
            "语音",
            "对照",
        }
        if not direct and not inferred and len(useful) < 2:
            continue
        weight = (
            float(score) + min(len(useful), 6) * 0.025 + min(len(direct), 3) * 0.05 + len(inferred) * 0.09
        )
        hits.append((weight, {**c, "匹配词": direct or sorted(useful)[:5], "扩展意图": inferred}))
    return [c for _, c in sorted(hits, key=lambda h: -h[0])]


def link_notes(lib, notes, query):
    """Locate neighboring evidence from the same article without labelling it verified."""
    wanted = {n["编号"].split("-")[0] for n in notes}
    by_paper = defaultdict(list)
    for u in lib.excerpts():
        if u["kind"] == "原文" and u["paper"] in wanted:
            by_paper[u["paper"]].append(u)
    for n in notes:
        start, end = n["PDF页"]
        key = n["编号"].split("-")[0]
        same = [
            u
            for u in by_paper[key]
            if u["section"] == n["原文章节"] and u["first"] <= end and u["last"] >= start
        ]
        target = set(tokens(query + " " + n["写作问题"]))
        labels = set(re.findall(r"[图表]\d+", re.sub(r"\s", "", n["位置"])))

        def weight(u):
            anchors = set(re.findall(r"[图表]\d+", re.sub(r"\s", "", u["text"])))
            return (
                u["uid"] == n.get("关联编号"),
                len(labels & anchors),
                len(set(tokens(u["text"])) & target),
            )

        nearby = sorted(same, key=weight, reverse=True)[:2]
        n["同篇同章页内候选编号"] = [u["uid"] for u in nearby]


def examples(lib, query, section=None, paper=None, purpose="edit", top=3, mode="hybrid"):
    if purpose not in {"edit", "answer", "survey"}:
        raise ValueError("未知检索任务")
    # Soft scope for advice, strict source scope for original paragraphs.
    # A question about selecting results for an abstract should stay in that section.
    task = section or next(
        (k for k in ("摘要", "引言", "结论", "方法", "实验") if any(t in query for t in INTENTS[k])), None
    )
    if task is None and writing_hints(query):
        task = "实验"
    rank = "diverse" if purpose == "survey" else "relevance"
    papers = {d["id"] for d in lib.documents(JOURNAL, RESEARCH)}
    if paper and paper not in papers:
        raise ValueError("当前研究型学习集中没有此论文")
    notes = lib.search(query, paper=paper, top=50, rank_by="relevance", mode=mode)

    def priority(row):
        if purpose == "answer" or not task:
            return row["score"]
        applies = task == row["section"] or task in row["logic"]
        return row["score"] * (1.45 if applies else 1)

    chosen, seen = [], set()
    for r in sorted(notes, key=priority, reverse=True):
        if r["kind"] == "观察" or (rank == "diverse" and r["paper"] in seen):
            continue
        row = {**brief(r), "写作问题": r["logic"]}
        if r.get("source_uid"):
            row["关联编号"] = r["source_uid"]
        chosen.append(row)
        seen.add(r["paper"])
        if len(chosen) == top:
            break
    if purpose == "edit":
        link_notes(lib, chosen, query)
    raw = lib.search(query, section=task, paper=paper, kind="原文", top=top, rank_by=rank, mode=mode)
    shape, terms = plot_query(query)
    if purpose == "survey" and not paper:
        distinct = {}
        for row in raw:
            distinct.setdefault(row["paper"], row)
        raw = list(distinct.values())
    cards = []
    if task == "实验" or (not task and not shape):
        pool = list(active_cards(lib, paper))
        cards = score_cards(query, pool, None if mode == "bm25" else lib.vectors.encoder)[:top]
    for c in cards:
        c["对应原文"] = [brief(lib.show(uid)["记录"]) for uid in c["uids"]]
    plots = related_plots(lib, query, paper, top) if shape or (terms and "图" in query) else None
    return {
        "库版本": lib.version,
        "任务": purpose,
        "检索模式": mode,
        "适用章节": task,
        "范围": "《信息安全学报》研究型。各栏独立排序，笔记可跨章迁移，原文按所在章节筛选。范例仅用于写法。",
        "写作笔记": chosen,
        "实验对读": cards,
        "同章节原文": [brief(r) for r in raw],
        "配图": plots,
        "提示": "案例来自 PDF 文本层比对。版面、图形和精确读数须查原页。无直接依据时说明缺口。",
    }
