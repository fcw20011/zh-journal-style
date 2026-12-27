"""Bind independent reading notes to a fixed set of author-provided files."""

from collections import Counter
from difflib import SequenceMatcher
import hashlib
import json
import re

from audit_common import by_id, excerpt, fields, load_json, problem, report, stamp, string, text
from revision_check import recheck


def _identity(value):
    value = string(value, "审读标识")
    if not re.fullmatch(r"[\w.-]{1,80}", value):
        raise ValueError("审读标识可用中文、字母、数字、点、短横或下划线")
    return value


def _issue(name, raw, files, draft):
    fields(raw, ("编号", "位置", "问题", "依据", "验收条件"), ("级别", "文件"))
    for k in raw:
        string(raw[k], k)
    file = raw.get("文件", draft.name)
    if file not in files:
        raise ValueError("位置所指文件不在审读材料中 " + file)
    location = raw["位置"]
    references = list(map(int, re.findall(r"L(\d+)", location)))
    if references and files[file].suffix.lower() in (".md", ".txt", ".tex", ".bib", ".csv"):
        length = len(text(files[file]).splitlines())
        if not all(1 <= n <= length for n in references):
            raise ValueError("材料行号越界 " + file + " " + location)
    return {
        **raw,
        "编号": name + "/" + raw["编号"],
        "审读标识": name,
        "文件": file,
        "原位置": location,
        "位置": location if file == draft.name else "附属材料需另核",
        "材料角色": "正文" if file == draft.name else "附属材料",
    }


