"""Summarize explicitly declared independent units, never silently drop malformed rows."""

from collections import Counter, defaultdict
import csv
from decimal import Decimal, ROUND_HALF_UP
import math
import random
import re
from statistics import fmean, stdev

from audit_common import by_id, excerpt, fields, load_json, problem, report, sequence, string, text

INTERVAL = "95%CI"
DECIMALS = 2
REPS = 2000
SEED = 7301


def _format(x, digits):
    rounded = Decimal(str(x)).quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP)
    return f"{abs(rounded) if not rounded else rounded:.{digits}f}"


def _quantile(values, q):
    ordered = sorted(values)
    pos = (len(ordered) - 1) * q
    lower = math.floor(pos)
    upper = math.ceil(pos)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (pos - lower)


def _estimate(units, mode):
    # units are (unit estimate, numerator, denominator) records.
    if mode == "合并计数":
        return sum(u[1] for u in units) * 100 / sum(u[2] for u in units)
    values = [u[0] for u in units]
    if mode in ("单位等权", "均值"):
        return fmean(values)
    return _quantile(values, {"中位数": 0.5, "P95": 0.95, "P99": 0.99}[mode])


def _interval(a, mode, b=None, paired=False):
    rng = random.Random(SEED)
    draws = []
    for _ in range(REPS):
        indices = rng.choices(range(len(a)), k=len(a))
        value = _estimate([a[i] for i in indices], mode)
        if b is not None:
            other = [b[i] for i in indices] if paired else rng.choices(b, k=len(b))
            value = _estimate(other, mode) - value
        draws.append(value)
    return [_quantile(draws, 0.025), _quantile(draws, 0.975)]


def _csv(source):
    with source.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        cols = next(reader, [])
        if not cols or len(set(cols)) != len(cols) or any(k.strip() != k or not k for k in cols):
            raise ValueError("表头须唯一、非空且无首尾空白")
        rows = []
        for values in reader:
            if len(values) != len(cols):
                raise ValueError(f"CSV 第 {reader.line_num} 行列数不符")
            rows.append((reader.line_num, dict(zip(cols, values))))
    if not rows:
        raise ValueError("CSV 没有数据行")
    return set(cols), rows


def _options(plan, columns):
    fields(plan, ("分组列", "独立单位列", "指标"), ("有效条件", "对照", "核稿"))
    groups = [string(k) for k in sequence(plan["分组列"], "分组列", empty=True)]
    unit = string(plan["独立单位列"], "独立单位列")
    keep = plan.get("有效条件", {})
    if not isinstance(keep, dict) or any(not isinstance(x, str) for x in keep.values()):
        raise ValueError("有效条件须给出列名与字符串值")
    ids = groups + [unit]
    if unit != plan["独立单位列"] or groups != plan["分组列"]:
        raise ValueError("列名不能含首尾空格")
    if len(set(ids)) != len(ids) or (set(ids) | set(keep)) - columns:
        raise ValueError("请检查分组、独立单位、有效条件的列名，分组和单位列不能相同")
    specs = by_id(plan["指标"])
    for label, spec in specs.items():
        counts = "分子列" in spec
        keys = ["分子列", "分母列"] if counts else ["数值列"]
        fields(spec, ["编号", "汇总", *keys], ["小数位", "误差", "单位"])
        if not counts:
            string(spec.get("单位"), "单位（无量纲时填 1）")
        elif spec.get("单位", "%") != "%":
            raise ValueError("比率按 % 报告")
        choices = ("合并计数", "单位等权") if counts else ("均值", "中位数", "P95", "P99")
        if spec["汇总"] not in choices:
            raise ValueError(f"{label} 的汇总须选 {choices}")
        values = [string(spec[k], k) for k in keys]
        if values != [spec[k] for k in keys] or (
            "单位" in spec and spec["单位"] != spec["单位"].strip()
        ):
            raise ValueError("指标列名和单位不能含首尾空格")
        if (
            len(set(values)) != len(keys)
            or set(values) - columns
            or set(ids + list(keep)) & set(values)
        ):
            raise ValueError("指标列缺失、重复或与分组及筛选列重叠")
        digits = spec.get("小数位", DECIMALS)
        if type(digits) is not int or not 0 <= digits <= 9:
            raise ValueError("小数位须为 0 至 9 的整数")
        err = spec.get("误差", "无")
        if err not in ("SD", "SE", INTERVAL, "无"):
            raise ValueError("误差须为 SD、SE、95%CI 或无")
        if err in ("SD", "SE") and spec["汇总"] not in ("均值", "单位等权"):
            raise ValueError("SD/SE 在这里按独立单位的等权均值报告，其他汇总请另行选择")
    return groups, unit, keep, specs


