"""Trace only author-supplied links. No automatic claim certification from retrieval hits."""

from pathlib import Path
import re

from audit_common import (
    by_id,
    digest,
    excerpt,
    fields,
    load_json,
    problem,
    report,
    sequence,
    string,
    text,
)
from evidence import evidence

ROLES = ("问题", "方法", "证据", "结论", "边界")


def _anchor(value, docs, default, pos, issues):
    fields(value, ("行", "原句"), ("文件",))
    name = string(value.get("文件", default))
    row, quote = value["行"], string(value["原句"])
    if name not in docs:
        raise ValueError("请显式传入对应文件 " + name)
    why = excerpt(docs[name], row, quote)
    if why:
        issues.append(problem("定位失效", pos, why))
        return None
    return {"文件": name, "行": row, "原句": quote}


def _terms(terms, docs, issues):
    entries = []
    seen = set()
    for obj in sequence(terms, "术语", True):
        fields(obj, ("名称", "需核写法"))
        name = string(obj["名称"])
        aliases = [string(s) for s in sequence(obj["需核写法"])]
        if name in seen or name in aliases:
            raise ValueError("术语登记重名 " + name)
        seen.add(name)
        rule = re.compile("|".join(map(re.escape, sorted([name, *aliases], key=len, reverse=True))))
        hits = []
        for filename, lines in docs.items():
            for n, line in enumerate(lines, 1):
                for m in rule.finditer(line):
                    hits.append({"文件": filename, "行": n, "实际": m[0]})
                    if m[0] != name:
                        issues.append(
                            problem(
                                "术语异写", f"{filename} L{n}", f"核实“{m[0]}”与“{name}”是否同一对象。"
                            )
                        )
        if not hits:
            issues.append(problem("术语未见", name, "在已读文件中没有定位到字面名称。"))
        entries.append({"名称": name, "位置": hits})
    return entries


def _stats(file, draft, issues):
    if file is None:
        return {}
    data = load_json(file)
    if data.get("核查版") != 6 or data.get("类型") != "统计" or data.get("稿件SHA256") != digest(draft):
        raise ValueError("需要绑定当前主稿的 stats 报告，不能把其他稿件或实刊记录作为证据")
    pending = sequence(data.get("待核项"), "统计待核项", True)
    if data.get("待核数") != len(pending):
        raise ValueError("统计报告的待核数和列表不一致，请重新生成")
    for p in pending:
        if not isinstance(p, dict):
            raise ValueError("统计待核项格式有误")
        issues.append(
            problem("统计仍待核", str(p.get("位置", "统计报告")), str(p.get("说明", "需回查统计报告")))
        )
    checks = sequence(data.get("核稿"), "统计核稿", True)
    if any(not isinstance(c, dict) for c in checks):
        raise ValueError("统计核稿项格式有误")
    rows = by_id(data.get("对照结果"), True)
    lines = text(draft).splitlines()
    for item in checks:
        if "对照" not in item or item.get("匹配") is not True:
            continue
        key = string(item.get("对照"), "统计对照")
        field = string(item.get("字段"), "核稿字段")
        if (
            key not in rows
            or field not in rows[key]
            or item.get("预期") != rows[key][field]
            or excerpt(lines, item.get("行"), item.get("原句"))
        ):
            raise ValueError("统计对照与核稿记录不一致，请从原始数据复算 " + key)
    return {
        k: {"结果": row, "核稿": [x for x in checks if x.get("对照") == k and x.get("匹配") is True]}
        for k, row in rows.items()
    }


def analyze(draft, parts=(), mapping=None, stats=None):
    inventory = evidence(draft, parts)
    paths = [draft, *parts]
    docs = {p.name: text(p).splitlines() for p in paths}
    if len({p.name.casefold() for p in paths}) != len(paths):
        raise ValueError("章节文件同名，请给章节文件不同名称再定位")
    candidates = []
    for row in inventory["候选主张"]:
        if row["片段"].rstrip().endswith(("?", "？")):
            continue
        candidates.append(
            {
                "文件": Path(row.get("文件", draft.name)).name,
                **{k: row[k] for k in ("行", "章节", "类别", "片段")},
            }
        )
    problems, records, used = [], [], set()
    config = load_json(mapping) if mapping else {}
    fields(config, (), ("主张", "术语"))
    if mapping and not config:
        raise ValueError("论证表需要主张或术语")
    stats_rows = _stats(stats, draft, problems)
    if not mapping:
        problems.append(
            problem(
                "未登记论证", draft.name, "已列出候选。逐项指定问题、方法、证据、结论和边界后复核。"
            )
        )
    for name, claim in by_id(config.get("主张", []), "主张" not in config).items():
        fields(claim, ("编号",), (*ROLES, "统计对照"))
        start = len(problems)
        anchors = {}
        for role in ROLES:
            anchors[role] = []
            locs = claim.get(role, [])
            if isinstance(locs, dict):
                locs = [locs]
            for a in sequence(locs, role, True):
                loc = _anchor(a, docs, draft.name, name + "/" + role, problems)
                if loc:
                    anchors[role].append(loc)
                    used.add((loc["文件"], loc["行"]))
            if not locs:
                problems.append(problem("缺少" + role, name, "未登记" + role + "的位置，待回查原稿。"))
        evidence_locs = {(a["文件"], a["行"]) for a in anchors["证据"]}
        if evidence_locs & {(a["文件"], a["行"]) for a in anchors["结论"]}:
            problems.append(
                problem("证据自指", name, "结论和证据指向同一行，请另查独立实验记录、推导或来源。")
            )
        bound = []
        for code in dict.fromkeys(
            string(s) for s in sequence(claim.get("统计对照", []), "统计对照", True)
        ):
            match = stats_rows.get(code)
            if not match:
                problems.append(problem("缺少复算", name, "没有同稿统计对照 " + code))
                continue
            matched = [
                c
                for c in match["核稿"]
                if c["字段"] == "差值"
                and any(
                    a["文件"] == draft.name and a["行"] == c["行"] and c["原句"] in a["原句"]
                    for a in anchors["结论"] + anchors["证据"]
                )
            ]
            if not matched:
                problems.append(problem("未绑定差值", name, code + " 未匹配到本条证据或结论中的原句。"))
                continue
            bound.append(match["结果"])
        records.append(
            {
                "编号": name,
                "定位": anchors,
                "已绑定差值": bound,
                "定位状态": "仍有缺口"
                if len(problems) > start
                else "列出的位置均可回查，推断强度待人工判断",
            }
        )
    terms = _terms(config.get("术语", []), docs, problems)
    remaining = [c for c in candidates if (c["文件"], c["行"]) not in used]
    return report(
        "论证",
        [*paths, mapping, stats],
        problems,
        "仅查指定文件的字面定位和同稿差值，未自动认定论证成立。未登记候选按行统计，未覆盖全部自然语言主张。",
        draft,
        论证=records,
        术语=terms,
        候选数=len(candidates),
        未登记候选=remaining,
        未展开=inventory["未展开"],
    )
