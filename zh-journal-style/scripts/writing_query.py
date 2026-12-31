"""Route the requested edit separately from chapters mentioned as comparisons."""

import re
from corpus import sha
from edit_intent import active_text
from preferences import profile
from readings import published

# A chapter at the start of a request or near an editing verb usually names
# the destination. Clauses about duplication or material already reported
# generally name the comparison text.
SECTIONS = {
    "摘要": "摘要|文摘",
    "引言": "引言|绪论|前言|开篇",
    "结论": "结论(?:部分|段落|一节|章节|段)?|结语|结束语|总结与展望|展望",
    "方法": "方法部分|方法章节|方法章|方法段|方法小节|方法一节|设计原理|方案设计|方法设计",
    "实验": "实验(?:结果|段落|部分|章节|章|段)?|结果(?:部分|段落|段)|消融|参数选取|实验设置|读数|报数",
    "讨论": "讨论部分|讨论段|讨论章节|讨论(?=怎么写|如何写|写法|[，。！？?]|$)",
    "相关工作": "相关工作|研究现状",
    "附录": "附录",
    "理论分析": "理论分析|理论推导",
}


def route(query, explicit=None):
    scored = {}
    found = []
    active = active_text(query)
    for name, pat in SECTIONS.items():
        for m in re.finditer(pat, query):
            if not active[m.start():m.end()].strip():
                continue
            left = query[max(0, m.start() - 18) : m.start()]
            right = query[m.end() : m.end() + 18]
            score = 2 if m.start() < 3 else 0
            if re.search(r"(?:只|仅)(?:需|要|帮我)?(?:修改|改写|改|写|看|精简|润色|压缩|调整)(?:一下|我的)?\s*$", left):
                score += 14
            if re.search(
                r"(?:写|写好|写成|改|改写|修改|精简|润色|起草|重写|放[进入到]|放在|移入|补到|检查|完成|请看|删掉|压缩)(?:一下|这篇|我的|这段|论文的)?$",
                left,
            ):
                score += 7
            if re.search(r"(?:在|到|作为|用于)$", left):
                score += 4
            if re.match(
                r"(?:里|中|部分|段|要|该|怎么|如何|怎样|还要|还需|能否|写法|应|不要|不想|太长|能不能|是否|可否)",
                right,
            ):
                score += 5
            if re.match(r"(?:中|里|部分)?(?:已经|已|刚才|刚刚|写过|中已|里已|提到过|用过|里的|中的)", right):
                score -= 9
            if re.search(
                r"(?:重复|复述|照[搬抄]|沿用|搬用|重写一遍|抄|区别于|参照|参考|根据|对照|从|不要用|已在)(?:了|前面|上面|原来|原有|之前|原|写过的|论文的)?$",
                left,
            ):
                score -= 10
            if re.search(r"(?:把|将)$", left) and re.search(r"放[到入进]|移到|写入|改写成|改成", right):
                score -= 4
            if name == "结论" and re.search(r"(?:支持|得出|证明|这个|上述|这一|此|影响|主要|实验)$", left):
                score -= 6
            if m[0] in ("读数", "报数", "参数选取", "消融"):
                score -= 3
            found.append((m.start(), name))
            scored[name] = max(scored.get(name, (-100, 0)), (score, -m.start()))
    target = explicit
    if not target and scored:
        pick = max(scored, key=scored.get)
        if scored[pick][0] >= 0:
            target = pick
    if not target:
        if re.search("摘要|文摘", active) and not scored.get("结论"):
            target = "摘要"
        elif re.search("研究动机|背景太长|研究缺口|研究背景|开头背景|引出(?:研究|技术)?(?:问题|难点|困难)", active):
            target = "引言"
        elif re.search(r"(?:逐[项个条一]|全部|所有).{0,8}(?:结果|数字|读数)|结果(?:都|全部|全要)", active):
            target = "实验"
        elif re.search(
            "实验|消融|数据集|参数|基线|指标|读数|报数|表格|对照组|误报|统计口径|小规模|误差线|达标|退化|开销|计时|运行时间|耗时|饱和|时延|阈值|分母|柱高|反转|图文冲突|图文不一致|样本量|折线|柱状|三线表",
            active,
        ):
            target = "实验"
        elif re.search("架构图|流程图|框架图|结构图|训练.*推理|模块|算法|方法怎么|方法如何", active):
            target = "方法"
    other = []
    for _, s in sorted(found):
        if (
            s != target
            and s not in other
            and (s != "实验" or re.search("实验(段|部分|章|结果|中|里)", query))
        ):
            other.append(s)
    return target, other[:2]