def collect_reviews(draft, parts=(), reports=()):
    materials = [draft, *sorted(parts, key=lambda p: p.name)]
    files = {p.name: p for p in materials}
    if len({k.casefold() for k in files}) != len(materials):
        raise ValueError("审读文件须使用不同的文件名")
    if any(not p.stat().st_size for p in materials):
        raise ValueError("存在空白材料")
    inventory = [stamp(p) for p in materials]
    token = hashlib.sha256(
        json.dumps(inventory, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    people, merged = {}, []
    for source in reports:
        raw = load_json(source)
        fields(raw, ("审读标识", "材料SHA256", "意见"), ("范围",))
        name = _identity(raw["审读标识"])
        if name in people:
            raise ValueError("同一审读标识重复提交 " + name)
        if raw["材料SHA256"] != token:
            raise ValueError("意见所据的审读材料不一致 " + source.name)
        rows = by_id(raw["意见"], allow_empty=True)
        people[name] = {
            "报告": stamp(source),
            "意见数": len(rows),
            "范围": string(raw.get("范围", "未说明")),
        }
        merged.extend(_issue(name, r, files, draft) for r in rows.values())
    positions = Counter((r["文件"], r["原位置"]) for r in merged)
    groups = [
        {
            "文件": file,
            "位置": pos,
            "意见": [r["编号"] for r in merged if (r["文件"], r["原位置"]) == (file, pos)],
        }
        for (file, pos), n in positions.items()
        if n > 1
    ]
    return report(
        "汇总审读" if reports else "审读清单",
        [*materials, *reports],
        merged,
        "清单锁定文件名和原始字节，不生成审稿意见。不同标识不能证明独立审读。"
        "同一位置的分歧保留，按原材料裁定。附属材料的位置不映射到正文行。",
        draft,
        材料SHA256=token,
        材料=inventory,
        审读记录=people,
        同位置意见=groups,
        空白报告={"审读标识": "", "范围": "", "材料SHA256": token, "意见": []},
        轮次=0,
        历史结案=[],
    )


def _check_reply(item, reply, old, new, unchanged, issues):
    uid = item["编号"]
    record = {k: item[k] for k in ("编号", "问题", "验收条件", "位置", "对照")}
    for k in ("审读标识", "文件", "原位置", "依据", "仍有相同提示"):
        if k in item:
            record[k] = item[k]
    if reply is None:
        issues.append(problem("未回复", uid, "请填写处理方式、答复与可核对的依据。"))
        return {**record, "核对": "待填写"}
    fields(reply, ("编号", "处理", "答复"), ("行", "原句", "依据"))
    mode = string(reply["处理"])
    answer = string(reply["答复"])
    if mode not in ("已修改", "澄清", "未采纳", "拟补充"):
        raise ValueError("未知处理方式 " + mode)
    if ("行" in reply) != ("原句" in reply):
        raise ValueError("修订行和原句需要同时提供")
    basis = string(reply["依据"]) if "依据" in reply else ""
    why = None
    if "行" in reply:
        why = excerpt(new, reply["行"], reply["原句"])
    if mode == "已修改":
        if item.get("材料角色") == "附属材料":
            why = "附属材料有改动须另核新旧原件，不能用正文行替代"
        elif "行" not in reply:
            why = "未提供修订稿的行和原句"
        elif not why and (reply["行"] in unchanged or reply["原句"] in old):
            why = "所指句子在原稿已存在或该行无变更，请核对实际改动"
    elif mode == "拟补充":
        why = "拟补充的内容不能当作已完成的修改"
    elif mode == "未采纳" and not basis:
        why = "未采纳须说明具体依据，原句位置本身不足以解释取舍"
    elif not basis and "行" not in reply:
        why = "请给出澄清依据或指向对应原句"
    if mode != "已修改" and re.search(r"已(?:经)?(?:补[写充做]|修改|完成|更正|新增|修订)", answer):
        why = "答复中的完成表述与处理状态需对读"
    if why:
        issues.append(problem("回复待核", uid, why))
    return {**record, "回复": reply, "核对": why or "有定位或说明，仍需按验收条件复核"}


def _reviewed(current, path):
    """A later human disposition is valid only for the exact same manuscript and questions."""
    if path is None:
        return current["待核项"], []
    saved = load_json(path)
    version = current["稿件SHA256"]
    if (
        saved.get("稿件SHA256") != version
        or saved.get("底稿SHA256") != version
        or type(saved.get("轮次")) is not int
        or saved["轮次"] <= current["轮次"]
    ):
        raise ValueError("请提供在相同修订稿上完成的后续 recheck 记录")
    active = by_id(saved.get("待核项"), allow_empty=True)
    closed = by_id(saved.get("历史结案"), allow_empty=True)
    if active.keys() & closed.keys():
        raise ValueError("复核记录同时列出结案与待核的相同编号")
    decisions = []
    for item in current["待核项"]:
        uid = item["编号"]
        found = active.get(uid) or closed.get(uid)
        if not found or any(
            item.get(k) != found.get(k) for k in ("问题", "验收条件", "依据", "原位置")
        ):
            raise ValueError("本轮问题、验收条件或原始依据与复核记录不一致 " + uid)
        if uid in closed:
            if found.get("核对版本") != version or found.get("处理结论") not in ("已解决", "不适用"):
                raise ValueError("不能沿用其他版本或状态的处理结论 " + uid)
            decisions.append(
                {
                    "编号": uid,
                    "处理结论": found["处理结论"],
                    "复核依据": string(found.get("复核依据"), "复核依据"),
                }
            )
    return list(active.values()), decisions


def response(before, after, issues_path, replies_path=None, reviewed=None):
    base = load_json(issues_path)
    if base.get("类型") not in (None, "汇总审读"):
        raise ValueError("请提供真实的审读意见或复审记录，不能使用材料清单或其他检查报告")
    by_id(base.get("待核项"), allow_empty=True)
    comparison = recheck(before, after, issues_path)
    checks = by_id(comparison["原意见复核"], allow_empty=True)
    replies = {}
    if replies_path:
        raw = load_json(replies_path)
        fields(raw, ("回复",), ("稿件SHA256", "底稿SHA256"))
        for k in ("稿件SHA256", "底稿SHA256"):
            if k in raw and comparison[k] != raw[k]:
                raise ValueError("回复所据稿件版本不一致 " + k)
        replies = by_id(raw["回复"], allow_empty=True)
        if extra := replies.keys() - checks.keys():
            raise ValueError("回复包含无对应未结意见的编号 " + str(sorted(extra)))
    old, new = text(before), text(after).splitlines()
    matcher = SequenceMatcher(None, old.splitlines(), new, autojunk=False)
    same = {
        n
        for tag, _, _, k, end in matcher.get_opcodes()
        if tag == "equal"
        for n in range(k + 1, end + 1)
    }
    pending = []
    results = [
        _check_reply(item, replies.get(uid), old, new, same, pending) for uid, item in checks.items()
    ]
    outstanding, decisions = _reviewed(comparison, reviewed)
    new_items = [r for r in outstanding if r["编号"] not in checks]
    for r in new_items:
        pending.append(problem("修订稿新提示", r["编号"], r["问题"]))
    return report(
        "返修回复",
        [before, after, issues_path, replies_path, reviewed],
        pending,
        "逐条核对回复及修订稿中的明示位置。未判断意见是否成立，也未自动结案。"
        "改稿复核保留初次对照，另列本轮复核人已登记的结论和仍待复核的编号。",
        after,
        逐项答复=results,
        改稿复核=comparison,
        登记结论=decisions,
        仍待复核编号=[row["编号"] for row in outstanding],
        仍待复核数=len(outstanding),
        已提供回复数=len(replies),
        新提示=new_items,
        底稿SHA256=comparison["底稿SHA256"],
    )