def _group(obj, keys):
    fields(obj, keys)
    return tuple(string(obj[n], n) for n in keys)


def _unit(rows, spec):
    if "分子列" in spec:
        pairs = []
        for line, row in rows:
            v = [row[spec[k]].strip() for k in ("分子列", "分母列")]
            if not all(re.fullmatch(r"[0-9]{1,18}", s) for s in v):
                raise ValueError(f"L{line} 计数须为非负整数")
            a, b = map(int, v)
            if not b or a > b:
                raise ValueError(f"L{line} 分母为零或分子超过分母")
            pairs.append((a, b))
        x, y = [sum(col) for col in zip(*pairs)]
        return 100 * x / y, x, y
    vals = []
    for line, row in rows:
        raw = row[spec["数值列"]].strip()
        if not re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?", raw):
            raise ValueError(f"L{line} 空值、非数值或数值中混有单位")
        value = float(raw)
        if not math.isfinite(value) or abs(value) > 1e15:
            raise ValueError(f"L{line} 数值非有限或超出支持范围")
        vals.append(value)
    return fmean(vals), None, None


def _summarize(plan, rows, columns, issues):
    groups, key, keep, specs = _options(plan, columns)
    data = defaultdict(lambda: defaultdict(list))
    skipped, raw_counts = [], Counter()
    for n, row in rows:
        if any(row[k] != v for k, v in keep.items()):
            skipped.append(n)
            continue
        bucket = tuple(string(row[g], f"L{n} {g}") for g in groups)
        ident = string(row[key], f"L{n} {key}")
        data[bucket][ident].append((n, row))
        raw_counts[bucket] += 1
    if not data:
        raise ValueError("按有效条件筛选后没有可用行")
    summaries, lookup = [], {}
    for group, records in data.items():
        group_dict = dict(zip(groups, group))
        for label, spec in specs.items():
            pos = label + " " + str(group_dict)
            digits, mode = spec.get("小数位", DECIMALS), spec["汇总"]
            error = spec.get("误差", "无")
            entry = {
                "指标": label,
                "分组": group_dict,
                "汇总": mode,
                "误差": error,
                "独立单位数": len(records),
                "有效条件命中行数": raw_counts[group],
                "单位": spec.get("单位", "%"),
                "单位与行号": {k: [r[0] for r in rs] for k, rs in records.items()},
            }
            summaries.append(entry)
            table = {}
            for uid, batch in records.items():
                try:
                    table[uid] = _unit(batch, spec)
                except ValueError as exc:
                    issues.append(
                        problem("无效数据", pos + " " + uid, str(exc) + "，本组该指标未计算。")
                    )
            if len(table) != len(records):
                continue
            ordered = [table[k] for k in sorted(table)]
            n = len(ordered)
            estimate = _estimate(ordered, mode)
            if mode in ("合并计数", "单位等权"):
                entry["合计分子"] = sum(t[1] for t in ordered)
                entry["合计分母"] = sum(t[2] for t in ordered)
            entry["值"] = _format(estimate, digits)
            if n < 2:
                issues.append(problem("单个独立单位", pos, "仅描述本次观测，不估计组间离散度或区间。"))
            elif error in ("SD", "SE"):
                sd = stdev(t[0] for t in ordered)
                entry[error] = _format(sd if error == "SD" else sd / math.sqrt(n), digits)
            elif error == INTERVAL:
                if n > 5000:
                    issues.append(
                        problem("区间未算", pos, "单组超过 5000 个单位，请另行分配复算资源。")
                    )
                else:
                    low, high = _interval(ordered, mode)
                    entry.update({"区间下限": _format(low, digits), "区间上限": _format(high, digits)})
            lookup[label, group] = (table, entry, estimate)
    return groups, specs, summaries, lookup, skipped


def _paired_detail(a, b, first, second, overall, digits):
    # Direction is about the measured value, not a judgment about desirability.
    def direction(x, y):
        return "上升" if y > x else "下降" if y < x else "持平"

    summary = {t: 0 for t in ("上升", "下降", "持平")}
    opposite, same, detail = [], [], []
    for uid in sorted(a):
        x, y = a[uid][0], b[uid][0]
        sign = direction(x, y)
        summary[sign] += 1
        if sign == "持平":
            same.append(uid)
        elif overall and sign != direction(0, overall):
            opposite.append(uid)
        row = {
            "独立单位": uid,
            "基线行": first["单位与行号"][uid],
            "方案行": second["单位与行号"][uid],
            "基线值": _format(x, digits),
            "方案值": _format(y, digits),
            "差值": _format(y - x, digits),
            "方向": sign,
        }
        if a[uid][1] is not None:
            row.update({"基线计数": list(a[uid][1:]), "方案计数": list(b[uid][1:])})
        detail.append(row)
    return {"逐对方向": summary, "与整体反向的单位": opposite, "无变化的单位": same, "逐对明细": detail}


