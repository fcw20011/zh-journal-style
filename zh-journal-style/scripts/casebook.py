"""Read-only, edition-aware links between writing questions, notes, text and figures."""

import json
import re
from edit_intent import active_text, overrides
from collections import defaultdict
from statistics import median
from pathlib import Path

from corpus import sha
from figures import figures
from ingest import JOURNAL, RESEARCH
from retrieval import tokens
from readings import published, trail
from writing_query import route, rank_notes, choose, extra_context, chapter_rows, checked_source

CARDS = Path(__file__).resolve().parents[1] / "references" / "experiment-cases.json"
PLOTS = {
    "框架与流程": ("架构图", "框架图", "流程图", "结构图", "图标", "框内", "连线", "模块图", "框图"),
    "折线与波形": ("折线图", "曲线图", "波形图", "趋势图"),
    "柱条与直方图": ("柱状图", "条形图", "直方图"),
    "场景与装置": ("场景图", "实物图", "装置图", "实验布置"),
}
KEYS = ("图标", "箭头", "语谱图", "热图", "热力图", "灰度", "图例", "散点", "消融", "箱线图", "波形")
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
    index = {r["paper"]: r for r in published(lib, "实验案例", paper)}
    enriched = bool(index) or next(published(lib, "对读", paper), None) is not None
    pool = (
        [{**r["case"], "索引编号": r["uid"]} for r in index.values()]
        if enriched
        else json.loads(CARDS.read_text(encoding="utf-8"))
    )
    for c in pool:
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
            if next(published(lib, "对读", key), None):
                item["问题到结论"] = trail(lib, key)
            item["写作笔记"] = [{**brief(n), "写作问题": n["logic"]} for n in notes[key]]
            item["章节对读"] = reading_plan(sections)
            rows = [r for rr in sections.values() for r in rr]
            mentions = defaultdict(list)
            for r in rows:
                for k, n in set(re.findall(r"(?<![图表])([图表])\s*(\d{1,3})(?!\d)", r["text"])):
                    mentions[k + n].append(r["uid"])
            item["正文图表指引"] = dict(mentions)
            from chart_registry import candidates
            item["待核图表目录"] = candidates(path)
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
        ("原文章节" if r["kind"] == "原文" else "适用章节"): r["section"],
        "类型": r["kind"],
        "PDF页": [r["first"], r["last"]],
        "位置": r["loc"],
        "原件": r.get("pdf", ""),
        "片段": r["text"][:260] + ("…" if len(r["text"]) > 260 else ""),
    }


def _visual_request(query):
    from plot_intent import parse, routes
    intent = parse(query)
    return bool(intent.requested or (intent.excluded and intent.focus) or
                (re.search("图|怎么画|画法|画在|画成", query) and routes(intent.focus)))


