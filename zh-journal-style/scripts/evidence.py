"""Read-only, line-anchored manuscript inventory. No TeX execution or external reads."""

import hashlib
from collections import defaultdict
from pathlib import Path
import re

_SCOPE = (
    "仅扫描给定 UTF-8 文件的常见单行标记，不展开宏、子文件、图片或外部文献库。"
    "候选句按行及中文句末切分，同句引用只供定位。文献真实性、原文支持性和实验结论均待核实。"
)
_HEAD = re.compile(
    r"\\(chapter|section|subsection|subsubsection|paragraph)\*?\s*"
    r"(?:\[[^]]*\])?\s*\{((?:[^{}]|\{[^{}]*\})+)\}"
)
_TEXT_HEAD = re.compile(
    r"(?:\d+(?:\.\d+)*(?:[、． ]+|\.(?!\d))|[一二三四五六七八九十]+、|第[一二三四五六七八九十\d]+章)"
    r"[^\n，。；]{1,50}$"
)
_ENV = re.compile(
    r"\\(begin|end)\{(figure|table|longtable|equation|align|gather|multline)\*?\}"
    r"|\\label\s*\{([^{}]+)\}"
)
_REF = re.compile(
    r"\\(ref|eqref|autoref|pageref|nameref|[cC]ref|[cC]pageref|subref|"
    r"(?:[a-zA-Z]*[cC]ite[a-zA-Z]*|bibitem))\*?\s*(?:\[[^\]]*\]\s*){0,2}\{([^{}]+)\}"
)
_VISIBLE = re.compile(r"(?<![图表])([图表])\s*(\d+(?:[.-]\d+)*)|(?:公式|式)\s*[（(]\s*(\d+)\s*[）)]")
_CAPTION = re.compile(r"^(?:!\[)?([图表])\s*(\d+(?:[.-]\d+)*)(?=\s|[:：\]　]|$)")
_ENV_NAMES = {
    "figure": "图",
    "table": "表",
    "longtable": "表",
    "equation": "式",
    "gather": "式",
    "multline": "式",
    "align": "式",
}
_PANDOC_KEY = r"[A-Za-z0-9_][\w.:-]*"
_BOUNDARY = re.compile(
    r"未能|未达|未覆盖|未验证|未通过|未满足|未显著|仅在|仅限|限于|例外|除外|退化|回落|失效|失败|局限|仍需|不适用|无法|不足以|不能|不满足"
)
_CONDITION = re.compile(
    r"(?:在|当|若|对于|针对)[^，。；]{1,45}?(?:条件下|场景下|数据集上|时|下|中|上)(?=[，。、\s]|$)|"
    r"(?:样本量|分母|阈值|样本数|测试集)[^，。；]{1,20}|"
    r"[A-Za-zΔδ]\s*(?:[=><≥≤]|\\[gl]eq?)\s*[\d.]+"
)
_RESULT = re.compile(
    r"结果表明|实验表明|实验显示|结果显示|证明了|表明|显著|均优于|全部达标|保证实时|提高|提升|增长|降低|下降|"
    r"高于|优于|低于|改善|达到|最优|最佳|满足|保持稳定|先升后降|"
    r"(?:准确率|恢复率|检出率|召回率|性能|延迟|时延|耗时|误差|F1|PESQ|EER)[^。；]{0,24}\d|"
    r"\d(?:\.\d+)?\s*(?:\\?%|百分点|ms\b|dB\b)"
)
_EXT = re.compile(r"\\(input|include|subfile|bibliography|addbibresource)\s*(?:\[[^]]*\])?\{([^{}]+)\}")


