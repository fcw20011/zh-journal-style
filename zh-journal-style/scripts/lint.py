"""Line-anchored style hints for one UTF-8 manuscript. No TeX execution or file expansion."""

import hashlib
from pathlib import Path
import re

from evidence import _EXT, _heading, _visible


CJK_RE = re.compile(r"[\u3400-\u9fff]")
_END = re.compile(r"\\(?:printbibliography|bibliography|appendix|backmatter)\b|\\begin\{(?:thebibliography|appendices)\}")
_NUMBERED = re.compile(r"^(?:第[一二三四五六七八九十\d]+章|[一二三四五六七八九十]+、|\d+(?:\.\d+)*[.、．]?)\s*")
_FINAL = re.compile(r"(?:结论|结语|结束语|总结)(?:[与和及]?(?:展望|讨论|未来工作|建议))?")
_PAPER_TITLE = re.compile(r"\\title\*?\s*(?:\[[^]]*\]\s*)?\{((?:[^{}]|\{[^{}]*\})+)\}")
_END_HEAD = re.compile(r"参考文献(?:\s*[（(]?References[）)]?)?|致\s*谢|附录.*|References|Appendix.*|Acknowledg[e]?ments?", re.I)
_LEVEL = {"chapter": 0, "section": 1, "subsection": 2, "subsubsection": 3, "paragraph": 4, "文本标题": 1}
_LEAD = re.compile(
    r"^(?:\\noindent\s*)?(?:\\textbf\s*\{|\*\*|__)?\s*"
    r"([（(]?\d{1,2}[）)])\s*([^。；，：:!?！？}*\n]{2,28})(?=}|[*：:。]|__|$)"
)
_EQ = r"[\s~]*(?:\\eqref\*?\s*\{[^}]+\}|[（(]\s*(?:\\ref\*?\s*\{[^}]+\}|\d+(?:[.-]\d+)*[a-z]?)\s*[）)])"
_CITE = (
    r"(?:\\[a-zA-Z]*[cC]ite[a-zA-Z]*\*?\s*(?:\[[^\]]*\]\s*){0,2}\{[^{}]+\}"
    r"|\^?\[\d+(?:\s*[,，\-–]\s*\d+)*\])"
)
_AUTHOR = re.compile(r"(?<![A-Za-z])[A-Z][A-Za-z\-]+(?:\s*和\s*[A-Z][A-Za-z\-]+|\s*等人?)")
_UNIT = re.compile(r"(?<![A-Za-z\d])[-+]?\d+(?:\.\d+)?\s*(?:\\?%|％|个百分点|毫秒|分贝|秒|(?:ms|μs|s|dB|Hz|MB)(?![A-Za-z]))")


def _title(title):
    title = re.sub(r"\\[a-zA-Z]+\*?\{([^{}]+)\}", r"\1", title)
    title = re.sub(r"\s*\{#[^}]*\}$", "", title).strip(" *_")
    return _NUMBERED.sub("", title).strip()


def body_rows(text, tex):
    """Retain physical line numbers and paragraph breaks in the visible main text."""
    rows = list(_visible(text, tex, keep_blanks=True))
    if tex:
        for i, (n, line) in enumerate(rows):
            if r"\begin{document}" in line:
                rows = rows[i:]
                rows[0] = n, line.split(r"\begin{document}", 1)[1].strip()
                break
    for n, line in rows:
        if tex and (stop := _END.search(line)):
            if line[:stop.start()].strip():
                yield n, line[:stop.start()].strip()
            return
        head = _heading(line, tex)
        if (head and _END_HEAD.fullmatch(_title(head[1]))) or (
            not tex and re.fullmatch(r"附录(?:[A-Za-z\d一二三四五六七八九十]+)?(?:[ 　：:].*)?|致\s*谢|References|参考文献", line, re.I)
        ):
            return
        yield n, line