def plot_query(q):
    from plot_intent import parse, routes
    avoid_icons = "D-3" in overrides(q)
    intent = parse(q)
    q = intent.focus
    shape = next((k for k, terms in PLOTS.items() if any(t in q for t in terms)), "")
    if not shape:
        shape = next((k for k, pattern in (
            ("热图与矩阵", "混淆矩阵|热力图|错分|误分|分错"),
            ("样本与信号图像", "语谱图|频谱图"),
            ("散点与点图", "散点图|点图"),
            ("折线与波形", "曲线|折线|波形"),
            ("文本与界面", "界面|截图|屏幕"),
            ("场景与装置", "实物|现场照|照片|实景|现场布置|采集位置"),
        ) if re.search(pattern,q)), "")
    if not shape and any(s in q for s in ("图中文字", "图内文字", "图里字", "遮字", "图像内文字")):
        shape = "框架与流程"
    available = dict(routes(q))
    if not shape and "图标减字" in available:
        shape = "框架与流程"
    if not shape and "密度热图" in available:
        shape = "热图与矩阵"
    if not shape:
        shape = next((kind for route, kind in (
            ("时间曲线", "折线与波形"), ("分组柱", "柱条与直方图"), ("样本散点", "散点与点图"),
            ("矩阵着色", "热图与矩阵"), ("步骤流程", "框架与流程"), ("系统架构", "框架与流程"),
            ("时间顺序", "框架与流程"),
        ) if route in available), "")
    features = [k for k in KEYS if k in q]
    features += [name for name, _ in intent.requested if name not in features]
    if not shape and re.search("柱高|分组柱|柱图", q):
        shape = "柱条与直方图"
    if not shape and re.search("训练.*推理|总图|局部图|回线|迭代回路|模块关系", q):
        shape = "框架与流程"
    if re.search("图.*(相反|冲突|矛盾|不一致|反转)", q):
        features.append("图文冲突")
    if shape:
        features.extend(
            label
            for label in (
                "黑白",
                "线型",
                "推理",
                "训练",
                "语音",
                "时序",
                "局部放大",
                "迭代",
                "回路",
                "图例",
                "开销",
            )
            if label in q and label not in features
        )
    if (
        shape == "框架与流程"
        and "图标" not in features
        and not avoid_icons
        and not any(name == "图标" for name, _ in intent.excluded)
        and ("图标减字" in available or re.search("减字|少字|文字太多|字太多|字太密|字太挤|简化|遮字", q))
    ):
        features.append("图标")
    return shape, features


