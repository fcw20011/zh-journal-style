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
    conflict = bool(
        re.search("方向相反|反转|冲突|图文.{0,4}不[一符]|[柱图].*(?:反了|说反|相反)", question)
    )
    structure = bool(re.search("架构图|框架图|图标|图里字|框内|图中文字|总图", question))
    for row in pack["claims"]:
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
        anchored = (conflict and row["relation"] == "冲突") or structure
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
        results.append(public_link(row, paths[p]))
        if top and len(results) >= top:
            break
    if claim and not results:
        raise ValueError("主张编号、论文或图表不匹配")
    return {
        "状态": "原页已核" if results else "本次没有已核主张，回到原页或章节候选",
        "结果": results,
        "说明": "支持仅指原论文的特定比较。例外、分组和冲突不得省略，不能替代作者的原始记录。",
    }
