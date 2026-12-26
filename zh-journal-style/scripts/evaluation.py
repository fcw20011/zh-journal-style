"""Read-only retrieval, provenance, and editing diagnostics with distinct denominators."""

import json

from casebook import CARDS, active_cards, examples, related_plots
from claim_check import compare_claims
from ingest import JOURNAL, RESEARCH


def ranking(lib, rank):
    out = {}
    for name, suite, query, targets in lib.db.execute("SELECT * FROM cases ORDER BY suite,name"):
        hits = lib.search(query, top=3, rank_by=rank)
        key = "uid" if suite == "开发" else "paper"
        pos = next((n for n, r in enumerate(hits, 1) if r[key] in targets.split()), None)
        row = out.setdefault(suite, {"题数": 0, "首条": 0, "前三": 0, "前三不同论文数合计": 0, "未命中": []})
        row["题数"] += 1
        row["首条"] += int(pos == 1)
        row["前三"] += int(bool(pos))
        row["前三不同论文数合计"] += len({r["paper"] for r in hits})
        if not pos:
            row["未命中"].append(name)
    return out


def card_checks(lib):
    docs = {d["id"] for d in lib.documents(JOURNAL, RESEARCH)}
    cards = {c["paper"]: c for c in active_cards(lib)}
    tests = json.loads(CARDS.with_name("evaluation-cases.json").read_text(encoding="utf-8"))
    result = {
        "范围": "针对新增范例设计的开发题，按返回的实验案例和原文编号核对，非独立验证。",
        "题数": 0,
        "首条": 0,
        "前三": 0,
        "未命中": [],
        "不在当前库": [],
        "关联失效": [],
        "有效案例篇数": len(cards),
        "原文编号数": sum(len(c["uids"]) for c in cards.values()),
    }
    for t in tests:
        key = t["paper"]
        if key not in docs:
            result["不在当前库"].append(key)
            continue
        result["题数"] += 1
        if key not in cards:
            result["关联失效"].append(key)
            result["未命中"].append(key)
            continue
        hits = examples(lib, t["query"], section="实验")["实验对读"]
        rank = next(
            (
                i
                for i, h in enumerate(hits, 1)
                if h["paper"] == key and [row["编号"] for row in h["对应原文"]] == cards[key]["uids"]
            ),
            None,
        )
        result["首条"] += int(rank == 1)
        result["前三"] += int(bool(rank))
        if not rank:
            result["未命中"].append(key)
    return result


def draft_checks():
    problems = [
        ("白天检出率为93.75%，夜间为50%。", "白天检出率为50%，夜间为93.75%。", "组别"),
        ("平均用时为5 ms。", "最大用时为5 ms。", "统计量"),
        ("准确率提高3个百分点。", "准确率降低3个百分点。", "方向"),
        ("按语句计算的恢复率为80%。", "按帧计算的恢复率为80%。", "计数对象"),
        ("恢复18/20。", "恢复18/30。", "分母"),
        ("检出率为96%，但夜间未达标。", "检出率为96%，全部达标。", "例外待复核"),
    ]
    controls = [
        ("甲组成功率90%，乙组成功率60%。", "乙组成功率60%，甲组成功率90%。"),
        ("平均用时5毫秒。", "平均耗时5 ms。"),
        ("准确率提高3个百分点。", "准确率提升3个百分点。"),
        ("白天为95%，夜间为50%。", "白天较高，夜间较低。"),
        ("检出率96%，但夜间未达标。", "检出率96%，并非全部达标。"),
        ("恢复18/20。", "共恢复18/20。"),
    ]
    missed = [label for a, b, label in problems if not any(label in n["类别"] for n in compare_claims(a, b))]
    false = [a for a, b in controls if compare_claims(a, b)]
    return {
        "问题样例数": len(problems),
        "漏检": missed,
        "正常样例数": len(controls),
        "误报": false,
        "范围": "合成样例只测试局部语义提示，不能评定整篇改稿质量。",
    }


def evaluate_all(lib):
    plots = related_plots(lib, "架构图的文字太多，如何用图标和箭头表达？")
    linked = [i for i in plots["结果"] if i.get("同篇提及该图的候选原文")]
    return {
        "库版本": lib.version,
        "既有题口径": "开发按条目编号，验证按论文编号。每题比较前三项。",
        "跨篇优先": ranking(lib, "diverse"),
        "相关性优先": ranking(lib, "relevance"),
        "新增实验对读": card_checks(lib),
        "图文联查示例": {
            "返回图数": len(plots["结果"]),
            "可定位正文的图数": len(linked),
            "含图标匹配": any(any("图标" in x for x in i["匹配依据"]) for i in plots["结果"]),
        },
        "改稿保真样例": draft_checks(),
    }