def _paper_title(text, tex, headings):
    """Treat an unambiguous top-level Markdown title only as a candidate."""
    if tex:
        for n, line in _visible(text, True):
            if m := _PAPER_TITLE.match(line):
                return {"行": n, "标题": m[1], "来源": "title"}
    elif headings and headings[0]["级别"] == "h1":
        first = headings[0]
        if (sum(h["级别"] == "h1" for h in headings) == 1
                and any(h["级别"] == "h2" for h in headings)
                and not re.fullmatch(r"摘要|引言|绪论|方法|实验(?:结果)?|结论|讨论", _title(first["标题"]))):
            return {"行": first["行"], "标题": first["标题"], "来源": "首个一级标题，待确认"}
    return None


def _clean_zh_chars(fragment):
    s = re.sub(r"\\(?:label|(?:eq|auto)?ref|[a-zA-Z]*[cC]ite\w*|include|input)\*?(?:\[[^\]]*\]){0,2}\{[^{}]*\}", "", fragment)
    s = re.sub(r"\$[^$]*\$|\\\(.*?\\\)", "", s)
    return len(CJK_RE.findall(s))


def _length(rows, tex):
    title = None
    start = None
    chunks = []
    for n, line in rows:
        head = _heading(line, tex)
        if head:
            typ, text, tail = head
            level = int(typ[1:]) if typ.startswith("h") else _LEVEL.get(typ, 1)
            if title is None:
                if not _FINAL.fullmatch(_title(text)):
                    continue
                title, start, depth = text, n, level
            elif level <= depth:
                break
            else:
                chunks.append("")
            if not tail.strip():
                continue
            line = tail
        if title and not line.startswith(("|", r"\caption", r"\begin", r"\end")):
            chunks.append(line)
    parts = re.split(r"\n\s*\n|\\par\b", "\n".join(chunks))
    counts = [_clean_zh_chars(p) for p in parts]
    return {
        "标题": title, "标题行": start,
        "中文字数": sum(counts) if title else None,
        "段落数": sum(n > 0 for n in counts) if title else None,
        "实刊参考": "约 250–380 字、2–3 段，供试排参考，以投稿要求和内容为准。",
    }


