"""Local Chinese PDF reading order, paragraph boundaries and rhetorical cues."""
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass
from io import BytesIO
from statistics import median

HAN = re.compile(r"[\u3400-\u9fff]")
PUNCT = r"。！？!?；;"
SECTIONS = ("摘要", "引言", "相关工作", "问题定义", "方法", "实验", "讨论", "结论", "其他正文")
SECTION_MAP = (
    ("结论", r"结束语|总结|结论|结语|展望|小结与展望"),
    ("引言", r"^(?:绪论|引言|前言|概述|研究背景)$"),
    ("相关工作", r"相关(?:工作|研究|技术)|研究现状|文献综述|国内外研究|已有工作"),
    ("问题定义", r"预备知识|问题(?:定义|描述|建模)|威胁模型|安全模型|符号说明|基本概念|理论基础"),
    ("讨论", r"讨论|局限性|不足与改进"),
    ("实验", r"实验|试验|性能(?:测试|评估|评价|分析|对比)|结果分析|验证与分析|仿真|消融|评测|测试结果"),
    ("方法", r"设计|构建|实现|方法|算法|模型|协议|方案|原理|框架|体系结构|安全性分析|系统架构|机制|证明"),
)
CUES = (
    ("后续工作", r"未来|有待|下一步|后续(?:工作|研究)|今后"),
    ("贡献", r"(?:主要|本文|工作)(?:的)?(?:贡献|创新)|贡献如下|创新点"),
    ("提出方法", r"(?:本文|本研究|为此|针对|我们|为解决).{0,48}(?:提出|构建|构造|引入|建立|设计|开发|实现)|^提出(?:了)?一种"),
    ("解释原因", r"原因|这是因为|由于|究其|归因于|主要源于|这可能是|导致这一"),
    ("研究不足", r"尚未|难以|不足|局限|仍然存在|仍存在|无法|缺乏|忽略了|受限于|然而|但是|未能|有待解决"),
    ("实验设置", r"实验环境|参数设|数据集|为了?验证|为了?检验|测试环境|选取|作为基线|设置为|重复.{1,4}次|采用.{0,12}作为"),
    ("对比", r"相比|相较|优于|高于|低于|与.{1,18}对比|分别为"),
    ("报告结果", r"结果(?:表明|显示|可知|说明)|由[表图]|如[图表]|从[图表]|可[以]?看出|提高了|降低了|达到|提升了|减小了|[%％]"),
    ("已有研究", r"已有|现有|以往|文献|等人|学者|国内外|\[\s*\d+"),
    ("问题目标", r"针对|旨在|目标是|目的|需要解决|关键问题|如何"),
    ("归纳", r"因此|综上|可见|由此|表明|说明了|意味着"),
    ("方法细节", r"首先|其次|然后|最后|定义|记为|计算|表示为|输入|输出|通过|采用|利用|其中|步骤"),
    ("研究背景", r"近年来|随着|广泛应用|重要意义|日益|已经成为|快速发展|扮演着|是.{1,24}的基础"),
)
MOVES = [name for name, _ in CUES] + ["待判定"]
HEAD_NUM = re.compile(r"^(?:第[一二三四五六七八九十\d]+[章节]|[一二三四五六七八九十]+[、.]|[0-9]{1,2}(?:[.．]\d{1,2}){0,3}[.．、]?)\s*")
STOP = re.compile(r"^(?:参考文献|参考资料|References|致谢|作者简介|附录[A-Z一二]?|利益冲突声明)\s*[:：]?\s*$", re.I)
JUNK = re.compile(r"^(?:收稿日期|录用日期|基金项目|基金资助|作者简介|通信作者|通讯作者|中图分类号|文献标识码|文章编号|DOI\s*[:：]|https?://|www\.|E-?mail\s*[:：]|©|图\s*\d+|表\s*\d+|Fig(?:ure)?\.?\s*\d+|Table\s*\d+|注[:：])", re.I)
KEYS = re.compile(r"^\s*(?:关键词|关键字|中文关键词|abstract\b|key\s*words?\b)", re.I)
ABSTRACT = re.compile(r"^(?:中\s*文\s*)?[\[【]?\s*摘\s*要\s*[\]】]?\s*[:：]?\s*")


def compact(value):
    return re.sub(r"[^a-z0-9\u3400-\u9fff]", "", value.lower())


def sentences(text):
    return [s.strip() for s in re.findall(r"[^。！？!?]+[。！？!?]*", text) if s.strip()]


def cue(sentence):
    return next((label for label, pattern in CUES if re.search(pattern, sentence)), "待判定")


def tidy(text):
    text = re.sub(r"[\s\u3000]+", " ", text.replace("\u00ad", "")).strip()
    return re.sub(r"(?<=[\u3400-\u9fff]) (?=[\u3400-\u9fff，。；：、])|(?<=[，。；：、]) (?=[\u3400-\u9fff])", "", text)


@dataclass(frozen=True)
class Line:
    # Positions and height relative to page width and height.
    text: str
    x: float
    right: float
    y: float
    h: float


