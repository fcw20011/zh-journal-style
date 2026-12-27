"""Collect physical page references before prose filtering. Never insert them into the writing corpus."""
from collections import defaultdict
from io import BytesIO
import re

from papers import journal_lines
from link_prose import extract, reading_order

LABEL = re.compile(r"(?<![附图表])([图表])\s*([1-9]\d{0,2})(?!\d|[.．-]\d)")
LEADING_PROSE = re.compile(
    r"^(?:[（(][a-zA-Z0-9]{1,3}[)）])?(?:所示|所列|所给|可以|可知|可见|是|为|中|内|上|下|分别|"
    r"给出|列出|展示|显示|呈现|反映|说明|比较|对比了|对.{0,24}的|描绘|绘制|总结|汇总|表示|记录|"
    r"表明|报告|揭示了|描述|采用|对应|进一步|则|和[图表]|与[图表]|、[图表]|[,，][图表]|[。；]|[)）][。；，,]|[,，]从)"
)


def compact(text):
    """Keep numbers, punctuation, signs and case; only layout whitespace may differ."""
    return re.sub(r"\s+", "", text)


def label_of(match):
    return match[1] + match[2]


def body_start(line):
    match = LABEL.match(line.text)
    return bool(match and LEADING_PROSE.match(compact(line.text[match.end():])))


def role(line, match, target, page):
    before = compact(line.text[:match.start()])
    after = compact(line.text[match.end():])
    # In a title the label and title can occupy separate boxes. Never assume
    # every short or sentence-initial 图+number is a caption or prose.
    expected = compact(target.get("caption", ""))
    on_title_page = page == target["last"]
    if not before and on_title_page and after and expected and (
        after == expected or (len(after) >= 5 and expected.startswith(after))
    ):
        return "题注"
    if not before and not after:
        return "待核"
    if not before:
        if body_start(line):
            return "正文提及"
        if on_title_page and len(after) >= 3 and line.h < .014 and "。" not in after:
            return "题注候选"
        return "待核"
    if re.search(r"(?:如|由|详见|见|在|从|根据|参考|观察|比较|对于|通过|结合|参照|对照|参见|依据)$", before):
        return "正文提及"
    if LEADING_PROSE.match(after) or re.search(r"[。！？,，；]", before + after):
        return "正文提及"
    if LABEL.search(before) and body_start(line):
        return "正文提及"
    return "待核"


def box(values):
    coords = [round(max(0., min(1., float(v))), 6) for v in values]
    if coords[0] < coords[2] and coords[1] < coords[3]:
        return coords
    return None


def scan(pages, targets):
    """Raw, column-ordered line anchors. A caption is never counted as explanatory prose."""
    found = defaultdict(list)
    for page, raw in enumerate(pages, 1):
        ordered = reading_order(journal_lines(raw))
        for idx, (line, column) in enumerate(ordered):
            # A numbered reference may wrap after the single glyph 图 or 表.
            # Require the same column, small baseline gap and explicit reference context.
            if idx + 1 < len(ordered) and re.search(r"(?:如|见|参见|由|从|在|依据|对比|根据)[图表]$", line.text):
                nxt, col = ordered[idx + 1]
                digit = re.match(r"([1-9]\d{0,2})(?!\d)\s*(?:所示|中|可见|所列|给出|所给|可知)", nxt.text)
                if digit and col == column and .004 < nxt.y - line.y < .035:
                    name = line.text[-1] + digit[1]
                    first = box([line.x, line.y, line.right, line.y + line.h])
                    last = box([nxt.x, nxt.y, nxt.right, nxt.y + nxt.h])
                    if name in targets and first and last:
                        found[name].append({"page": page, "order": idx, "column": column,
                                            "line_box": first, "continuation": last,
                                            "line": line.text + nxt.text, "offset": len(line.text) - 1,
                                            "role": "正文提及"})
            for match in LABEL.finditer(line.text):
                name = label_of(match)
                if name not in targets:
                    continue
                bounds = box([line.x, line.y, line.right, line.y + line.h])
                if not bounds:
                    continue
                found[name].append({
                    "page": page, "order": idx, "column": column, "line_box": bounds,
                    "line": line.text, "offset": match.start(),
                    "role": role(line, match, targets[name], page),
                })
    return found