def _visible(text, tex, *, keep_blanks=False):
    """Preserve physical line numbers, including within fenced code and comments."""
    fence = None
    for n, line in enumerate(text.splitlines(), 1):
        if fence:
            if re.search(fence, line):
                fence = None
            continue
        if keep_blanks and not line.strip():
            yield n, ""
            continue
        if tex:
            line = re.sub(r"\\verb\*?([^a-zA-Z\s]).*?\1", "", line)
            line = re.sub(r"(?<!\\)((?:\\\\)*)%.*", r"\1", line)
            start = re.search(r"\\begin\{(verbatim\*?|lstlisting|minted|comment)\}", line)
            if start:
                end = re.escape(r"\end{" + start[1] + "}")
                if not re.search(end, line[start.end() :]):
                    fence = end
                continue
            if r"\end{document}" in line:
                yield n, line.split(r"\end{document}", 1)[0].strip()
                break
        else:
            start = re.match(r"^\s*(`{3,}|~{3,})", line)
            if start:
                fence = r"^\s*" + start[1][0] + "{" + str(len(start[1])) + r",}\s*$"
                continue
            line = re.sub(r"<!--.*?-->", "", line)
            if "<!--" in line:
                fence = "-->"
                line = line.split("<!--", 1)[0]
            line = re.sub(r"(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)", "", line)
        if line.strip():
            yield n, line.strip()


def _heading(line, tex):
    if tex:
        m = _HEAD.match(line)
        if m:
            return m[1], m[2], line[m.end() :]
        if line.startswith(r"\begin{abstract}"):
            return "abstract", "摘要", line[len(r"\begin{abstract}") :]
    else:
        m = re.match(r"^(#{1,6})\s+(.+?)(?:\s+#+)?$", line)
        if m:
            return "h" + str(len(m[1])), m[2], ""
        if _TEXT_HEAD.fullmatch(line) or line in {
            "摘要",
            "引言",
            "方法",
            "实验",
            "实验结果",
            "讨论",
            "结论",
            "结论与展望",
            "总结与展望",
            "结语",
            "结束语",
            "结论与讨论",
            "参考文献",
            "附录",
            "致谢",
            "References",
        }:
            return "文本标题", line, ""
    return None


def _citations(line):
    """Recognize explicit Markdown citations and bounded numeric ranges."""
    for block in re.finditer(r"\[([^\]]+)\](?!\s*[\[(])", line):
        part = block[1]
        if "@" in part:
            for key in re.findall(r"(?<!\w)@(" + _PANDOC_KEY + ")", part):
                yield "交叉引用" if key.startswith(("fig:", "tbl:", "eq:", "sec:")) else "文献", key
        elif re.fullmatch(r"\d{1,5}(?:\s*[,，–-]\s*\d{1,5})*", part):
            for piece in re.split(r"\s*[,，]\s*", part):
                lo, *rest = re.split(r"\s*[-–]\s*", piece)
                if not rest:
                    yield "文献", lo
                elif 0 <= int(rest[0]) - int(lo) < 100:
                    for i in range(int(lo), int(rest[0]) + 1):
                        yield "文献", str(i)


def _refs(s, tex):
    for match in _REF.finditer(s):
        cmd = match[1]
        if cmd in ("bibitem", "nocite"):
            continue
        group = "文献" if "cite" in cmd.lower() else "交叉引用"
        for key in match[2].split(","):
            if key.strip():
                yield group, key.strip()
    if not tex:
        yield from _citations(s)
        for key in re.findall(r"\]\(#([^)]+)\)", s):
            yield "交叉引用", key
    for m in _VISIBLE.finditer(s):
        yield "交叉引用", ("式" + m[3] if m[3] else m[1] + m[2])