def poppler(data):
    xml = subprocess.run(["pdftotext", "-bbox-layout", "-enc", "UTF-8", "-", "-"],
                         input=data, capture_output=True, timeout=100, check=True).stdout
    root = ET.fromstring(xml)
    for tag in root.iter():
        tag.tag = tag.tag.split("}")[-1]
    result = []
    for page in root.iter("page"):
        w, h = float(page.get("width")), float(page.get("height"))
        lines = []
        for node in page.iter("line"):
            x, r, y, b = [float(node.get(k)) for k in ("xMin", "xMax", "yMin", "yMax")]
            t = tidy(" ".join((word.text or "") for word in node.iter("word")))
            if t:
                lines.append(Line(t, x / w, r / w, y / h, (b - y) / h))
        result.append(lines)
    return result


def plumber(data):
    import pdfplumber
    pages = []
    with pdfplumber.open(BytesIO(data)) as pdf:
        for page in pdf.pages:
            w, h = float(page.width), float(page.height)
            rows = []
            for word in sorted(page.extract_words(), key=lambda v: (v["top"], v["x0"])):
                if not rows or abs(rows[-1][0]["top"] - word["top"]) > 3:
                    rows.append([])
                rows[-1].append(word)
            lines = []
            for row in rows:
                for wd in sorted(row, key=lambda v: v["x0"]):
                    x, right = wd["x0"] / w, wd["x1"] / w
                    top, height = wd["top"] / h, (wd["bottom"] - wd["top"]) / h
                    if lines and abs(lines[-1].y - top) < 3.1 / h and 0 <= x - lines[-1].right < .020:
                        prev = lines.pop()
                        lines.append(Line(tidy(prev.text + " " + wd["text"]), prev.x, right, prev.y, prev.h))
                    else:
                        lines.append(Line(tidy(wd["text"]), x, right, top, height))
            pages.append(lines)
            page.close()
    return pages


def read_pdf(data):
    if shutil.which("pdftotext"):
        try:
            pages = poppler(data)
            if sum(len(HAN.findall(line.text)) for p in pages for line in p) >= 80:
                return pages, "Poppler"
        except (ET.ParseError, OSError, ValueError, subprocess.SubprocessError):
            pass
    return plumber(data), "pdfplumber"


def reading_order(lines):
    """Split column runs at full-width lines, e.g. the front-page abstract."""
    lines = sorted(lines, key=lambda l: (l.y, l.x))
    left = [l.right for l in lines if l.x < .36 and .37 <= l.right <= .515]
    right = [l.x for l in lines if .485 <= l.x < .63 and l.right > .66]
    if min(len(left), len(right)) < 2:
        return [(l, 0) for l in lines]
    center = (median(left) + median(right)) / 2
    out, a, b = [], [], []
    for l in lines:
        if l.x < center - .012 and l.right > center + .012:
            out.extend(a + b)
            a, b = [], []
            out.append((l, 0))
        elif (l.x + l.right) / 2 < center:
            a.append((l, 1))
        else:
            b.append((l, 2))
    return out + a + b


def section_head(text, current):
    if len(text) > 48 or re.search(r"[。，；！？=,:：%（）()]", text):
        return None
    m = HEAD_NUM.match(text)
    title = text[m.end():].strip() if m else text
    if not HAN.search(title) or (not m and len(title) > 12):
        return None
    if not m and not re.fullmatch(r"引言|前言|绪论|相关工作|研究现状|预备知识|问题定义|方法|研究方法|实验(?:结果)?(?:与分析)?|结果分析|讨论|结论(?:与展望)?|结束语|总结(?:与展望)?|结语|安全性分析", title):
        return None
    if m and "." in m.group().strip().rstrip(".") and current not in ("", "摘要", "其他正文"):
        return current
    match = next((name for name, pattern in SECTION_MAP if re.search(pattern, title)), None)
    return match or "其他正文"


def margin_key(line):
    return re.sub(r"\d+", "", compact(line.text)) if line.y < .09 or line.y > .92 else ""


def journal_lines(lines):
    """The journal often prints section numbers as separate text boxes."""
    used = set()
    merged = []
    for l in lines:
        if re.fullmatch(r"\d(?:\.\d+){0,2}", l.text) and l.h > .0144 and l.y > .063:
            adjacent = [v for v in lines if abs(v.y-l.y) < .006 and
                        -.002 < v.x-l.right < .06 and len(v.text) < 35 and v.h>.013]
            if adjacent:
                v = min(adjacent, key=lambda z: z.x)
                used.update([l,v])
                merged.append(Line(l.text+" "+v.text, l.x, v.right, l.y, l.h))
    lines = [l for l in lines if l not in used] + merged
    # Wrapped top-level titles use a large second line aligned with the section number.
    used, joined = set(), []
    for line in lines:
        if (line.h < .0156 or len(line.text) < 10 or not re.match(r"^\d\s+", line.text)
                or re.search(r"[。，；,;：:=]", line.text)):
            continue
        for nxt in lines:
            if (.018 < nxt.y-line.y < .030 and abs(nxt.x-line.x)<.002 and nxt.h>=.0156
                    and re.fullmatch(r"[A-Za-z\u3400-\u9fff][^。，；,;：:=]{0,19}",nxt.text)
                    and HAN.search(nxt.text)):
                used.update((line,nxt))
                joined.append(Line(tidy(line.text+" "+nxt.text), line.x, line.right, line.y, line.h))
                break
    return [l for l in lines if l not in used] + joined