def scopes_for(query, task, plots):
    scopes = {"通用", task}
    query = active_text(query)
    if plots or re.search("图[像示内中文字标题里]|波形|折线|柱状|框图|改标签|缩短?标签", query):
        scopes.add("图")
    if re.search("表格|三线表|表[格内中题]|表\\s*\\d|列名|表头", query):
        scopes.add("表")
    if re.search("标题|题目", query):
        scopes.add("标题")
    if re.search("审稿|复审|核稿|核查", query):
        scopes.add("审稿")
    return scopes


def focus_terms(q, hints):
    rules = [
        (
            re.search("背景|引言|开篇|开头|应用场景", q)
            and re.search("引出|过渡|转入|切入|引入|转到|引向|太泛|铺垫", q)
            and not re.search("列出贡献|贡献点|分条|逐条", q),
            ("背景", "过渡", "场景", "聚焦") if "背景" in q else ("转入", "场景", "具体约束", "实际难点"),
        ),
        (
            re.search("引言|开篇|开头", q) and re.search("贡献.{0,6}(?:列|分|几|条|项)|列出贡献", q),
            ("贡献", "分项", "分条", "逐条"),
        ),
        ("精简报数" in hints, ("趋势", "转折", "读数", "逐项", "精简", "少报", "端点")),
        ("分母" in hints, ("计数", "统计单位", "分母", "计入", "统计口径", "分组指标")),
        ("分组趋势" in hints, ("例外", "转折", "分组", "同向", "退化", "稳定性")),
        ("性能饱和" in hints, ("回落", "取舍", "转折", "饱和")),
        (
            re.search("反而|没(有)?提高|更慢|例外|未占优|退化|下降|恶化|不利|回落", q),
            ("例外", "反而", "回落", "退化", "未占优"),
        ),
        (
            re.search("重复|照抄|照搬|复述|一遍|数字串", q) and "结论" in q,
            ("结论", "重复", "照抄", "局限", "后续", "摘要数字"),
        ),
        (re.search("不一致|相反|冲突|反转", q), ("冲突", "不一致", "反转")),
        (re.search("时延|计时|耗时|延迟|运行时间|准备阶段", q), ("时延", "延迟", "计时", "耗时")),
        (re.search("语音|水印|音质|帧", q), ("语音", "帧", "音质", "信号")),
    ]
    return {w for cond, words in rules if cond for w in words}


def rank_notes(hits, query, task, hints, *, art=False):
    words = focus_terms(query, hints)
    attachment = bool(re.search("附录|补充材料", query))

    def value(r):
        main = r["logic"]
        body = r["text"]
        score = float(r.get("rank_weight", r["score"]))
        strong = sum(t in main for t in words)
        weak = sum(t in body for t in words if t not in main)
        boost = 1 + min(strong, 3) * 0.38 + min(weak, 3) * 0.12
        if task:
            if r["section"] == task:
                boost *= 2.1
            elif task in main.split("？", 1)[0]:
                boost *= 1.12
            elif task in ("摘要", "结论", "引言", "方法") and r["section"] not in ("通用", task):
                boost *= 0.62
        if not attachment and ("附录" in main or r["section"] == "附录"):
            boost *= 0.28
        if r.get("risk") and not re.search("反转|冲突|规模|图文不|矛盾|核对图", query):
            boost *= 0.15
        if art and r.get("visual", {}).get("mentioned"):
            boost *= 1.05
        return score * boost

    return sorted(hits, key=value, reverse=True)


def choose(rows, top, different, keep=None):
    found = []
    papers = set()
    for r in rows:
        if (keep and not keep(r)) or different and r["paper"] in papers:
            continue
        papers.add(r["paper"])
        found.append(r)
        if len(found) == top:
            break
    return found


def checked_source(lib, r):
    p = lib.root / r["pdf"]
    return p.is_file() and sha(p) == r["original_sha256"]