def _scan(path, keep_keys=False):
    path = Path(path)
    tex = path.suffix.lower() == ".tex"
    raw = path.read_bytes()
    text = raw.decode("utf-8-sig")
    lines = list(_visible(text, tex))
    result = {"文件": str(path), "稿件SHA256": hashlib.sha256(raw).hexdigest(), "范围": _SCOPE}
    headings, claims, external = [], [], []
    defs, refs = defaultdict(list), defaultdict(list)
    types = {}
    env, title, bibliography = "", "", False
    start = next((n for n, s in lines if tex and r"\begin{document}" in s), 0)
    for n, line in lines:
        for cmd, key in _EXT.findall(line):
            external.append({"行": n, "命令": cmd, "目标": key, "状态": "未读取"})
        if n < start:
            continue
        if tex and n == start:
            line = line.partition(r"\begin{document}")[2].strip()
        if not tex:
            for key in re.findall(r"\{#([^\s}]+)[^}]*\}", line):
                defs["交叉引用", key].append(n)
        heading = _heading(line, tex)
        if heading:
            level, title, line = heading
            title = re.sub(r"\s*\{#[^}]+\}$", "", title)
            headings.append({"行": n, "级别": level, "标题": title})
            bibliography = bool(re.search(r"(?:参考文献|References)\s*$", title, re.I))
        if r"\begin{thebibliography}" in line:
            bibliography = True
        if r"\end{thebibliography}" in line:
            bibliography = False
        for cmd, key in _REF.findall(line):
            if cmd == "bibitem":
                defs["文献", key.strip()].append(n)
        if bibliography:
            m = re.match(r"^\[(\d+)\]", line)
            if m:
                defs["文献", m[1]].append(n)
            continue
        if not tex:
            cap = _CAPTION.match(line)
            if cap and not re.match(r"\s*(?:显示|表明|给出|所示|中|为|说明|可见)", line[cap.end() :]):
                types[cap[1] + cap[2]] = cap[1]
                defs["交叉引用", cap[1] + cap[2]].append(n)
                line = line[cap.end() :]
        inside = bool(env)
        for action, name, key in _ENV.findall(line):
            if action:
                env = name if action == "begin" else ""
                inside = inside or bool(env)
            elif key.strip():
                defs["交叉引用", key.strip()].append(n)
                if env:
                    types[key.strip()] = _ENV_NAMES[env]
        for number in re.findall(r"\\tag\*?\{(\d+)\}", line):
            types["式" + number] = "式"
            defs["交叉引用", "式" + number].append(n)
        for s in re.findall(r"[^。！？；]+[。！？；]?", line):
            links = list(dict.fromkeys(_refs(s, tex)))
            for k in links:
                if not refs[k] or refs[k][-1] != n:
                    refs[k].append(n)
            if inside or s.lstrip().startswith(("|", r"\caption", r"\begin", r"\end")):
                continue
            cue, boundary = _RESULT.search(s), _BOUNDARY.search(s)
            if cue or boundary:
                claims.append(
                    {
                        "行": n,
                        "章节": title,
                        "类别": "边界或例外" if boundary else "结果候选",
                        "片段": s.strip()[:210],
                        "条件线索": _CONDITION.findall(s)[:4],
                        "同句引用": [key for group, key in links],
                        "_keys": links,
                    }
                )
    result.update({"章节": headings, "未展开": external})
    for group in ("交叉引用", "文献"):
        rows = []
        for g, key in dict.fromkeys([*refs, *defs]):
            if g != group:
                continue
            pos = defs.get((g, key), [])
            rows.append(
                {
                    "键": key,
                    "类型": types.get(key, "标签") if g == "交叉引用" else "文献",
                    "引用行": refs.get((g, key), []),
                    "定义行": pos,
                    "状态": "单文件未定位" if not pos else "多处定义" if len(pos) > 1 else "已定位",
                }
            )
        result[group] = rows
    for claim in claims:
        claim["关联定义行"] = sorted({n for k in claim["_keys"] for n in defs.get(k, [])})
        if not keep_keys:
            del claim["_keys"]
    result["候选主张"] = claims
    return result


def outline(path: Path, parts=()) -> dict:
    data = evidence(path, parts)
    data.pop("候选主张")
    return data