def number_boxes(data, found):
    """A text-layer location is accepted only on the same row and within the same column."""
    import pdfplumber

    by_page = defaultdict(list)
    for name, anchors in found.items():
        for a in anchors:
            if "continuation" not in a:
                by_page[a["page"]].append((name, a))
    with pdfplumber.open(BytesIO(data)) as pdf:
        for page_no, rows in sorted(by_page.items()):
            page = pdf.pages[page_no - 1]
            try:
                hits = defaultdict(list)
                for m in page.search(LABEL):
                    rect = box([m["x0"] / page.width, m["top"] / page.height,
                                m["x1"] / page.width, m["bottom"] / page.height])
                    if rect:
                        hits[compact(m["text"])].append(rect)
                used = set()
                for name, a in rows:
                    x, y, right, bottom = a["line_box"]
                    candidates = [b for b in hits.get(name, []) if tuple(b) not in used
                                  and x - .006 <= b[0] and b[2] <= right + .006
                                  and abs((b[1] + b[3] - y - bottom) / 2) < .008]
                    if candidates:
                        b = min(candidates, key=lambda b: b[0])
                        a["number_box"] = b
                        used.add(tuple(b))
            finally:
                page.close()


def parents(pages, units, found):
    """Attach a unique, same-section parent. Fall back to the original bounded unit if ambiguous."""
    parsed = extract(pages, journal=True, keep_reference=body_start)
    if not {"摘要", "引言", "结论"} <= {r["section"] for r in parsed}:
        other = extract(pages, keep_reference=body_start)
        if len({r["section"] for r in other}) >= len({r["section"] for r in parsed}):
            parsed = other
    by_page = defaultdict(list)
    for i, b in enumerate(parsed):
        t = compact(b["text"])
        for page in range(b["first"], b["last"]+1):
            by_page[page].append((i, b, t))
    blocks, attached = {}, {}

    def keep(i):
        identifier = str(i)
        if identifier not in blocks:
            blocks[identifier] = {k: parsed[i][k] for k in ("section", "heading", "first", "last", "text")}
        return identifier

    # Section classifiers change across parser versions. Only re-use the original
    # section when every exact child anchor belongs to the same stored paragraph.
    # A repeated phrase, mixed source blocks or uncertain pages keep the narrow hit.
    groups = defaultdict(list)
    for u in units:
        needle = compact(u["text"])
        candidates = {i for i, b, t in by_page[u["first"]]
                      if b["first"] == u["first"] and b["last"] == u["last"]
                      and needle and needle in t}
        if len(candidates) == 1:
            i = candidates.pop()
            if compact(parsed[i]["text"]).count(needle) == 1:
                groups[i].append(u)
    for i, children in groups.items():
        origins = {(r["section"], r["loc"], r.get("block")) for r in children}
        if len(origins) != 1:
            continue
        section, heading, block = origins.pop()
        b = parsed[i]
        same_section = b["section"] == section
        if not same_section and (block is None or not heading or not re.match(r"^\d+\b", heading)):
            continue
        parent = keep(i)
        blocks[parent].update(section=section, heading=heading, source="入库片段")
        for u in children:
            attached[u["uid"]] = parent
    for anchors in found.values():
        for a in anchors:
            if a["role"] != "正文提及":
                continue
            line = compact(a["line"])
            candidates = [i for i, _, t in by_page[a["page"]] if line in t]
            if len(candidates) == 1 and compact(parsed[candidates[0]]["text"]).count(line) == 1:
                a["parent"] = keep(candidates[0])
    return blocks, attached


def collect(data, pages, targets, units, *, precise=True):
    found = scan(pages, targets)
    blocks, attached = parents(pages, units, found)
    if precise:
        number_boxes(data, found)
    for label, target in targets.items():
        target["anchors"] = found.get(label, [])
    return {"targets": targets, "parents": blocks, "unit_parent": attached}