def _reviewed_tables(lib, query, paper, number):
    """Only surface an extra table on an exact match or a relevant writing task."""
    from claim_links import comparison
    from reading_graph import Reader
    import link_index

    reader = Reader(lib)
    if not reader.index:
        return []
    exact = paper and number is not None
    goal = comparison(query) if not exact else ""
    tables = []
    for row in reader.index["reviewed"]:
        p, n = row["paper"], int(row["target"][1:])
        if "table" not in row or (paper and paper != p) or (number is not None and n != number):
            continue
        table = row["table"]
        if (not exact and query.strip() and table["topic"] != goal
                and table["topic"] not in query and table["caption"] not in query):
            continue
        try:
            g, path = reader.get(p)
            t = g["targets"][row["target"]]
            if t["review"] != row["id"]:
                continue
        except link_index.ERRORS:
            continue
        tables.append({
            "编号": t["note"], "论文编号": p, "论文": reader.docs[p]["file"], "表号": n,
            "表页": t["first"], "正文提及页": t["mention"],
            "正文页": sorted({pg for s in row["sources"] for pg in range(s["pages"][0], s["pages"][1]+1)}),
            "主题": t["topic"], "问题": t["question"], "观察": row["observed"], "如何取舍": row["advice"],
            "原文编号": t["linked"], "核对编号": row["id"], "原图表区域": row["region"],
            "关联方式": "原页和同篇原文已核，按核对编号用 trace --claim 回查", "PDF": str(path),
        })
    return tables


def table_search(lib, query, paper=None, top=3, mode="hybrid", number=None, hints=(), different=False):
    if not query.strip() or (paper and number is not None):
        hits = list(published(lib, "表解", paper))
    else:
        hits = lib.search(query, kind="表解", paper=paper, top=50, mode=mode, rank_by="relevance")
        hits = rank_notes(hits, query, None, hints, art=True)
    results = []
    rejected = []
    seen = set()
    for row in hits:
        obj = row["visual"]
        if number is not None and number != obj["number"]:
            continue
        if different and row["paper"] in seen:
            continue
        if not checked_source(lib, row):
            rejected.append(row["paper"])
            continue
        seen.add(row["paper"])
        results.append(
            {
                "编号": row["uid"],
                "论文编号": row["paper"],
                "论文": row["file"],
                "表号": obj["number"],
                "表页": obj["first"],
                "正文提及页": obj["mention_page"],
                "正文页": row["source_pages"],
                "主题": row["topic"],
                "问题": row["question"],
                "观察": row["observation"],
                "如何取舍": row["advice"],
                "原文编号": row["source_uids"],
                "关联方式": "已关联含表号的片段"
                if obj["mentioned"]
                else "同篇相关片段不含表号，查正文提及页",
                "PDF": str(lib.root / row["pdf"]),
            }
        )
        if len(results) >= top:
            break
    from chart_registry import registered_tables
    if len(results)<top:
        for item in registered_tables(lib,query,paper,number):
            if different and item["论文编号"] in seen: continue
            results.append(item)
            seen.add(item["论文编号"])
            if len(results)>=top: break
    reviewed = _reviewed_tables(lib, query, paper, number)
    if reviewed:
        merged = reviewed + results if query.strip() else results + reviewed
        results, seen = [], set()
        for item in merged:
            if different and item["论文编号"] in seen:
                continue
            results.append(item)
            seen.add(item["论文编号"])
            if len(results) >= top:
                break
    from reading_graph import annotate
    annotate(lib, results, "表")
    return {
        "版本": lib.version,
        "结果": results,
        "原件缺失或不符": sorted(set(rejected)),
        "范围": "只检索对照过原页的表格选例。表页与解释段落的页码分别列出，按问题相关性选例。",
    }


