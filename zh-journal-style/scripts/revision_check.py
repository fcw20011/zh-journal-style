"""Draft-local review records, style observations and explicit source checks. No network."""

import csv
import difflib
import hashlib
import json
import re
import statistics
from collections import Counter

from claim_check import compare_claims
from evidence import review
from measurements import changes, measurement_changes
from lint import _strip_comments, _body_slice


def read_text(path):
    return path.read_text(encoding="utf-8-sig")


def fingerprint(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def style(paths):
    """User-selected examples only. Report distributions without changing preferences."""
    samples = []
    for p in paths:
        tex = p.suffix.lower() == ".tex"
        body = _body_slice(_strip_comments(read_text(p), tex), tex)[0]
        body = re.split(r"(?m)^#{1,6}\s*(?:参考文献|References)\s*$", body)[0]
        body = re.sub(r"(?ms)^" + chr(96) * 3 + r".*?^" + chr(96) * 3 + r".*?$", "", body)
        body = re.sub(r"(?m)^\s*(?:#|\||\\(?:section|subsection|caption|label|begin|end)).*$", "", body)
        sents = [s for s in re.split(r"[。！？\n]+", body) if re.search("[一-龥]", s)]
        counts = [len(re.findall("[一-龥]", s)) for s in sents]
        samples.append(
            {
                "文件": p.name,
                "稿件SHA256": fingerprint(p),
                "中文句段数": len(sents),
                "句段汉字数中位数": statistics.median(counts) if counts else None,
                "含数字句段数": sum(bool(re.search(r"\d", s)) for s in sents),
                "自称次数": {key: body.count(key) for key in ("本文", "我们", "本节")},
                "图表指引数": len(re.findall(r"[图表]\s*(?:\d+|~?\\ref\b)", body)),
            }
        )
    return {
        "样本": samples,
        "口径": "仅统计明确指定的作者样稿，以中文句末或换行分段。含数字包括编号。"
        "仅作偏好线索，未写回技能，不能由频次推定作者意图。",
    }


def bibliography(result, bib):
    """Local key membership only. Never infer article validity from a key."""
    keys = Counter(
        re.findall(r"(?im)^\s*@(?!string\b|comment\b|preamble\b)\w+\s*[{(]\s*([^,\s]+)\s*,", read_text(bib))
    )
    for row in result["文献"]:
        row["指定文献库匹配数"] = keys.get(row["键"], 0)
    result["文献库"] = {
        "文件": str(bib),
        "SHA256": fingerprint(bib),
        "重复键": [k for k, n in keys.items() if n > 1],
        "范围": "常规 BibTeX 键名比对。未检查条目真实性、原文支持关系或撤稿状态。",
    }


def _proportion(row, fields, digits):
    """Compute a user-defined, single-row count proportion. Round half-up exactly."""
    parts = [row[k].strip() for k in fields]
    if not all(re.fullmatch(r"[0-9]+", s) for s in parts):
        return None
    numerator, denominator = map(int, parts)
    if denominator == 0 or numerator > denominator:
        return None
    scale = 10**digits
    rounded, remainder = divmod(numerator * 100 * scale, denominator)
    rounded += int(2 * remainder >= denominator)
    whole, fraction = divmod(rounded, scale)
    return (f"{whole}.{fraction:0{digits}d}" if digits else str(whole)) + "%"


def _match_value(quote, line, value):
    if not re.fullmatch(r"[+-]?\d+(?:\.\d+)?%?", value):
        return "非标准数值，待人工核实"
    clean = quote.replace(r"\%", "%")
    literals = re.findall(
        r"(?<![\d.A-Za-z+\-−])[+\-−]?\d+(?:\.\d+)?(?:[eE][+\-]?\d+)?[%‰％]?(?![\d.]|\s*[%‰％])", clean
    )
    if value not in literals:
        return "原句未找到同格式源值"
    if len(literals) > 1 or line.count(quote) != 1:
        return "原句含多项读数或重复出现，需核对归属"
    return "原句含源值"


def bind_data(draft, data, links):
    """Explicit CSV bindings only. No embedded paths, inferred units or automatic conversion."""
    specs = json.loads(read_text(links))
    if not isinstance(specs, list) or not specs:
        raise ValueError("绑定文件应为非空 JSON 数组")
    with data.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames or []
        if len(set(fields)) != len(fields) or not all(fields) or not fields:
            raise ValueError("CSV 需要唯一、非空的表头")
        rows = list(reader)
        if any(None in r or None in r.values() for r in rows):
            raise ValueError("CSV 行列数不一致")
    lines, checks = read_text(draft).splitlines(), []
    for spec in specs:
        if not isinstance(spec, dict):
            raise ValueError("绑定项应为对象")
        line, where, column, quote = (spec.get(k) for k in ("行", "条件", "列", "原句"))
        derived = any(k in spec for k in ("分子列", "分母列", "百分比小数位"))
        source = [spec.get("分子列"), spec.get("分母列")] if derived else [column]
        digits = spec.get("百分比小数位")
        if derived and ("列" in spec or type(digits) is not int or not 0 <= digits <= 12):
            raise ValueError("百分比复算需明确分子列、分母列及小数位（0 至 12），不能同时指定结果列")
        if (
            type(line) is not int
            or not 1 <= line <= len(lines)
            or not isinstance(where, dict)
            or not where
            or any(not isinstance(k, str) or k not in fields or k in where for k in source)
            or len(set(source)) != len(source)
            or not isinstance(quote, str)
            or not quote.strip()
            or any(k not in fields or not isinstance(v, str) or not v for k, v in where.items())
        ):
            raise ValueError("绑定项须给出有效行号、原句、条件（列名及字符串值）及不同的结果列")
        matches = [(n, r) for n, r in enumerate(rows, 1) if all(r[k] == v for k, v in where.items())]
        check = {"行": line, "原句": quote, "条件": where, "命中记录数": len(matches)}
        if derived:
            check.update({"分子列": source[0], "分母列": source[1], "百分比小数位": digits})
        else:
            check["列"] = column
        if quote not in lines[line - 1]:
            status = "原句未定位"
        elif len(matches) != 1:
            status = "数据行不唯一或缺失"
        else:
            n, row = matches[0]
            check["CSV记录序号"] = n
            if derived:
                value = _proportion(row, source, digits)
                check.update({"分子": row[source[0]], "分母": row[source[1]], "复算百分比": value})
            else:
                value = row[column].strip()
                check["源值"] = value
            status = (
                _match_value(quote, lines[line - 1], value)
                if value is not None
                else "计数无效，需满足分母大于零且分子为不超过分母的非负整数"
            )
            if derived and status == "原句含源值":
                status = "原句含复算百分比"
        checks.append({**check, "状态": status})
    return {
        "数据文件": str(data),
        "数据SHA256": fingerprint(data),
        "绑定SHA256": fingerprint(links),
        "核对": checks,
        "范围": "按指定条件选取唯一 CSV 行，核对原值或按指定计数复算百分比并四舍五入。计数口径、分组归属、方向和因果仍需对读。",
    }


def draft_diff(original, revised):
    return {
        "数字及引用变化": changes(original, revised),
        "单位及阈值待复核": measurement_changes(original, revised),
        "语义变化待复核": compare_claims(original, revised),
    }


def recheck(before, after, issues=None):
    original, revised = read_text(before), read_text(after)
    base = json.loads(read_text(issues)) if issues else review(before)
    if not isinstance(base, dict) or base.get("稿件SHA256") != fingerprint(before):
        raise ValueError("意见对应的底稿与改前文件不一致，请先核对版本")
    items = base.get("待核项")
    if not isinstance(items, list):
        raise ValueError("意见文件缺少待核项列表")
    old, new = original.splitlines(), revised.splitlines()
    ops = difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes()
    current = review(after)
    # IDs are stable across rounds. An item survives deletion or rewording
    # until a reviewer records a disposition and a concrete reason.
    round_no = base.get("轮次", 0)
    closed = base.get("历史结案", [])
    if type(round_no) is not int or round_no < 0 or not isinstance(closed, list):
        raise ValueError("无效的审稿轮次或历史记录")
    repeated = {}
    for row in current["待核项"]:
        repeated.setdefault(row["问题"], []).append(row["位置"])
    checks, carry, seen = [], [], set()
    for archived in closed:
        if not isinstance(archived, dict) or not isinstance(archived.get("编号"), str):
            raise ValueError("无效的历史结案记录")
        seen.add(archived["编号"])
    for item in items:
        keys = ("编号", "位置", "问题", "验收条件")
        if not isinstance(item, dict) or not all(
            isinstance(item.get(k), str) and item[k].strip() for k in keys
        ):
            raise ValueError("每项意见都要有编号、位置、问题和验收条件")
        if item["编号"] in seen:
            raise ValueError("重复的审稿意见编号")
        seen.add(item["编号"])
        if item.get("处理结论") in ("已解决", "不适用"):
            reason = item.get("复核依据")
            if not isinstance(reason, str) or not reason.strip():
                raise ValueError("结案须给出复核依据")
            closed.append({**item, "核对版本": base["稿件SHA256"]})
            continue
        links = []
        for n in map(int, re.findall(r"L(\d+)", item["位置"])):
            if not 1 <= n <= len(old):
                raise ValueError(f"底稿行号越界 L{n}")
            tag, i, j, k, l = next(op for op in ops if op[1] <= n - 1 < op[2])
            if tag == "equal":
                k = k + n - 1 - i
                l = k + 1
            links.append(
                {
                    "原行": n,
                    "改后行": None if k == l else [k + 1, l],
                    "变化": {"delete": "移除或移动", "equal": "原行保留", "replace": "原行有改动"}[tag],
                    "改后摘录": "\n".join(new[k:l])[:200],
                }
            )
        record = dict(item)
        locations = repeated.get(item["问题"], [])
        if locations:
            pos = locations.pop(0)
            record["仍有相同提示"] = pos
        else:
            positions = [f"L{x['改后行'][0]}" for x in links if x["改后行"]]
            pos = "、".join(dict.fromkeys(positions)) or "需重定位"
        checks.append({**record, "对照": links, "复核状态": "按验收条件待核"})
        carry.append({**item, "位置": pos})
    for row in current["待核项"]:
        locations = repeated[row["问题"]]
        if row["位置"] in locations:
            locations.remove(row["位置"])
            uid = f"R{round_no + 1}-{row['编号']}"
            while uid in seen:
                uid += "N"
            seen.add(uid)
            carry.append({**row, "编号": uid})
    return {
        "底稿SHA256": base["稿件SHA256"],
        "稿件SHA256": current["稿件SHA256"],
        "轮次": round_no + 1,
        "原意见复核": checks,
        "待核项": carry,
        "历史结案": closed,
        **draft_diff(original, revised),
        "说明": "按底稿行号映射段落。移动、删除或不再触发规则都不能自动结案。复核原件后逐项登记结论。",
    }