def related_plots(lib, query, paper=None, top=3, number=None, cases=False, mode="hybrid"):
    from plot_rank import rank_plots
    shape, terms = plot_query(query)
    result = figures(lib, paper=paper, number=number, cases=cases, top=100000, previews=False)
    bad = set(result["原件缺失或不符"])
    if query and not (paper and number is not None):
        from link_index import add_marks
        add_marks(lib, result["结果"])
    ordered, queries, status = rank_plots(
        lib, result["结果"], query, shape, terms, paper=paper, number=number, mode=mode
    )
    selected = ordered[:top]
    if selected:
        from supplement import attach_plates
        attach_plates(lib,selected)
        from reading_graph import annotate
        annotate(lib, selected, "图")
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
                    h["同篇对照图"].append({k: match[k] for k in ("编号", "图号", "图题", "PDF页", "原件", "预览", "预览状态") if k in match})
    return {
        "当前库版本": lib.version,
        "匹配说明": status,
        "展开关键词": queries,
        "匹配图数": len(ordered),
        "匹配篇数": len({h["编号"] for h in ordered}),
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
    if re.search("消融|模块|对照", q) and re.search(
        "反而|未提高|没(有)?提高|更慢|退化|下降|回落|变差|降低|不升", q
    ):
        hints += ["消融实验", "退化", "开销"]
    if re.search("指标|分母|统计|语句|帧", q) and re.search("算|口径|多少|覆盖|恢复|分母", q):
        hints += ["统计单位"]
    if re.search("运行时间|计时|耗时|时延|准备阶段|推理时间|预处理时间", q):
        hints += ["计时范围"]
    if re.search("饱和|不再提高|收益变小|收益递减|边际收益", q):
        hints += ["性能饱和"]
    if re.search("参数|配置|强度|步长|阈值", q) and re.search("越大|选取|选哪|饱和|收益|代价|取舍|转折", q):
        hints += ["参数选择", "取舍"]
    return list(dict.fromkeys(hints))


def score_cards(query, cards, encoder, indexed=None):
    """Rank page-linked cases independently, with no chat or network dependency."""
    if not cards:
        return []
    q = set(tokens(query))
    hints = writing_hints(query)
    phrases = [c["question"] + " " + c["topic"] + " " + " ".join(c["tags"]) for c in cards]
    scores = (
        [(indexed or {}).get(c["paper"], 0.0) for c in cards]
        if encoder is None
        else encoder.encode(phrases) @ encoder.query(query + " " + " ".join(hints))[0]
    )
    hits = []
    for c, phrase, score in zip(cards, phrases, scores):
        matches = q.intersection(tokens(phrase))
        if c.get("risk") and not re.search("反转|冲突|规模|图文不|矛盾|核对图|阈值附近|柱高", query):
            continue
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
        useful -= {
            "交代",
            "样交",
            "变化",
            "各项",
            "直接",
            "样写",
            "能写",
            "同的",
            "需要",
            "说明",
            "结果",
            "一个",
            "哪些",
            "每个",
            "一遍",
            "有的",
            "可以",
            "全部",
            "计的",
            "时的",
            "指标",
        }
        if not direct and not inferred and (len(useful) < 2 or (hints and len(useful) < 3)):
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
        page_rows = [u for u in by_paper[key] if u["first"] <= end and u["last"] >= start]
        n["页内候选原文章节"] = sorted({u["section"] for u in page_rows})
        same = [u for u in page_rows if u["section"] == n["适用章节"]]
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


def comparison_note(lib, matched):
    """Prefer the existing experiment note which explicitly cites the reviewed table.

    This changes the order in the writing list only for a requested comparison.
    Never convert a nearby paragraph or note into an extra support edge.
    """
    if not matched.get("比较任务") or not matched["结果"]:
        return None
    check = matched["结果"][0]
    if not check["可用于实刊结果对照"]:
        return None
    source_ids = {s["编号"] for s in check["关联原文"]}
    words = set(tokens(check["原页观察"] + check["比较位置"]))
    candidates = []
    for row in lib.excerpts():
        if (row["paper"] != check["论文编号"] or row["section"] != "实验"
                or row["kind"] not in ("实验案例", "规则") or row.get("risk")
                or not row["first"] <= check["图表页"] <= row["last"]):
            continue
        refs = set(re.findall(r"[图表]\d+", re.sub(r"\s", "", row["loc"])))
        if check["图表"] not in refs:
            continue
        anchors = source_ids.intersection(row.get("source_uids", []))
        if row.get("source_uids") and not anchors:
            continue
        overlap = len(words.intersection(tokens(row["text"])))
        candidates.append(((-len(anchors), len(refs), -overlap, row["uid"]), row))
    return min(candidates, key=lambda pair: pair[0])[1] if candidates else None


def concise(result):
    """Project a completed answer. Never change ranking, source IDs or claim limits."""
    def shorten(row):
        data = {k: v for k, v in row.items() if k not in {
            "原文回读", "段落回读", "对应原文", "同篇提及该图的候选原文", "特征出处",
            "预览", "原图表区域", "分路名次", "原件", "PDF", "sha256", "tags", "匹配词",
        }}
        for key in ("段落回读", "原文回读"):
            src = row.get(key) or {}
            meta = {k: src[k] for k in ("状态", "跨页核对", "已核主张编号", "正文提及候选页") if k in src}
            if meta:
                data[key] = meta
        if row.get("同篇对照图"):
            data["同篇对照图"] = [shorten(x) for x in row["同篇对照图"]]
        return data

    out = {k: v for k, v in result.items() if k not in {"章节案例", "通用笔记"}}
    # The merged list retains the highest ranked notes. Keep the full section
    # list addressable even if it did not win a position in that list.
    if result.get("章节案例"):
        out["章节案例编号"] = [r["编号"] for r in result["章节案例"]]
    for group in ("写作笔记", "同章节原文", "实验对读"):
        if group in out:
            out[group] = [shorten(row) for row in out[group]]
    for group in ("配图", "表格", "主张回查"):
        obj = result.get(group)
        if obj:
            out[group] = {**obj, "结果": [shorten(row) for row in obj["结果"]]}
    if result.get("同篇对照"):
        out["对照章节原文"] = {}  # already present in the paired sections below
    if result.get("分项对读"):
        out["分项对读"] = concise(result["分项对读"])
    if "库版本" in result:
        out["精简说明"] = "按原排名摘录。完整笔记及原段请去掉 --brief，按编号用 show 或 trace 回读。"
    return out


def examples(lib, query, section=None, paper=None, purpose="edit", top=3, mode="hybrid", project=None, disabled=()):
    from query_scope import request
    from specified_source import direct, resolve
    if purpose not in {"edit", "answer", "survey"}:
        raise ValueError("未知检索任务")
    with request():
        paper, hit = resolve(lib, query, paper)
        if hit is not None:
            return direct(lib, hit, query, section, purpose, top, project, disabled)
        return _examples(lib, query, section, paper, purpose, top, mode, project, disabled)


def _examples(lib, query, section, paper, purpose, top, mode, project, disabled):
    task, companion = route(query, section)
    if not section and task and task != "实验":
        # Pick up an explicitly separate ablation/measurement question. Do not
        # interpret a passing reference to experimental data as a second task.
        pieces = re.split(r"[？?。\n；;]|另外|还有一个问题|同时想问", query)
        second = next(
            (
                p.strip()
                for p in pieces
                if p.strip()
                and re.search("消融|加了.*模块|分母|按句|按帧|开销|计时", active_text(p))
                and not re.search("摘要|引言|结论|结语|方法部分", p)
            ),
            None,
        )
        if len(pieces) > 1 and second:
            main = "。".join(p.strip() for p in pieces if p.strip() and p.strip() != second)
            if main:
                primary = _examples(lib, main, section=task, paper=paper, purpose=purpose, top=top, mode=mode, project=project, disabled=disabled)
                sub = _examples(lib, second, section="实验", paper=paper, purpose=purpose, top=top, mode=mode, project=project, disabled=disabled)
                primary["分项对读"] = {
                    "问题": second,
                    "适用章节": "实验",
                    "实验对读": sub["实验对读"],
                    "表格": sub["表格"],
                    "主张回查": sub["主张回查"],
                    "个人偏好": sub["个人偏好"],
                }
                return primary
    hints = writing_hints(query)
    if task is None and hints and writing_hints(active_text(query)):
        task = "实验"
    rank = "diverse" if purpose == "survey" else "relevance"
    papers = {d["id"] for d in lib.documents(JOURNAL, RESEARCH)}
    if paper and paper not in papers:
        raise ValueError("当前研究型学习集中没有此论文")
    shape, terms = plot_query(query)
    if not task and shape == "框架与流程":
        task = "方法"
    plots = (
        related_plots(lib, query, paper, top, mode=mode)
        if shape or _visual_request(query) or re.search(r"跨页|横跨两页|查图|找.{0,6}图|画什么图|怎么画|怎样画|用什么图|图怎么|图如何|子图|画一[张幅]|示意图", query) or (terms and ("图" in query or any(k in query for k in ("箭头", "波形", "回路"))))
        else None
    )
    notes = lib.search(query, paper=paper, top=50, rank_by="relevance", mode=mode)
    general = rank_notes([r for r in notes if r["kind"] != "观察"], query, task, hints)
    separate = rank == "diverse" and not paper
    chapters = chapter_rows(lib, query, paper, task, mode, hints)
    cards = []
    if task == "实验" or (not task and not shape):
        pool = list(active_cards(lib, paper))
        active = any("索引编号" in c for c in pool)
        if active:
            indexed = (
                chapters
                if task == "实验"
                else lib.search(query, paper=paper, kind="实验案例", mode=mode, top=30, rank_by="relevance")
            )
            bonus = {r["paper"]: 0.25 / (1 + i * 0.5) for i, r in enumerate(indexed)}
            cards = score_cards(query, pool, None, bonus)[:top]
            if task == "实验":
                if paper and not cards:
                    cards = [
                        {
                            **c,
                            "匹配词": [],
                            "扩展意图": [],
                            "定位说明": "按指定论文和章节定位，需核对是否符合问题。",
                        }
                        for c in pool
                    ]
                order = {c["paper"]: i for i, c in enumerate(cards)}
                chapters = sorted(
                    (r for r in chapters if r["paper"] in order), key=lambda r: order[r["paper"]]
                )
        else:
            cards = score_cards(query, pool, None if mode == "bm25" else lib.vectors.encoder)[:top]
    for c in cards:
        c["对应原文"] = [brief(lib.show(uid)["记录"]) for uid in c["uids"]]
    chapters = choose(chapters, top, separate, lambda r: checked_source(lib, r))

    # Keep general guidance and section cases visible. Their scores come from
    # separate candidate lists and must not be compared as calibrated values.
    def as_note(r):
        out = {**brief(r), "写作问题": r["logic"]}
        if r.get("source_uid"):
            out["关联编号"] = r["source_uid"]
        if r.get("source_uids"):
            out["对应原文编号"] = r["source_uids"]
            out["原文页"] = r["source_pages"]
            out["原文章节"] = sorted({lib.show(uid)["记录"]["section"] for uid in r["source_uids"]})
        else:
            out["定位说明"] = "适用章节指写法用途。原文位置以页码、节号和原件为准。"
        if r.get("lookup"):
            out["定位说明"] = r["lookup"]
        if r.get("risk"):
            out["核对提醒"] = r["risk"]
        return out

    extra = extra_context(lib, query, task, companion, paper, purpose, top, mode, hints, plots, chapters, project, disabled)
    from claim_links import links as claim_links
    extra["主张回查"]=claim_links(lib,paper,query,top=min(2,top),preferred=[r["paper"] for r in chapters])
    blend = []
    if chapters:
        blend.append(chapters[0])
    blend.extend(general[:1])
    blend.extend(chapters[1:])
    blend.extend(general[1:])
    paired_note = (comparison_note(lib, extra["主张回查"])
                   if task == "实验" and purpose == "edit" else None)
    if paired_note:
        blend = [paired_note] + [r for r in blend if r["uid"] != paired_note["uid"]]
    chosen = [as_note(r) for r in choose(blend, top, separate)]
    if paired_note and chosen:
        matched = extra["主张回查"]["结果"][0]
        chosen[0]["同篇核对"] = {k: matched[k] for k in ("编号", "图表", "比较位置", "适用条件", "必须保留的限制")}
    if purpose == "edit":
        link_notes(lib, chosen, query)
    raw = lib.search(query, section=task, paper=paper, kind="原文", top=top, rank_by=rank, mode=mode)
    # Surface the prose the selected note actually refers to before independent matches.
    linked = []
    if paired_note:
        sources = extra["主张回查"]["结果"][0]["关联原文"]
        linked.extend(lib.show(x["编号"])["记录"] for x in sources if x["章节"] == task)
    for r in chapters:
        if r["source_uids"]:
            candidates = [lib.show(uid)["记录"] for uid in r["source_uids"]]
            linked.append(next((u for u in candidates if u["section"] == task), candidates[0]))
    paired = [lib.show(pair["章节"][task]["原文"][0]["编号"])["记录"] for pair in extra["同篇对照"]]
    # A verified comparison may need both the main effect and its exception.
    lead = min(len(sources), top) if paired_note else 1
    union = list({u["uid"]: u for u in [*paired, *linked[:lead], *raw, *linked[lead:]]}.values())
    raw = choose(union, top, separate, lambda r: not task or r["section"] == task)
    from reading_graph import Reader
    reader = Reader(lib)
    text_hits = [brief(r) for r in raw]
    reader.add_context(text_hits, raw)
    return {
        "库版本": lib.version,
        "关联索引": reader.key if reader.index else "仅原库。" + reader.key,
        "任务": purpose,
        "检索模式": mode,
        "适用章节": task,
        "范围": "《信息安全学报》研究型。先核对指定章节。写作笔记交替展示章节案例和通用指导，通用笔记可跨章迁移。",
        "写作笔记": chosen,
        "章节案例": [as_note(r) for r in chapters],
        "通用笔记": [as_note(r) for r in choose(general, top, separate)],
        "实验对读": cards,
        "同章节原文": text_hits,
        "配图": plots,
        **extra,
        "提示": "样例只供借鉴写法。跨章节优先看同篇对照，独立命中的片段可能跨篇。未检到不代表原文未写。核对统计条件和图表原件，图文冲突先查原始记录。作者偏好不作为实验或期刊要求的依据。",
    }