def paired_sections(lib, q, task, others, paper, top, preferred):
    """Select a guide only when both sections can be read in the same active article."""
    if not task or not others:
        return []
    wanted = [task, *others]
    docs = []
    for r in published(lib, "对读", paper):
        sections = {v["section"]: v for v in r["trail"] if v["uids"]}
        if all(s in sections for s in wanted):
            docs.append((r, sections))
    if not docs:
        return []
    uids = {u for _, sections in docs for s in wanted for u in sections[s]["uids"]}
    # Fetch only the active original anchors. Do not let a large section crowd out the other one.
    anchors = {u["uid"]: u for u in lib.excerpts() if u["uid"] in uids and u["kind"] == "原文"}
    rows = []
    subject = [
        term
        for term in ("语音", "图像", "水印", "音频", "日志", "隐私", "图神经网络", "检测", "分类")
        if term in q
    ]
    for r, sections in docs:
        views = {}
        for s in wanted:
            sources = [anchors[uid] for uid in sections[s]["uids"] if uid in anchors]
            if not sources or any(u["section"] != s or u["paper"] != r["paper"] for u in sources):
                break
            views[s] = sources
        if len(views) != len(wanted):
            continue
        abstract = " ".join(u["text"] for u in views.get("摘要", []))
        conclusion = " ".join(u["text"] for u in views.get("结论", []))
        results = bool(re.search("结果表明|实验表明|结果显示|实验显示|实验结果|[%％]", abstract))
        boundary = bool(re.search("局限|未来|仍然|今后|有待|后续|进一步|尚未", conclusion))
        relevance = sum(w in r["file"] for w in subject)
        weight = (relevance, int(results) + int(boundary), preferred.get(r["paper"], 0))
        rows.append((weight, r, views, sections, results))
    found = []
    for _, r, views, sections, results in sorted(rows, key=lambda z: z[0], reverse=True):
        if not checked_source(lib, r):
            continue
        found.append(
            {
                "论文编号": r["paper"],
                "论文": r["file"],
                "对读编号": r["uid"],
                "PDF": r["pdf"],
                "章节": {
                    s: {
                        "依据": sections[s]["basis"],
                        "原文": [
                            {
                                "编号": u["uid"],
                                "原文章节": s,
                                "PDF页": [u["first"], u["last"]],
                                "片段": u["text"][:230],
                                "原件": r["pdf"],
                            }
                            for u in views[s]
                        ],
                    }
                    for s in wanted
                },
                "提示": (
                    "已定位摘要片段未匹配明确的结果用语，不能据此断言原摘要缺少结果或数字。"
                    if "摘要" in wanted and not results
                    else "对照同一篇的原页，片段不覆盖完整章节。"
                ),
            }
        )
        if len(found) >= min(2, top):
            break
    return found


def extra_context(lib, q, task, others, paper, purpose, top, mode, hints, plots, chapters, project=None, disabled=()):
    include_tables = bool(
        re.search("表[格头注题]|三线表|图表|表内|表中", q)
        or (task == "实验" and (hints or re.search("多组|消融|读数|分母|报数", q)))
    )
    separate = purpose == "survey" and not paper
    pairs = paired_sections(
        lib, q, task, others, paper, top, {r["paper"]: 1 / i for i, r in enumerate(chapters, 1)}
    )
    comparisons = {}
    for other in others:
        if pairs:
            comparisons[other] = [t["章节"][other]["原文"][0] for t in pairs]
            continue
        candidates = lib.search(
            q,
            section=other,
            paper=paper,
            kind="原文",
            top=min(2, top),
            mode=mode,
            rank_by="diverse" if separate else "relevance",
        )
        comparisons[other] = [
            {
                "编号": r["uid"],
                "原文章节": r["section"],
                "PDF页": [r["first"], r["last"]],
                "片段": r["text"][:150],
                "原件": r["pdf"],
            }
            for r in candidates
        ]
    tables = (
        table_search(lib, q, paper=paper, top=top, mode=mode, hints=hints, different=separate)
        if include_tables
        else None
    )
    return {
        "同篇对照": pairs,
        "对照章节原文": comparisons,
        "表格": tables,
        "个人偏好": profile(lib.root, scopes_for(q, task, plots), query=q, project=project, disabled=disabled),
    }


def chapter_rows(lib, q, paper, task, mode, hints):
    # Section-filtered candidates are retrieved independently, so an abstract
    # or a chart note cannot suppress a conclusion before reranking.
    if not task or task not in ("摘要", "引言", "方法", "实验", "结论"):
        return []
    kind = "实验案例" if task == "实验" else "章节笔记"
    found = lib.search(q, section=task, kind=kind, paper=paper, top=50, mode=mode, rank_by="relevance")
    if not found and paper:
        # An explicit paper and section are an exact lookup even when BM25 finds no words.
        expected = "实验案例" if task == "实验" else "结构"
        return [
            dict(r, lookup="按指定论文和章节定位，未匹配到关键词")
            for r in published(lib, expected, paper)
            if r["section"] == task
        ]
    chosen = rank_notes(found, q, task, hints)
    if task != "实验" and re.search("语音|水印|音质", q):
        same = [r for r in chosen if "语音" in r["file"] or "语音" in r["text"]]
        if same and len(chosen) > 1 and chosen[0] not in same:
            return [chosen[0], same[0], *[r for r in chosen[1:] if r != same[0]]]
    return chosen
