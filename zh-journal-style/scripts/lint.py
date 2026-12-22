"""Single-draft Chinese journal style linter (no external dependencies)."""
from pathlib import Path
import re


CJK_RE = re.compile(r"[\u4e00-\u9fff]")
STRIP_TEX_COMMENTS = re.compile(r"(?<!\\)%[^\n]*")


def _strip_comments(text: str, is_tex: bool) -> str:
    if not is_tex:
        return text
    return STRIP_TEX_COMMENTS.sub("", text)


def _body_slice(text: str, is_tex: bool) -> tuple[str, int]:
    """Return body text (after \\begin{document} if TeX) and starting 1-based line offset."""
    if is_tex:
        m = re.search(r"\\begin\{document\}", text)
        if m:
            offset = text[:m.end()].count("\n")
            end_m = re.search(r"\\printbibliography|\\begin\{thebibliography\}|\\end\{document\}", text[m.end():])
            body = text[m.end(): m.end() + end_m.start()] if end_m else text[m.end():]
            return body, offset
    return text, 0


def _clean_zh_chars(fragment: str) -> int:
    s = re.sub(r"\\[A-Za-z]+\*?(?:\[[^\]]*\])?\{([^}]*)\}", r"\1", fragment)
    s = re.sub(r"\\[A-Za-z]+\*?", "", s)
    s = re.sub(r"\$[^$]*\$", "", s)
    return len(CJK_RE.findall(s))


def lint_draft(path: Path) -> dict:
    raw = path.read_text(encoding="utf-8-sig")
    is_tex = path.suffix.lower() == ".tex"
    cleaned = _strip_comments(raw, is_tex)
    body, line_offset = _body_slice(cleaned, is_tex)
    lines = body.splitlines()

    sec_headings = []
    para_headings = []
    paren_lead_lines = []
    formula_shi = []
    formula_gongshi = []
    we_hits = []
    yi_hits = []
    loc_hits = []
    fixed_num_hits = []
    adaptive_hits = []
    cite_after_punct = []
    et_al_in_zh = []
    author_delayed_cite = []
    two_consec_comma_cite = []

    for idx, line in enumerate(lines, start=line_offset + 1):
        s = line.strip()
        if not s:
            continue

        # 1) Section & subsection headings
        for m in re.finditer(r"\\(section|subsection)\*?\{([^}]+)\}", s):
            sec_headings.append({"行": idx, "级别": m.group(1), "标题": m.group(2)})
        if not is_tex:
            hm = re.match(r"^(#{1,3})\s+(.+)$", s)
            if hm:
                sec_headings.append({"行": idx, "级别": f"h{len(hm.group(1))}", "标题": hm.group(2).strip()})

        # Paragraph-leading sub-item titles: \textbf{1）...} or （1）...。
        for m in re.finditer(r"\\textbf\{(\d+[）)]|（\d+）)([^}。：:]{2,20})\}", s):
            para_headings.append({"行": idx, "编号": m.group(1), "标题": m.group(2).strip()})
            if m.group(1).startswith("（"):
                paren_lead_lines.append({"行": idx, "片段": m.group(0)})
        if re.match(r"^（\d+）[^。]{2,16}[。：:]", s):
            paren_lead_lines.append({"行": idx, "片段": s[:24]})

        # 2) Formula naming consistency (supports both (3), (\ref{...}), and \eqref{...})
        eq_ref = r"(?:~?\s*\\eqref\{[^}]+\}|~?\s*[（(]\s*(?:\\ref\{[^}]+\}|\d+)\s*[）)])"
        for m in re.finditer(r"(?<![公方模格形])式" + eq_ref, s):
            formula_shi.append({"行": idx, "片段": m.group(0)})
        for m in re.finditer(r"公式" + eq_ref, s):
            formula_gongshi.append({"行": idx, "片段": m.group(0)})

        # 3) Pronouns, archaic/vague pointers, colloquial configs
        if "我们" in s:
            we_hits.append({"行": idx, "片段": s[:60]})
        if "亦" in s:
            yi_hits.append({"行": idx, "片段": s[:60]})
        for m in re.finditer(r"下文|后文|上文|前文|下节|上节", s):
            loc_hits.append({"行": idx, "词": m.group(0), "片段": s[max(0, m.start() - 10): m.end() + 14]})
        for m in re.finditer(r"固定\s*\d+", s):
            fixed_num_hits.append({"行": idx, "词": m.group(0), "片段": s[max(0, m.start() - 10): m.end() + 14]})
        if "自适应" in s:
            adaptive_hits.append({"行": idx, "次数": s.count("自适应"), "片段": s[:70]})

        # 4) In-text citations
        for m in re.finditer(r"[。，；：]\s*(?:\\cite\{[^}]+\}|\[\d+(?:[,\-–]\s*\d+)*\])", s):
            cite_after_punct.append({"行": idx, "片段": m.group(0)})
        if CJK_RE.search(s) and re.search(r"\bet\s+al\.?", s, re.I):
            et_al_in_zh.append({"行": idx, "片段": s[:70]})
        for m in re.finditer(r"[A-Z][a-zA-Z\-]{2,}(?:\s+和\s+[A-Z][a-zA-Z\-]{2,}|\s*等人?)(?!\\cite|\[\d)[^。；\n]{4,45}\\cite\{[^}]+\}", s):
            author_delayed_cite.append({"行": idx, "片段": m.group(0)[:65]})
        for m in re.finditer(r"\[(\d+)\s*,\s*(\d+)\]", s):
            a, b = int(m.group(1)), int(m.group(2))
            if b == a + 1:
                two_consec_comma_cite.append({"行": idx, "片段": m.group(0)})

    # Heading conjunction audit
    conj_re = re.compile(r"[与和及]")
    sec_conj = [h for h in sec_headings if conj_re.search(h["标题"])]
    para_conj = [h for h in para_headings if conj_re.search(h["标题"])]

    # Conclusion word count
    concl_chars = None
    concl_paras = None
    if is_tex:
        cm = re.search(r"\\section\*?\{结论\}(.*?)(?=\\section\*?\{|\\printbibliography|\\end\{document\}|$)", body, re.S)
    else:
        cm = re.search(r"^#{1,2}\s*(?:\d+\s+)?结论\s*$(.*?)(?=^#{1,2}\s+|\Z)", body, re.M | re.S)
    if cm:
        cbody = cm.group(1).strip()
        concl_chars = _clean_zh_chars(cbody)
        concl_paras = len([p for p in re.split(r"\n\s*\n", cbody) if p.strip()])

    return {
        "文件": str(path),
        "自称统计": {
            "本文": body.count("本文"),
            "本节": body.count("本节"),
            "本小节": body.count("本小节"),
            "我们": len(we_hits),
            "亦": len(yi_hits),
        },
        "标题与分项": {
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
        "结论篇幅": {
            "中文字数": concl_chars,
            "段落数": concl_paras,
            "实刊参考": "建议约 250–380 字、2–3 段",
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
