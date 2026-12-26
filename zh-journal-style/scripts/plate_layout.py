"""Propose a crop in normalised, rotated PDF page coordinates. Never auto-approve."""

import re


def caption_lines(chars):
    """Join nearby glyphs on a common baseline; retain columns by x-coordinate."""
    lines = []
    for glyph in sorted(chars, key=lambda c: ((c[2] + c[4]) / 2, c[1])):
        mid = (glyph[2] + glyph[4]) / 2
        if not lines or mid - lines[-1][0] > 2.3:
            lines.append([mid, []])
        lines[-1][1].append(glyph)
    return [(y, sorted(row, key=lambda c: c[1])) for y, row in lines]


def page_chars(page):
    return [
        [x["text"], x["x0"], x["top"], x["x1"], x["bottom"], x["size"]]
        for x in page.chars
        if x["text"].strip()
    ]


def locate(chars, width, height, number, layout, last):
    """Caption terminates the last slice; earlier slices extend to the page foot."""
    l, r = {"左栏": (0.073, 0.5), "右栏": (0.5, 0.927), "跨栏": (0.073, 0.927)}[layout]
    rows = caption_lines(c for c in chars if l * width <= (c[1] + c[3]) * 0.5 <= r * width)
    captions = []
    before = height * 0.948
    if last:
        for y, row in rows:
            line = "".join(c[0] for c in row)
            if re.match(rf"^图0*{number}(?!\d)", line):
                spatial = abs((row[0][1] + row[-1][3]) / width - (l + r))
                captions.append((abs(row[0][-1] - 10) + spatial, min(c[2] for c in row)))
        if not captions:
            raise ValueError("未定位独立图题，请对照原页填写范围")
        before = min(captions)[1] - 2.1
    after = height * 0.067
    for y, row in rows:
        if not after <= y < before - 18:
            continue
        body = [c for c in row if c[-1] >= 10.34]
        label = [c for c in row if 9.8 <= c[-1] < 10.34]
        if len(body) >= 2 or len(label) >= 5:
            after = max(after, max(c[4] for c in body + label) + 1.6)
    if before - after < 23:
        raise ValueError("图题上方无法确定图界，请人工定位")
    return [round(v, 6) for v in (l, after / height, r, before / height)]


def trim(image, box):
    """Remove unused margin without removing axes, thin rules, legends or panel labels."""
    w, h = image.size
    x0, y0, x1, y1 = [round(k * v) for k, v in zip((w, h, w, h), box)]
    ink = image.crop((x0, y0, x1, y1)).convert("L").point(lambda x: 255 if x < 225 else 0).getbbox()
    if not ink:
        raise ValueError("所选范围为空白")
    a, b, c, d = ink
    return [
        round(v, 6)
        for v in (
            max(x0, x0 + a - 5) / w,
            max(y0, y0 + b - 5) / h,
            min(x1, x0 + c + 5) / w,
            min(y1, y0 + d + 5) / h,
        )
    ]


def proposed_slices(item):
    """No file writes. Never turn a proposed bounding box into an approved image."""
    import pdfplumber

    result = []
    with pdfplumber.open(item["原件"]) as pdf:
        for p in item["PDF页"]:
            page = pdf.pages[p - 1]
            try:
                bbox = locate(
                    page_chars(page),
                    page.width,
                    page.height,
                    item["图号"],
                    item["版位"],
                    p == item["PDF页"][-1],
                )
                im = page.to_image(resolution=144, antialias=True).original
                result.append(
                    {
                        "页": p,
                        "旋转": page.rotation,
                        "归一化边界": trim(im, bbox),
                        "状态": "候选，核对邻表、坐标与图例",
                    }
                )
            except ValueError as exc:
                result.append({"页": p, "状态": str(exc)})
    return result
