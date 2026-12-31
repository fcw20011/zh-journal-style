"""Read-only retrieval, provenance, and editing diagnostics with distinct denominators."""

import json

from casebook import CARDS, active_cards, examples, related_plots
from claim_check import compare_claims
from ingest import JOURNAL, RESEARCH


def ranking(lib, rank, kind="笔记"):
    out = {}
    for name, suite, query, targets in lib.db.execute("SELECT * FROM cases ORDER BY suite,name"):
        hits = lib.search(query, top=3, rank_by=rank, kind=kind)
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


def personal_checks(lib):
    """Test the answer surfaces used by the author, independently of the old search benchmark."""
    from readings import published

    tests = json.loads(CARDS.with_name("personal-cases.json").read_text(encoding="utf-8"))
    result = {
        "范围": "作者常用问法及改写的开发题。按目标章节、指定栏目与来源核对，非独立验证。",
        "题数": 0,
        "首条": 0,
        "前三": 0,
        "未命中": [],
        "非首条": [],
    }
    if next(published(lib), None) is None:
        return {**result, "跳过": "当前版本没有实刊对读包。"}
    for t in tests:
        result["题数"] += 1
        data = examples(lib, t["query"])
        sec = t["section"]
        failures = []
        positions = [1]

        def check(condition, label):
            if not condition:
                failures.append(label)

        def expect(key, values):
            if key not in t:
                return
            if t[key] not in values[:3]:
                failures.append(key)
            else:
                positions.append(values.index(t[key]) + 1)

        raw = data["同章节原文"]
        check(data["适用章节"] == sec, "目标章节")
        check(raw and all(u["原文章节"] == sec for u in raw), "原文章节")
        notes = data["章节案例"]
        for c in notes:
            sources = [lib.show(uid)["记录"] for uid in c.get("对应原文编号", ())]
            check(
                sources
                and all(
                    u["kind"] == "原文" and u["section"] == sec and c["编号"].startswith(u["paper"] + "-")
                    for u in sources
                ),
                "同篇笔记来源",
            )
        expect("chapter", [n["写作问题"].split(" · ")[0] for n in notes])
        expect("exp", [e["topic"] for e in data["实验对读"]])
        expect("other_exp", [e["topic"] for e in data.get("分项对读", {}).get("实验对读", [])])
        if t.get("no_exp"):
            check(not data["实验对读"], "跨章误召回")
        if "pref" in t:
            check(any(a["编号"] == t["pref"] for a in data["个人偏好"]["默认偏好"]), "作者偏好")
        figures = (data.get("配图") or {}).get("结果", [])
        expect("fig", [f.get("精读主题") for f in figures])
        if "detail" in t:
            check(
                any(
                    any(b["编号"] == f["编号"] and b["图号"] == t["detail"] for b in f["同篇对照图"])
                    for f in figures
                    if f.get("精读主题") == t.get("fig")
                ),
                "同篇详图",
            )
        if t.get("risk"):
            check(any(f.get("核对提醒") for f in figures if f.get("精读主题") == t["fig"]), "图文冲突提醒")
        tables = (data.get("表格") or {}).get("结果", [])
        expect("table", [r["主题"] for r in tables])
        if "pair" in t:
            pairs = data["同篇对照"]
            check(
                pairs
                and all(
                    {sec, t["pair"]} <= set(pair["章节"])
                    and all(
                        z["原文章节"] == section and z["编号"].startswith(pair["论文编号"] + "-")
                        for section, v in pair["章节"].items()
                        for z in v["原文"]
                    )
                    for pair in pairs
                ),
                "同篇跨章",
            )
            if "paired_uid" in t:
                check(
                    pairs and any(z["编号"] == t["paired_uid"] for z in pairs[0]["章节"][t["pair"]]["原文"]),
                    "首篇摘要定位",
                )
        if failures:
            result["未命中"].append({"编号": t["id"], "检查项": sorted(set(failures))})
        else:
            result["前三"] += 1
            result["首条"] += int(max(positions) == 1)
            if max(positions) > 1:
                result["非首条"].append(t["id"])
    return result


def draft_checks():
    problems = [
        ("白天检出率为93.75%，夜间为50%。", "白天检出率为50%，夜间为93.75%。", "组别"),
        ("平均用时为5 ms。", "最大用时为5 ms。", "统计量"),
        ("准确率提高3个百分点。", "准确率降低3个百分点。", "方向"),
        ("按语句计算的恢复率为80%。", "按帧计算的恢复率为80%。", "计数对象"),
        ("恢复18/20。", "恢复18/30。", "分母"),
        ("检出率为96%，但夜间未达标。", "检出率为96%，全部达标。", "例外待复核"),
        ("准确率未达到95%。", "准确率达到95%。", "达标判断"),
        ("检出率未显著提高3个百分点。", "检出率显著提高3个百分点。", "方向"),
        ("开发集平均时延为5 ms。", "测试集平均时延为5 ms。", "组别"),
        ("检出率为95%，但夜间未通过检验。", "检出率为95%，各组均通过检验。", "例外待复核"),
    ]
    controls = [
        ("甲组成功率90%，乙组成功率60%。", "乙组成功率60%，甲组成功率90%。"),
        ("平均用时5毫秒。", "平均耗时5 ms。"),
        ("准确率提高3个百分点。", "准确率提升3个百分点。"),
        ("白天为95%，夜间为50%。", "白天较高，夜间较低。"),
        ("检出率96%，但夜间未达标。", "检出率96%，并非全部达标。"),
        ("恢复18/20。", "共恢复18/20。"),
        ("准确率未达到95%。", "准确率没有达到95%。"),
        ("检出率未提高3个百分点。", "检出率没有提升3个百分点。"),
        ("检出率为96%，但夜间未通过检验。", "检出率为96%，并非全部通过检验。"),
        ("检出率为96%，但夜间未达标。", "平均检出率达到96%。"),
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
        "既有题口径": "开发按条目编号，验证按论文编号。跨篇优先与相关性优先检索通用笔记。另列全部笔记单列混排，实际 examples 将各类分开返回。",
        "跨篇优先": ranking(lib, "diverse"),
        "相关性优先": ranking(lib, "relevance"),
        "全部笔记混排对照": ranking(lib, "diverse", "全部笔记"),
        "新增实验对读": card_checks(lib),
        "个人写作问法": personal_checks(lib),
        "图文联查示例": {
            "返回图数": len(plots["结果"]),
            "可定位正文的图数": len(linked),
            "含图标匹配": any(any("图标" in x for x in i["匹配依据"]) for i in plots["结果"]),
        },
        "改稿保真样例": draft_checks(),
    }