def _comparisons(config, groups, specs, lookup, issues):
    comparisons = {}
    for name, comp in by_id(config, allow_empty=True).items():
        fields(comp, ("编号", "指标", "基线", "方案", "配对"))
        if type(comp["配对"]) is not bool:
            raise ValueError("配对须明确填 true 或 false")
        label = string(comp["指标"])
        k1, k2 = (_group(comp[k], groups) for k in ("基线", "方案"))
        if label not in specs or k1 == k2:
            raise ValueError("请核对指标名，基线和方案须为不同分组")
        if (label, k1) not in lookup or (label, k2) not in lookup:
            issues.append(problem("对照缺失", name, "基线或方案无结果，本对照未计算。"))
            continue
        a, entry, x = lookup[label, k1]
        b, second, y = lookup[label, k2]
        paired = comp["配对"]
        if paired and set(a) != set(b):
            issues.append(
                problem(
                    "配对不完整",
                    name,
                    f"仅基线 {len(a.keys() - b.keys())} 个，仅方案 {len(b.keys() - a.keys())} 个。未截取交集。",
                )
            )
            continue
        if not paired and a.keys() & b.keys():
            issues.append(
                problem(
                    "跨组重号", name, "非配对对照有相同单位编号，核实是否相关或编号局部重复。未计算。"
                )
            )
            continue
        digits = specs[label].get("小数位", DECIMALS)
        result = {
            **comp,
            "差值": _format(y - x, digits),
            "基线单位数": len(a),
            "方案单位数": len(b),
            "单位": "百分点" if entry["单位"] == "%" else entry["单位"],
        }
        if paired:
            result.update(_paired_detail(a, b, entry, second, y - x, digits))
            if entry["误差"] in ("SD", "SE") and len(a) > 1:
                sd = stdev(b[uid][0] - a[uid][0] for uid in sorted(a))
                result["配对差" + entry["误差"]] = _format(
                    sd if entry["误差"] == "SD" else sd / math.sqrt(len(a)), digits
                )
        if entry["误差"] == INTERVAL and 2 <= min(len(a), len(b)) and max(len(a), len(b)) <= 5000:
            lo, hi = _interval(
                [a[k] for k in sorted(a)], entry["汇总"], [b[k] for k in sorted(b)], paired
            )
            result.update({"区间下限": _format(lo, digits), "区间上限": _format(hi, digits)})
        comparisons[name] = result
    return comparisons


