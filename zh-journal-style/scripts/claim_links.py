"""Verified writing examples. Never report a paper's result as evidence for an author's draft."""

import re
from retrieval import tokens
from supplement import active, docs_for, original

IGNORE = set(
    "怎么 何时 什么 怎样 如何 哪里 何处 怎么样 为什么 哪些 本文 写作 可以 是否 能否 方法 结果 实验 表格 读数 对照 需要 语音 论文 研究 模型 几个 说明 这个 建议 怎么 么写 样写 图表 文字 多少 写成 对比 不同 概括 全部 逐个".split()
)


def public_link(row, path):
    ok = row["relation"] == "支持"
    refs = [{"编号": s["uid"], "章节": s["section"], "PDF页": s["pages"]} for s in row["sources"]]
    return {
        "编号": row["id"],
        "论文编号": row["paper"],
        "关系": row["relation"],
        "写作问题": row["question"],
        "主张": row["claim"],
        "适用条件": row["condition"],
        "图表": row["target"],
        "图表页": row["page"],
        "比较位置": row["part"],
        **({"原图表区域": row["region"]} if "region" in row else {}),
        "原页观察": row["observed"],
        "必须保留的限制": row["limit"],
        "正文取舍": row["advice"],
        "使用范围": "实刊写法例证" if ok else "禁止作为结果依据",
        "关系所指": "仅限所列主张及条件，不能推导提问中的其他结论",
        "可用于实刊结果对照": ok,
        "关联原文": refs,
        "原件": str(path),
        "原页链接": path.as_uri() + "#page=" + str(row["page"]),
    }


def comparison(question):
    """Recognise the comparison asked for before single metric names dominate ranking."""
    if re.search("精度|准确率|准确性|更准|准确度|效果|性能", question) and re.search(
        "推一次|推理|运行|时延|耗时|延迟|变慢|慢了|速度|帧率|实时性|时间开销", question
    ):
        return "精度与时延"
    if re.search("参数量|计算量|复杂度|少算|算力|浮点运算|运算量|算得更少", question):
        return "计算开销"
    if re.search("平均|总体|总分|个别|整体|部分|有一类|有[几一二两三]套|有[几一二两三]组", question) and re.search(
        "例外|退化|更差|反倒|反而|下降|下滑|回落|掉了|不如|变差|低于|变低|漏掉|漏了|漏检|召回差", question
    ):
        return "分组例外"
    if re.search("替换|换掉|变体|替代", question) and re.search("消融|分组|组件", question):
        return "变体消融"
    return ""


def links(lib, paper=None, question="", *, claim=None, target=None, top=None, preferred=()):
    pack, msg = active(lib)
    if not pack:
        if claim:
            raise ValueError("未启用适用的增强批次，不能确认主张")
        return {"状态": msg, "结果": []}
    docs = docs_for(lib)
    filtered = []
    words = set(tokens(question)) - IGNORE
    # Use the same reporting intent as the experiment cards. A shared term such
    # as 消融 should not outrank a question specifically about selecting values.
    from casebook import writing_hints

    summarizing = "精简报数" in writing_hints(question)
    if summarizing:
        words.update(("报数", "逐行"))
    conflict = bool(re.search(
        r"方向相反|反转|冲突|小数点|(?:图文|表文|图表|表格|正文).{0,10}不[一符]|[柱图].*(?:反了|说反|相反)",
        question,
    ))
    structure = bool(re.search("架构图|框架图|图标|图里字|框内|图中文字|总图", question))
    import link_index
    from reading_graph import Reader

    reader = Reader(lib)
    extra = reader.index["reviewed"] if reader.index else []
    goal = "" if conflict or claim or target else comparison(question)
    for row in pack["claims"] + extra:
        p = row["paper"]
        if (
            (paper and p != paper)
            or (claim and row["id"] != claim)
            or (target and row["target"] != target)
        ):
            continue
        if p not in docs or docs[p]["sha256"] != row["sha"]:
            continue
        if not claim and not target:
            if conflict and row["relation"] != "冲突":
                continue
            if (
                structure
                and not conflict
                and not re.search(
                    "图标|总图|框图|结构图|局部图", row["question"] + row["claim"] + row["advice"]
                )
            ):
                continue
        primary = set(tokens(row["question"] + " " + row["claim"])) - IGNORE
        other = (
            set(tokens(" ".join(row[k] for k in ("limit", "condition", "advice", "part", "observed"))))
            - IGNORE
        )
        a, b = len(words & primary), len(words & other)
        paired = goal and row.get("table", {}).get("topic") == goal
        if goal == "计算开销":
            paired = "计算量" in row["part"] or "GFLOPs" in row["part"]
        if goal and not paired:
            if not (goal == "精度与时延" and "帧率" in row["condition"] + row["claim"]):
                continue
        anchored = (conflict and row["relation"] == "冲突") or structure or bool(goal)
        if (
            question
            and not claim
            and not target
            and not (anchored or a or b >= 2 or (p in preferred and b))
        ):
            continue
        weight = 2 * a + b + int(p in preferred)
        if summarizing and re.search("逐行|逐项|报数", row["question"]):
            weight += 5
        if row["relation"] == "冲突" and re.search("图文|反转|相反|冲突|不一致|柱高", question):
            weight += 18
        if row["relation"] == "冲突":
            if "表" in row["target"] and re.search("表文|小数点|数字|耗时|延迟|单位", question):
                weight += 15
            if "图" in row["target"] and re.search("方向|相反|反转|柱高", question):
                weight += 15
        if goal:
            weight += 20 if paired else 9
            if "帧率" in row["claim"] and re.search("帧率|实时性|fps", question, re.I):
                weight += 22
        filtered.append((-weight, row))
    results = []
    paths = {}
    strongest = max((-w for w, _ in filtered), default=0)
    for cost, row in sorted(filtered, key=lambda v: (v[0], v[1]["id"])):
        if question and not (claim or target) and results and -cost < max(2, strongest * 0.45):
            continue
        p = row["paper"]
        if p not in paths:
            try:
                paths[p] = original(lib, docs[p])
            except ValueError:
                if paper or claim:
                    raise
                paths[p] = None
        if paths[p] is None:
            continue
        item = public_link(row, paths[p])
        if reader.index:
            try:
                g, path = reader.get(p)
                t = g["targets"][row["target"]]
                if row["id"] not in t["claims"]:
                    raise ValueError("主张和图表未关联")
                from reading_graph import _source_summary

                item["原文回读"] = _source_summary(t, g, path)
            except link_index.ERRORS as exc:
                if row in extra:
                    if claim:
                        raise ValueError("第 5 版核对记录不可用，请核验关联索引") from exc
                    continue
                item["原文回读"] = {"状态": "关联不可用，请回原页"}
        results.append(item)
        if top and len(results) >= top:
            break
    if claim and not results:
        raise ValueError("主张编号、论文或图表不匹配")
    return {
        **({"比较任务": goal} if goal else {}),
        "状态": "原页已核" if results else "本次没有已核主张，回到原页或章节候选",
        "结果": results,
        "说明": "支持仅指原论文的特定比较。例外、分组和冲突不得省略，不能替代作者的原始记录。",
    }
