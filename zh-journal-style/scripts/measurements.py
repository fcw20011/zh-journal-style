"""Numeric and label comparisons shared by online and offline draft checks."""

import re
import unicodedata
from collections import Counter, defaultdict

_BOUNDS = {
    "不超过": "≤",
    "未超过": "≤",
    "没有超过": "≤",
    "不大于": "≤",
    "至多": "≤",
    "<=": "≤",
    "≤": "≤",
    "不少于": "≥",
    "不小于": "≥",
    "不低于": "≥",
    "未低于": "≥",
    "至少": "≥",
    ">=": "≥",
    "≥": "≥",
    "大于": ">",
    "超过": ">",
    "高于": ">",
    ">": ">",
    "小于": "<",
    "低于": "<",
    "少于": "<",
    "不足": "<",
    "<": "<",
}
_MEASURE = re.compile(
    r"(?:(?P<bound>" + "|".join(map(re.escape, _BOUNDS)) + r")\s*)?"
    r"(?<![\d.])(?P<number>[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)(?!\d|\.\d)\s*"
    r"(?P<unit>个百分点|%|毫秒|微秒|秒|分钟|分贝|赫兹|帧|块|条|段|张|次|位|比特|样本|"
    r"(?:[kMG]?Hz|[kMG]?B|[kMG]?bit/s|fps|dB|μs|ns|ms|min|s|h)(?![a-zA-Z]))?"
)
_UNIT_MAP = {"毫秒": "ms", "秒": "s", "微秒": "μs", "分钟": "min", "分贝": "dB", "赫兹": "Hz"}


def measurement_changes(a, b):
    """Surface changed contexts of retained numeric literals, without judging semantics."""

    def groups(text):
        text = unicodedata.normalize("NFKC", text).replace("−", "-").replace(r"\%", "%")
        text = text.replace(r"\,", "").replace("~", " ").replace("$", "")
        text = re.sub(r"\\(leq?|geq?)\b", lambda m: "≤" if m[1][0] == "l" else "≥", text)
        values = defaultdict(Counter)
        for m in _MEASURE.finditer(text):
            bound, number, unit = m.groups()
            key = _BOUNDS.get(bound, "") + number + _UNIT_MAP.get(unit, unit or "")
            values[number][key] += 1
        return values

    before, after = groups(a), groups(b)
    notes = []
    for number, old in before.items():
        if number not in after:
            continue
        new = after[number]
        if old.keys() == new.keys():
            # A repeated literal can change units without changing the set
            # of units. Pure additions/removals are already listed by changes().
            if old != new and sum(old.values()) == sum(new.values()):
                notes.append({"数值": number, "改前": list(old.elements()), "改后": list(new.elements())})
            continue
        if any(v != number for v in set(old) | set(new)):
            notes.append({"数值": number, "改前": list(old), "改后": list(new)})
    return notes


def changes(a, b):
    def values(text):
        t = unicodedata.normalize("NFKC", text).replace(r"\%", "%").replace(r"\,", "").replace("−", "-")
        return Counter(
            re.findall(
                r"\\(?:eqref|ref|cite\w*)\{[^}]+\}|\[[0-9,\s–-]+\]|(?:图|表|式)?[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?(?:%|[a-zA-Z]+)?",
                t,
            )
        )

    before, after = values(a), values(b)
    return {"减少": dict(before - after), "增加": dict(after - before)}