def evidence(path: Path, parts=()) -> dict:
    if not parts:
        return _scan(path)
    paths = [Path(p).resolve() for p in [path, *parts]]
    if len(set(paths)) != len(paths):
        raise ValueError("主稿与子文件不能重复列入")
    scans = [_scan(p, keep_keys=True) for p in paths]
    result = {
        "文件": str(path),
        "稿件SHA256": scans[0]["稿件SHA256"],
        "文件清单": [{"文件": d["文件"], "SHA256": d["稿件SHA256"]} for d in scans],
        "范围": "仅联查显式指定的文件，按传入顺序列出。稿件SHA256 指主文件。未执行宏，未自动跟随外部引用。"
        "未展开列出源文件中的指令，实际已读文件见文件清单。引用定位不能证明内容支持。",
    }
    for group in ("章节", "未展开", "候选主张"):
        result[group] = [{**row, "文件": d["文件"]} for d in scans for row in d[group]]
    definitions = {}
    for group in ("交叉引用", "文献"):
        index = {}
        for d in scans:
            for row in d[group]:
                key = row["键"]
                dest = index.setdefault(key, {"键": key, "类型": row["类型"], "引用位置": [], "定义位置": []})
                if row["定义行"]:
                    dest["类型"] = row["类型"]
                for kind in ("引用", "定义"):
                    dest[kind + "位置"].extend({"文件": d["文件"], "行": n} for n in row[kind + "行"])
        for key, row in index.items():
            pos = row["定义位置"]
            row["状态"] = "已读文件未定位" if not pos else "多处定义" if len(pos) > 1 else "已定位"
            definitions[group, key] = pos
        result[group] = list(index.values())
    for claim in result["候选主张"]:
        claim.pop("关联定义行")
        claim["关联定义位置"] = [loc for key in claim.pop("_keys") for loc in definitions.get(key, [])]
    return result


def review(path: Path) -> dict:
    data = _scan(path)
    items = []

    def add(loc, problem, criterion):
        items.append({"编号": f"M{len(items) + 1:03d}", "位置": loc, "问题": problem, "验收条件": criterion})

    for entry in data["未展开"]:
        add(
            f"L{entry['行']}",
            f"外部材料未展开（{entry['目标']}）",
            "核对实际引入文件及其版本。无法取得时保留未核状态。",
        )
    for group in ("交叉引用", "文献"):
        for row in data[group]:
            if row["状态"] == "已定位":
                continue
            lines = row["定义行"] or row["引用行"]
            criterion = (
                "到全稿及文献库核对唯一条目，另查原文是否支持引用句。"
                if group == "文献"
                else "在全稿中定位唯一定义，复核编译后的编号、引用对象及正文。"
            )
            add(
                "、".join(f"L{x}" for x in dict.fromkeys(lines)),
                group + " " + row["键"] + " " + row["状态"],
                criterion,
            )
    for claim in data["候选主张"]:
        s = claim["片段"]
        # A stated absence of testing is a limitation, not itself a positive result.
        assertion = re.sub(
            r"(?:尚未|未|没有|未曾)(?:开展|进行|执行|检验|评估|做)(?:过)?(?:统计)?显著性(?:检验|测试|分析)?", "", s
        )
        if re.search(r"显著(?:性|地|提高|提升|降低|优于|下降|改善|差异)|差异(?:并)?不显著", assertion):
            add(
                f"L{claim['行']}",
                "核对显著性表述依据：" + s[:80],
                "无论差异是否显著，统计判断均应给出检验、样本和结果的位置。仅描述幅度时使用具体差异。",
            )
        if any(
            re.search(r"最优|(?<!平)均(?:优于|满足)|全部达标|所有.*?均|始终|保证实时", part)
            and not re.search(r"并非|并不|并未|并不能|不能保证|无法保证|不保证|并不是|未必|不都", part)
            for part in re.split("[，,]", s)
        ):
            add(
                f"L{claim['行']}",
                "核对概括范围：" + s[:80],
                "逐组核对比较基准、判据和失败样本，确认概括与实际覆盖范围相符。",
            )
    return {k: data[k] for k in ("文件", "稿件SHA256", "范围")} | {
        "待核项": items,
        "候选主张数": len(data["候选主张"]),
        "边界候选行": sorted({x["行"] for x in data["候选主张"] if x["类别"] == "边界或例外"}),
        "说明": "这里只列可自动定位的复核目标。未列出的问题、文献内容与论证强度仍需审读。",
    }
