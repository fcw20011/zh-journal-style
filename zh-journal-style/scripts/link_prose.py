"""Read paragraph context separately from the frozen legacy ingestion boundaries.

Reuse the journal filters from papers.py. This reader preserves references at
line starts and estimates the gutter from prose before considering table cells.
Changing it requires a new link recipe, never a rewrite of existing unit IDs.
"""
from collections import Counter
import re
from statistics import median

from papers import (
    ABSTRACT, HAN, HEAD_NUM, JUNK, KEYS, PUNCT, STOP, journal_lines,
    journal_section, margin_key, reading_order as fallback_order, section_head, tidy,
)


def reading_order(lines):
    lines = sorted(lines, key=lambda line: (line.y, line.x))
    body = [line for line in lines if line.h >= .012 and len(HAN.findall(line.text)) >= 4]
    left = [line.right for line in body if line.x < .26 and .43 <= line.right <= .51]
    right = [line.x for line in body if .49 <= line.x <= .59 and line.right > .75]
    if min(len(left), len(right)) < 2:
        return fallback_order(lines)
    center = (median(left) + median(right)) / 2
    out, a, b = [], [], []
    for line in lines:
        if line.x < center - .012 and line.right > center + .012:
            out.extend(a + b)
            a, b = [], []
            out.append((line, 0))
        elif (line.x + line.right) / 2 < center:
            a.append((line, 1))
        else:
            b.append((line, 2))
    return out + a + b


def extract(pages, journal=False, *, keep_reference):
    margins = Counter(k for page in pages for k in {margin_key(line) for line in page} if k)
    rows, buffer = [], []
    section, heading = "", ""
    prev = None
    start = end = 0

    def flush():
        text = tidy("".join(buffer))
        buffer.clear()
        if len(HAN.findall(text)) < 8:
            return
        rows.append({"section": section, "heading": heading, "first": start, "last": end,
                     "text": text})

    number = 0
    for page, lines in enumerate(pages, 1):
        if journal:
            lines = journal_lines(lines)
        ordered = reading_order([line for line in lines if not (margins[margin_key(line)] >= 2 or
            (line.y < .09 and re.search(r"信息安全学报|Journal of (?:Cyber|Information) Security|第\s*\d+\s*卷|Vol\.", line.text, re.I)))])
        margins_x = {c: min((line.x for line, col in ordered if c == col and HAN.search(line.text)), default=1)
                     for c in (0, 1, 2)}
        for line, col in ordered:
            t = line.text
            if STOP.match(t) or (len(t) < 25 and STOP.match(HEAD_NUM.sub("", t))):
                flush()
                return rows
            # A separate page index may retain an explicit sentence-initial reference.
            # Ordinary ingestion keeps its historic boundaries and unit IDs.
            if (JUNK.match(t) and not (keep_reference(line))) or re.fullmatch(r"[-—\s\d·]+", t):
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
                if journal and re.fullmatch(r"\d\.\d(?:\.\d)?\s+.{2,36}", t) and line.h > .0145 and not re.search(r"[。，,；;]", t):
                    flush()
                    prev = None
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