def _crosscheck(draft, checks, groups, lookup, comps, issues):
    if not checks:
        return []
    if draft is None:
        raise ValueError("有核稿项时请显式提供 --draft")
    rows, result = text(draft).splitlines(), []
    for obj in sequence(checks, "核稿"):
        if not isinstance(obj, dict):
            raise ValueError("核稿项须为对象")
        by_comp = "对照" in obj
        sel = ["对照"] if by_comp else ["分组", "指标"]
        fields(obj, ["行", "原句", "字段", *sel])
        key = string(obj["字段"])
        expected_fields = (
            {"差值", "区间下限", "区间上限", "基线单位数", "方案单位数", "配对差SD", "配对差SE"}
            if by_comp
            else {"值", "独立单位数", "SD", "SE", "区间下限", "区间上限"}
        )
        if key not in expected_fields:
            raise ValueError("不支持的核稿字段 " + key)
        if by_comp:
            entry = comps.get(string(obj["对照"]), {})
        else:
            idx = (string(obj["指标"]), _group(obj["分组"], groups))
            entry = lookup[idx][1] if idx in lookup else {}
        quote, line = obj["原句"], obj["行"]
        why = excerpt(rows, line, quote)
        expected = entry.get(key)
        if expected is None:
            why = why or "未找到对应的统计值，先核对分组、口径或误差定义。"
        elif not why:
            cleaned = (
                quote.replace("\\%", "%").replace("％", "%").replace("−", "-").replace("\u00a0", " ")
            )
            value = str(expected)
            if key == "差值":
                rises = re.search(
                    r"(?:提高|增加|增长|提升|上升|高出|延长)(?:了|约|为){0,2}\s*[+-]?\d", cleaned
                )
                falls = re.search(
                    r"(?:下降|减少|降低|缩短|低于|低了)(?:了|约|为){0,2}\s*[+-]?\d", cleaned
                )
                if rises and float(expected) <= 0 or falls and float(expected) >= 0:
                    why = "增减方向与方案减基线的差值不符。"
                if falls and float(expected) < 0:
                    value = value.lstrip("-")
            expr = re.escape(value)
            count = key.endswith("单位数")
            unit = "" if count or entry["单位"] == "1" else entry["单位"]
            if key == "差值" and float(expected) > 0 and not falls:
                expr = r"\+?" + expr
            pattern = r"(?<![\d.+\-])" + expr + r"(?!\d|\.\d)"
            if unit:
                pattern += (
                    r"\s*"
                    + (r"(?:个\s*)?" if unit == "百分点" else "")
                    + re.escape(unit)
                    + r"(?![a-zA-Z0-9/])"
                )
            elif count:
                pattern = (
                    r"(?<![a-zA-Z])n\s*=\s*" + pattern
                    if re.search(r"(?<![a-zA-Z])n\s*=", cleaned)
                    else pattern + r"\s*(?:个|次|例|组|条|名)"
                )
            else:
                pattern += r"(?!\s*[%a-zA-Z])"
            if len(re.findall(pattern, cleaned)) != 1:
                why = "原句中的数值、精度或单位未唯一对应。"
            if not by_comp:
                symbols = re.findall(
                    r"(?<![A-Za-z])(?:SD|SE|SEM|CI)(?![A-Za-z])|标准差|标准误|置信区间",
                    cleaned,
                    flags=re.I,
                )
                intended = {
                    "SD": {"SD", "标准差"},
                    "SE": {"SE", "SEM", "标准误"},
                    INTERVAL: {"CI", "置信区间"},
                    "无": set(),
                }[entry["误差"]]
                if symbols and any(sym.upper() not in intended for sym in symbols):
                    why = "原句的误差类型与统计计划不符，需核对图注。"
                if entry["误差"] == INTERVAL and re.search(
                    r"(?<![\d.])(?!95(?:\.0+)?\s*%)\d{1,3}(?:\.\d+)?\s*%\s*(?:CI|置信区间)",
                    cleaned,
                    re.I,
                ):
                    why = "原句置信水平与统计计划不符。"
                for declared in re.findall(r"(?<![a-zA-Z])n\s*=\s*(\d+)", cleaned):
                    if int(declared) != entry["独立单位数"]:
                        why = "原句 n 与声明的独立单位数不符。"
            if by_comp and key == "差值" and entry.get("配对"):
                if re.search(
                    r"(?<!平)均(?:有|较|比|提高|增加|上升|降低|下降|减少|优)|每(?:个|一)|全部|所有|始终",
                    cleaned,
                ) and (entry["与整体反向的单位"] or entry["无变化的单位"]):
                    why = "原句有全称判断，但存在反向或无变化的配对单位。"
        result.append({**obj, "预期": expected, "匹配": not why})
        if why:
            issues.append(problem("读数回查", f"L{line}", why))
    return result


def audit(data, plan, draft=None):
    config = load_json(plan)
    try:
        columns, rows = _csv(data)
    except csv.Error as exc:
        raise ValueError("CSV 格式错误") from exc
    issues = []
    groups, specs, summaries, lookup, skipped = _summarize(config, rows, columns, issues)
    comps = _comparisons(config.get("对照", []), groups, specs, lookup, issues)
    checks = _crosscheck(
        draft, sequence(config.get("核稿", []), "核稿", True), groups, lookup, comps, issues
    )
    if draft and not checks:
        issues.append(problem("未绑定稿件", draft.name, "计划未给出核稿行，本次仅复算数据。"))
    return report(
        "统计",
        [data, plan, draft],
        issues,
        "按计划筛选，先在各独立单位内取均值或合并计数，再按指定方式跨单位汇总。"
        "分位数线性插值。SD 为样本标准差，SE 为均值标准误。差值为方案减基线。"
        "逐对方向按未舍入读数判断，不区分优劣。合并计数的总差不一定等于逐对差的均值。"
        "独立性、因果、显著性和语义归属未自动证明，行号对应 CSV 物理行末。",
        draft,
        记录数=len(rows),
        排除行=skipped,
        有效条件=config.get("有效条件", {}),
        独立单位列=config["独立单位列"],
        分组结果=summaries,
        对照结果=list(comps.values()),
        核稿=checks,
        区间方法={
            "范围": "仅当请求 95%CI 时使用，按独立单位百分位 bootstrap，配对时同步抽取。",
            "重采样次数": REPS,
            "种子": SEED,
        },
    )
