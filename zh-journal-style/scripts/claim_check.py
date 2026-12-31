"""Flag changes to explicit local contexts of retained readings, not scientific truth."""

from collections import defaultdict
from dataclasses import dataclass
import re
import unicodedata


# Each group captures an explicit, local description. Missing context alone is
# not evidence of a changed result (a table or earlier sentence may supply it).
_LABELS = {
    "统计量": {
        "平均值": "平均数|平均值|平均|均值",
        "最大值": "最大值|最大|最长|峰值",
        "最小值": "最小值|最小|最短",
        "中位数": "中位数|中位值|中位",
        "标准差": "标准差|标准偏差",
        "标准误": "标准误",
        "方差": "方差",
        "P95": "P95|95百分位",
        "P99": "P99|99百分位",
    },
    "方向": {
        "上升": "提高|提升|升高|上升|增加|增长|增大|升至|增至|上调|延长",
        "下降": "降低|下降|减少|减小|下滑|缩短|降至|减至|下调",
        "持平": "保持不变|持平",
    },
    "组别": {
        "白天": "白天|日间|白昼",
        "夜间": "夜间|夜晚|晚上",
        "训练集": "训练集",
        "测试集": "测试集",
        "开发集": "开发集",
        "留出集": "留出集",
        "校准集": "校准集",
        "验证集": "验证集",
        "调参集": "调参集",
        "标准帧": "标准帧",
        "紧凑帧": "紧凑帧",
        "固定步长": "固定步长",
        "自适应步长": "自适应步长",
        "处理前": "处理前",
        "处理后": "处理后",
        "筛选前": "筛选前",
        "筛选后": "筛选后",
        "基线": "基线方法|基线模型|基线",
        "所提方法": "本文方法|所提方法|本文模型|所提模型",
        "实验组": "实验组",
        "对照组": "对照组",
    },
    "指标": {
        s: re.escape(s)
        for s in (
            "误报率",
            "漏报率",
            "误检率",
            "漏检率",
            "检出率",
            "召回率",
            "准确率",
            "精确率",
            "恢复率",
            "成功率",
            "误码率",
            "错误率",
            "失败率",
            "PESQ",
            "STOI",
            "SNR",
            "F1",
            "EER",
            "PSNR",
            "时延",
            "耗时",
            "覆盖率",
            "误接受率",
        )
    },
}
_PATTERNS = {}
for _name, _groups in _LABELS.items():
    _tokens = {word: label for label, words in _groups.items() for word in words.split("|")}
    _PATTERNS[_name] = (re.compile("|".join(sorted(_tokens, key=len, reverse=True))), _tokens)

_GROUP = re.compile(r"(?:数据集|配置|模型|条件|方法)[A-Z]\d*|[A-Z]\d*(?:组|数据集)|[甲乙丙丁]组")
_BASIS = re.compile(
    r"(?:按|以|每)(语句|语音帧|采样帧|水印帧|帧|文件|样本|记录|用户|会话|包|次|句|段)"
    r"|(语句|语音帧|采样帧|水印帧|帧|句)(?=(?:级|的)?(?:恢复率|成功率|检出率|覆盖率|误接受率))"
)
_READING = re.compile(
    r"(?<![\d.A-Za-z])(?P<number>[-+]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)(?!\d|\.\d|百分位)"
    r"(?:(?:/|／)(?P<den>\d+)(?![\d.])|(?P<unit>个百分点|%|‰|毫秒|微秒|秒|分钟|分贝|赫兹"
    r"|(?:[kMG]?Hz|[kMG]?B|[kMG]?bit/s|fps|dB|μs|ns|ms|min|s|h)(?![a-zA-Z])))?"
)
_UNITS = {"毫秒": "ms", "微秒": "μs", "秒": "s", "分贝": "dB", "分钟": "min", "赫兹": "Hz"}
_EXCEPTION = re.compile(
    r"(?:但|然而|不过|却|其中|仅|除).{0,48}?(?:(?:未能?|不|没有)(?:达标|达到|通过|满足|符合|改善)|失败|退化|下降|降至|回落|下滑)"
)
_GENERAL = re.compile(r"(?:(?<!平)均|全部|始终|所有|一律|都)[^,]{0,16}?(?:达标|达到|满足|通过|成功|提高|提升|改善)")
_NEGATED = re.compile(r"(?:未能?|并非|并不|不曾|不能|不|没有|未见|无)(?:明显|显著|大幅|明显地|显著地)?$")
_TEST = re.compile(r"达到|满足|符合|通过(?:检验|测试)|达标")


@dataclass
class _Mention:
    line: int
    text: str
    tags: dict
    caveat: str = ""


def _clean(line):
    s = unicodedata.normalize("NFKC", line).replace("−", "-")
    s = re.sub(r"\\(?:label|cite\w*|ref|eqref)\{[^{}]*\}", "", s)
    s = re.sub(r"\\(?:text(?:bf|it)?|mathrm|mathbf|emph|ensuremath)\{([^{}]+)\}", r"\1", s)
    s = re.sub(r"\\[,;! ]|[~$\s]", "", s.replace(r"\%", "%"))
    return re.sub(r"(?<=\d),(?=\d{3}(?:\D|$))", "", s)