def journal_section(line, n, current):
    t = line.text
    m = re.fullmatch(r"(\d)(?:\s+|[.、])(?!\d)([A-Za-z\u3400-\u9fff].{1,39})", t)
    if not m or line.h < .0156 or re.search(r"[。，；,;：:=]",m[2]):
        return None
    if int(m[1]) != n+1 or (not n and m[2] not in ("引言","前言","绪论")):
        return None
    if not (.07 < line.x < .119 or .48 < line.x < .546):
        return None
    title=m[2]
    if re.search("分析与讨论|局限性|未来方向|^未来工作$",title):
        return "讨论"
    if re.search("背景|预备|基础知识|先验知识",title):
        return "问题定义"
    if re.search("评估模型|检测方法|测试方法",title):
        return "方法"
    if re.search("理论分析|相关方案性能比较分析|^方案分析$|^分析$|^安全性分析$",title):
        return "理论分析"
    if re.search("评估|实验|验证|性能比较|测试与分析|的性能$",title):
        return "实验"
    return next((s for s,reg in SECTION_MAP if re.search(reg,title)), "方法")


def extract(pages, journal=False):
    margins = Counter(k for page in pages for k in {margin_key(l) for l in page} if k)
    rows, buffer = [], []
    section, heading = "", ""
    prev = None
    start = end = 0

    def flush():
        text = tidy("".join(buffer))
        buffer.clear()
        if len(HAN.findall(text)) < 8:
            return
        parts = sentences(text)
        rows.append({"section": section, "heading": heading, "first": start, "last": end,
                     "text": text, "moves": [cue(s) for s in parts]})

    number=0
    for page, lines in enumerate(pages, 1):
        if journal:
            lines=journal_lines(lines)
        ordered = reading_order([l for l in lines if not (margins[margin_key(l)] >= 2 or
            (l.y < .09 and re.search(r"信息安全学报|Journal of (?:Cyber|Information) Security|第\s*\d+\s*卷|Vol\.", l.text, re.I)))])
        margins_x = {c: min((l.x for l, col in ordered if c == col and HAN.search(l.text)), default=1)
                     for c in (0, 1, 2)}
        for line, col in ordered:
            t = line.text
            if STOP.match(t) or (len(t) < 25 and STOP.match(HEAD_NUM.sub("", t))):
                flush()
                return rows
            if JUNK.match(t) or re.fullmatch(r"[-—\s\d·]+", t):
                continue
            if journal and section not in ("", "摘要") and line.h < .0116 and len(t) < 18:
                # Isolated small-print table cells and chart labels interrupt prose.
                continue
            if KEYS.match(t) and section in ("", "摘要"):
                flush()
                section, heading, prev = "", "", None
                continue
            if ABSTRACT.match(t) and not any(r["section"] == "摘要" for r in rows):
                if section != "摘要":
                    rows.clear()
                    buffer.clear()
                flush()
                section, heading, prev = "摘要", "摘要", None
                t = ABSTRACT.sub("", t)
                if not t:
                    continue
            else:
                new = journal_section(line, number, section) if journal else section_head(t, section)
                if new:
                    flush()
                    if journal:
                        number += 1
                    section, heading, prev = new, t, None
                    continue
                if journal and re.fullmatch(r"\d\.\d(?:\.\d)?\s+.{2,36}",t) and line.h>.0145 and not re.search(r"[。，,；;]",t):
                    flush()
                    prev=None
                    continue
            if not section or not HAN.search(t):
                continue
            if section == "摘要" and re.search(r"关键词\s*[:：]", t):
                t, _ = re.split(r"关键词\s*[:：]", t, 1)
                start, end = (start if buffer else page), page
                buffer.append(t)
                flush()
                section, heading, prev = "", "", None
                continue
            if buffer and prev:
                last, last_col, last_page = prev
                same = last_col == col and page == last_page
                gap = same and line.y - last.y > 2.0 * max(last.h, .009)
                indent = .016 < line.x - margins_x[col] < .1
                last_short = last.right < (.44 if last_col == 1 else .835)
                terminal = buffer[-1][-1] in PUNCT + "”）"
                if (terminal and (gap or indent or last_short or not same)) or (gap and indent):
                    flush()
            if not buffer:
                start = page
            if buffer and re.search("[a-zA-Z]$", buffer[-1]) and re.match("[a-zA-Z]", t):
                buffer.append(" ")
            buffer.append(t)
            end, prev = page, (line, col, page)
    flush()
    return rows