def lint_draft(path: Path) -> dict:
    content = path.read_bytes()
    tex = path.suffix.lower() == ".tex"
    text = content.decode("utf-8-sig")
    rows = list(body_rows(text, tex))
    body = "\n".join(line for _, line in rows)
    external = [{"行": n, "命令": m[1], "目标": m[2]} for n, s in rows for m in _EXT.finditer(s)] if tex else []

    sec_headings, para_headings, paren_lead_lines = [], [], []
    formula_shi, formula_gongshi = [], []
    loc_hits, fixed_num_hits, adaptive_hits = [], [], []
    cite_after_punct, et_al_in_zh, author_delayed_cite, two_consec_comma_cite = [], [], [], []
    dense = []
    in_results = False
    for idx, s in rows:
        if not s:
            continue
        head = _heading(s, tex)
        if head:
            typ, label, tail = head
            if typ != "abstract":
                sec_headings.append({"行": idx, "级别": typ, "标题": label})
            if typ in ("chapter", "section", "h1", "h2", "文本标题") or _FINAL.fullmatch(_title(label)):
                in_results = False
            if re.search("实验|结果|消融|性能分析|性能评估", label):
                in_results = True
            s = tail.strip()
            if not s:
                continue
        # Only a line-initial label can be a paragraph lead. Inline enumerations
        # are not independent headings and are valid in the author's style.
        lead = _LEAD.match(s)
        if lead and CJK_RE.search(lead[2]):
            para_headings.append({"行": idx, "编号": lead[1], "标题": lead[2].strip()})
            if lead[1].startswith(("（", "(")):
                paren_lead_lines.append({"行": idx, "片段": s[:35]})
        for m in re.finditer(r"(?<![公方模格形])式" + _EQ, s):
            formula_shi.append({"行": idx, "片段": m[0]})
        for m in re.finditer(r"公式" + _EQ, s):
            formula_gongshi.append({"行": idx, "片段": m[0]})
        for m in re.finditer(r"下文|后文|上文|前文|下节|上节|固定\s*\d+", s):
            out = fixed_num_hits if m[0].startswith("固定") else loc_hits
            out.append({"行": idx, "词": m[0], "片段": s[max(0, m.start() - 10):m.end() + 14]})
        if "自适应" in s:
            adaptive_hits.append({"行": idx, "次数": s.count("自适应"), "片段": s[:70]})

        for m in re.finditer(r"[。，；：][\s~]*" + _CITE, s):
            cite_after_punct.append({"行": idx, "片段": m[0]})
        if CJK_RE.search(s) and re.search(r"(?<![A-Za-z])et\s+al(?![A-Za-z])", s, re.I):
            et_al_in_zh.append({"行": idx, "片段": s[:70]})
        for author in _AUTHOR.finditer(s):
            tail = s[author.end():].lstrip(" ~")
            cite = re.search(_CITE, tail)
            if cite and 4 <= cite.start() <= 45 and not re.search("[。；！？]", tail[:cite.start()]):
                author_delayed_cite.append({"行": idx, "片段": (author[0] + tail[:cite.end()])[:80]})
        for m in re.finditer(r"\[(\d{1,4})\s*[,，]\s*(\d{1,4})\]", s):
            if int(m[2]) == int(m[1]) + 1:
                two_consec_comma_cite.append({"行": idx, "片段": m[0]})

        # Only a cue to compare prose and plots. Never delete a counterexample,
        # a change of denominator, or a key threshold based on the count alone.
        if in_results and not s.startswith(("|", "![", r"\caption", r"\begin", r"\end")) and "&" not in s:
            for sentence in re.split("[。！？；]", s):
                count = len(_UNIT.findall(sentence))
                if count >= 4 and re.search("率|时延|耗时|误差|信噪比|性能|分别|指标|依次", sentence):
                    dense.append({"行": idx, "带单位读数": count, "片段": sentence[:120]})

    sec_conj = [h for h in sec_headings if re.search("[与和及]", h["标题"])]
    para_conj = [h for h in para_headings if re.search("[与和及]", h["标题"])]
    samples = {
        "段首圆括号编号待复核": paren_lead_lines, "标点后引用倒置": cite_after_punct,
        "中文句内et_al": et_al_in_zh, "署名后置句末引用待复核": author_delayed_cite,
        "连续2篇逗号引用": two_consec_comma_cite, "模糊定位词": loc_hits,
        "口语参数简称": fixed_num_hits, "读数密集句": dense,
    }
    return {
        "文件": str(path),
        "稿件SHA256": hashlib.sha256(content).hexdigest(),
        "范围": "仅检查给定的 UTF-8 主文，跳过可识别的注释、代码、参考文献与附录。不编译或展开外部文件。命中供人工复核，各类样本最多列 10 条。",
        "未展开": external,
        "命中总数": {k: len(found) for k, found in samples.items()},
        "自称统计": {
            "本文": body.count("本文"),
            "本节": body.count("本节"),
            "本小节": body.count("本小节"),
            "我们": body.count("我们"),
            "亦": body.count("亦"),
        },
        "标题与分项": {
            "论文题名候选": _paper_title(text, tex, sec_headings),
            "复核提示": "含与、和、及只表示字面命中。保留专业术语、词内用字和必要的对照关系。",
            "章节标题数": len(sec_headings),
            "含与和及章节标题": sec_conj,
            "段首领起标题数": len(para_headings),
            "含与和及段首标题": para_conj,
            "段首圆括号编号待复核": paren_lead_lines[:10],
        },
        "公式称谓": {
            "公式(n)次数": len(formula_gongshi),
            "裸式(n)次数": len(formula_shi),
            "裸式样本": formula_shi[:10],
        },
        "结论篇幅": _length(rows, tex),
        "实验叙述": {
            "读数密集句": dense[:10],
            "核对方法": "实验结果段同一行的一句出现至少 4 个带单位的读数时提醒。先核对图表，保留关键对照、代价、转折和例外。数量本身不决定删改。",
        },
        "文内引用核查": {
            "标点后引用倒置": cite_after_punct[:10],
            "中文句内et_al": et_al_in_zh[:10],
            "署名后置句末引用待复核": author_delayed_cite[:10],
            "连续2篇逗号引用": two_consec_comma_cite[:10],
        },
        "表述与术语提醒": {
            "模糊定位词(下文/上文等)": loc_hits[:10],
            "口语参数简称(固定+数字)": fixed_num_hits[:10],
            "自适应出现行数": len(adaptive_hits),
            "自适应样本": adaptive_hits[:6],
        },
    }