def _labels(left):
    labels = {}
    for field, (pattern, aliases) in _PATTERNS.items():
        labels[field] = []
        for hit in pattern.finditer(left):
            label = aliases[hit[0]]
            if field == "方向" and _NEGATED.search(left[:hit.start()]):
                # 未提高 is not evidence of a decrease.
                label = "未" + label
            labels[field].append(label)
    # Compare explicit predicates only. Dropping an unpaired description by
    # itself does not establish that a threshold was or was not met.
    labels["达标判断"] = [
        "否定" if _NEGATED.search(left[:m.start()]) else "肯定" for m in _TEST.finditer(left)
    ]
    named = _GROUP.findall(left)
    if named:
        labels["组别"] = named
    basis = [a or b for a, b in _BASIS.findall(left)]
    labels["计数对象"] = ["语句" if x == "句" else x for x in basis]
    return labels


def _readings(clause):
    readings = list(_READING.finditer(clause))
    if not readings:
        return
    # Distribute an explicit parallel construction only when counts match.
    first = clause[: readings[0].start()]
    parallel = (
        len(readings) > 1
        and "分别" in first
        and all(
            re.fullmatch(r"(?:、|和|与|及|以及)", clause[a.end() : b.start()])
            for a, b in zip(readings, readings[1:])
        )
    )
    if parallel:
        labels = _labels(first[-48:])
        for i, m in enumerate(readings):
            tags = {
                k: v[i] if len(v) > 1 else v[0] for k, v in labels.items() if len(v) in (1, len(readings))
            }
            yield m, tags
        return
    start = 0
    for m in readings:
        left = clause[max(start, m.start() - 36) : m.start()]
        start = m.end()
        tags = {k: v[-1] for k, v in _labels(left).items() if v}
        # Postposed verdicts such as “95%仍未达标” have no predicate to the
        # left of the reading. Only attach an immediately adjacent verdict.
        suffix = re.match(r"(?:仍|也|已|已经|尚)?(未能?|没有|不)?(?:达标|通过检验|通过测试)", clause[m.end():])
        if suffix and "达标判断" not in tags:
            tags["达标判断"] = "否定" if suffix[1] else "肯定"
        if left.endswith(("从", "由")):
            tags["数值角色"] = "起点"
        elif left.endswith(("至", "到")):
            tags["数值角色"] = "终点"
        yield m, tags


def _mentions(text):
    groups = defaultdict(list)
    for line_no, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("%"):
            continue
        cleaned = _clean(line)
        for sentence in re.split(r"[。!?;]", cleaned):
            # Only suspect a dropped exception when the revised sentence
            # explicitly generalises and retains a comparable measurement.
            caveat = ""
            if _EXCEPTION.search(sentence):
                caveat = "原有例外"
            elif _GENERAL.search(sentence) and not re.search(
                r"并非|并不|不能|并未|除|未必|不都|不全|不是|没有|(?:未能?|不)(?:达|满足|通过|符合|提升|提高|成功|改善)", sentence
            ):
                caveat = "概括全部"
            for clause in sentence.split(","):
                for m, tags in _readings(clause):
                    number, den, unit = m.group("number", "den", "unit")
                    if den:
                        tags["分母"] = den
                    if not tags or (not unit and not den and not {"统计量", "指标"} & tags.keys()):
                        continue
                    key = number + _UNITS.get(unit, unit or "") + ("/…" if den else "")
                    excerpt = clause[max(0, m.start() - 50) : m.end() + 30]
                    if caveat:
                        marker = (_EXCEPTION if caveat == "原有例外" else _GENERAL).search(sentence)
                        excerpt = sentence[max(0, marker.start() - 45) : marker.end() + 25]
                    groups[key].append(_Mention(line_no, excerpt, tags, caveat))
    return groups


def _residual(left, right):
    """Pair and discard occurrences whose local contexts are unchanged."""

    def key(entry):
        return tuple(sorted(entry.tags.items())), entry.caveat

    counts = defaultdict(int)
    for entry in right:
        counts[key(entry)] += 1
    for entry in left:
        if counts[key(entry)]:
            counts[key(entry)] -= 1
        else:
            yield entry


def compare_claims(before: str, after: str) -> list[dict]:
    """Compare unambiguous readings within clauses. Output is advisory only."""
    old, new = _mentions(before), _mentions(after)
    notices = []
    for value, rows in old.items():
        if value not in new:
            continue
        # Match unchanged occurrences first. Do not guess how duplicate
        # observations in two paragraphs should be aligned.
        removed = list(_residual(rows, new[value]))
        added = list(_residual(new[value], rows))
        if len(removed) != 1 or len(added) != 1:
            continue
        a, b = removed[0], added[0]
        diff = {key: [v, b.tags[key]] for key, v in a.tags.items() if key in b.tags and b.tags[key] != v}
        if a.caveat == "原有例外" and b.caveat == "概括全部":
            diff["例外待复核"] = [a.caveat, b.caveat]
        if diff:
            notices.append(
                {
                    "数值": value,
                    "类别": list(diff),
                    "改前": {"行": a.line, "片段": a.text},
                    "改后": {"行": b.line, "片段": b.text},
                    "变化": diff,
                }
            )
    return notices
