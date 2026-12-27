"""Read-only checks for final-size SVG and PDF. No external renderer or network."""

from contextlib import closing
from dataclasses import dataclass
import math
import re
import unicodedata

from audit_common import positive, problem, report, xml_document

MM = 72 / 25.4
NUMBER = r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[Ee][+-]?\d+)?"
CSS = {"": 1.0, "px": 1.0, "pt": 96 / 72, "pc": 16.0, "mm": 96 / 25.4, "cm": 96 / 2.54, "in": 96.0}
IDENTITY = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
CUES = (
    (r"音频|语音|信号|分帧|波形", "用波形表示语音，在波形上画帧界，标注帧长或步长。"),
    (r"比特|二进制|水印|码流", "用短比特序列标出输入，箭头接到实际汇合点。"),
    (r"向量|特征|矩阵|频谱", "用向量或矩阵表示数据形态，只标保留的维度或符号。"),
    (r"缓存|存储|数据库|文件", "用存储符号区分持久化和缓存，箭头保留读写方向。"),
    (r"用户|设备|终端|服务器", "同一参与者沿用同一简洁图标，标签只区分角色。"),
    (r"是否|阈值|如果|大于|小于|≥|≤|[<>]", "菱形内保留判据和等号归属，分支结果标在出边。"),
)


def _number(s):
    v = float(s)
    if not math.isfinite(v) or abs(v) > 1e9:
        raise ValueError("图中数值越界")
    return v


def length(s):
    m = re.fullmatch(r"(" + NUMBER + r")([a-z]*)", str(s).strip(), re.I)
    if not m or m[2].lower() not in CSS:
        return None
    return _number(m[1]) * CSS[m[2].lower()]


def _nums(s):
    parts = re.split(r"[\s,]+", s.strip())
    if not all(re.fullmatch(NUMBER, p) for p in parts):
        raise ValueError("SVG 坐标格式不支持")
    return [_number(p) for p in parts]


def product(x, y):
    a, b, c, d, e, f = x
    g, h, i, j, k, m = y
    return (
        a * g + c * h,
        b * g + d * h,
        a * i + c * j,
        b * i + d * j,
        a * k + c * m + e,
        b * k + d * m + f,
    )


def transform(s):
    mat = IDENTITY
    while s:
        m = re.match(r"\s*,?\s*([a-zA-Z]+)\s*\(([^()]*)\)\s*", s)
        if not m:
            raise ValueError("SVG 变换格式不支持")
        kind, nums = m[1], _nums(m[2])
        if kind == "scale" and len(nums) in (1, 2):
            a = (nums[0], 0, 0, nums[-1], 0, 0)
        elif kind == "translate" and len(nums) in (1, 2):
            a = (1, 0, 0, 1, nums[0], nums[1] if len(nums) > 1 else 0)
        elif kind == "matrix" and len(nums) == 6:
            a = tuple(nums)
        elif kind == "rotate" and len(nums) in (1, 3):
            x, y = nums[1:] or [0, 0]
            c, sn = math.cos(math.radians(nums[0])), math.sin(math.radians(nums[0]))
            a = (c, sn, -sn, c, x * (1 - c) + y * sn, y * (1 - c) - x * sn)
        elif kind in ("skewX", "skewY") and len(nums) == 1:
            t = math.tan(math.radians(nums[0]))
            a = (1, 0, t, 1, 0, 0) if kind == "skewX" else (1, t, 0, 1, 0, 0)
        else:
            raise ValueError("SVG 变换格式不支持")
        mat = tuple(_number(v) for v in product(mat, a))
        s = s[m.end() :]
    return mat


@dataclass
class Label:
    pos: str
    text: str
    box: tuple | None
    pt: float | None
    anchor: tuple | None = None


def _svg_view(root, width_mm):
    w, h = length(root.get("width")), length(root.get("height"))
    if root.get("viewBox"):
        vals = _nums(root.get("viewBox"))
        if len(vals) != 4:
            raise ValueError("viewBox 需要 4 个数值")
        x, y, vw, vh = vals
    elif w and h:
        x, y, vw, vh = 0.0, 0.0, w, h
    else:
        raise ValueError("SVG 需要 viewBox 或明确的画布宽高")
    for size in (vw, vh):
        positive(size, "画布尺寸")
    if not w:
        w = h * vw / vh if h else None
    if not w and width_mm is None:
        raise ValueError("SVG 缺少可用物理宽度，请传 --width-mm")
    target = width_mm * MM if width_mm else w * 72 / 96
    shape = h / w if w and h else vh / vw
    ht = target * shape
    positive(target, "实际栏宽")
    positive(ht, "排版高度")
    mode = root.get("preserveAspectRatio", "xMidYMid meet")
    sx, sy = target / vw, ht / vh
    if "none" not in mode:
        sx = sy = max(sx, sy) if "slice" in mode else min(sx, sy)
    dx = (target - vw * sx) * (0 if "xMin" in mode else 1 if "xMax" in mode else 0.5)
    dy = (ht - vh * sy) * (0 if "YMin" in mode else 1 if "YMax" in mode else 0.5)
    return target, ht, (sx, 0.0, 0.0, sy, dx - x * sx, dy - y * sy)


def _advance(s):
    return sum(
        0
        if unicodedata.combining(c)
        else 1
        if unicodedata.east_asian_width(c) in "WF"
        else 0.32
        if c.isspace()
        else 0.56
        for c in s
    )


def svg_page(path, width_mm, out):
    if path.stat().st_size > 32 * 1024 * 1024:
        raise ValueError("SVG 超过单文件检查上限")
    root = xml_document(path.read_bytes())
    if root.tag.rsplit("}", 1)[-1] != "svg":
        raise ValueError("文件没有 SVG 根元素")
    w, h, matrix = _svg_view(root, width_mm)
    labels, lines, hints, rects = [], [], set(), []
    shapes = 0

    def walk(node, parent, inherited, depth=0):
        nonlocal shapes
        if depth > 100:
            raise ValueError("SVG 嵌套过深")
        tag = node.tag.rsplit("}", 1)[-1]
        if tag in ("style", "script", "foreignObject", "image", "use", "textPath"):
            hints.add(tag)
        if tag in ("defs", "symbol") and any(t.tag.rsplit("}", 1)[-1] == "style" for t in node.iter()):
            hints.add("style")
        if tag in ("defs", "symbol", "clipPath", "mask", "metadata", "title", "desc"):
            return
        style = {**inherited, **node.attrib}
        for s in node.get("style", "").split(";"):
            if ":" in s:
                name, val = s.split(":", 1)
                style[name.strip()] = val.strip()
        if style.get("display") == "none" or style.get("opacity") == "0":
            return
        if tag == "svg" and depth:
            hints.add("嵌套画布")
        try:
            mat = product(parent, transform(style.get("transform", "").strip()))
        except ValueError:
            hints.add("未解析的坐标变换")
            mat = None
        if mat is not None:
            mat = tuple(_number(v) for v in mat)
            a, b, c, d, e, f = mat
        if tag == "text" and style.get("visibility") != "hidden":
            word = " ".join("".join(node.itertext()).split())
            if not word:
                return
            key = "#" + node.get("id") if node.get("id") else f"文本 {len(labels) + 1}"
            font = length(style.get("font-size"))
            x, y = length(node.get("x", 0)), length(node.get("y", 0))
            dx, dy = length(node.get("dx", 0)), length(node.get("dy", 0))
            if len(node) or any(t in style for t in ("writing-mode", "textLength", "font", "rotate")):
                hints.add("分行或复杂文字")
                labels.append(Label(key, word, None, None))
                return
            pt = font * math.hypot(c, d) if font is not None and mat is not None else None
            box = anchor = None
            if None not in (x, y, dx, dy, pt) and pt > 0:
                x, y = x + dx, y + dy
                anchor = (a * x + c * y + e, b * x + d * y + f)
                width = font * _advance(word)
                x -= {"middle": 0.5, "end": 1}.get(style.get("text-anchor"), 0) * width
                top = y - font * (
                    0.5 if style.get("dominant-baseline") in ("middle", "central") else 0.82
                )
                xy = [
                    (a * u + c * v + e, b * u + d * v + f)
                    for u in (x, x + width)
                    for v in (top, top + font)
                ]
                xs, ys = zip(*xy)
                box = (min(xs), min(ys), max(xs), max(ys))
            else:
                hints.add("缺少确定字号或单一坐标")
            labels.append(Label(key, word, box, pt, anchor))
        elif tag in ("rect", "circle", "ellipse", "path", "line", "polygon", "polyline"):
            shapes += 1
            if tag == "rect" and mat is not None and abs(b) + abs(c) < 1e-6:
                dims = [length(node.get(k, 0)) for k in ("x", "y", "width", "height")]
                if None not in dims:
                    x, y, dw, dh = dims
                    if dw > 0 and dh > 0:
                        left, right = sorted((a * x + e, a * (x + dw) + e))
                        top, bottom = sorted((d * y + f, d * (y + dh) + f))
                        rects.append((left, top, right, bottom))
            if tag == "line" and mat is not None and style.get("stroke", "none") != "none":
                ends = [length(node.get(k, 0)) for k in ("x1", "y1", "x2", "y2")]
                if None not in ends:
                    x, y, u, v = ends
                    lines.append(
                        (a * x + c * y + e, b * x + d * y + f, a * u + c * v + e, b * u + d * v + f)
                    )
        child_style = {
            k: style[k]
            for k in (
                "font-size",
                "font",
                "text-anchor",
                "visibility",
                "dominant-baseline",
                "writing-mode",
                "stroke",
            )
            if k in style
        }
        if mat is not None:
            for child in node:
                walk(child, mat, child_style, depth + 1)

    walk(root, matrix, {})
    if hints:
        out.append(
            problem("部分检查", "SVG", "需要按最终尺寸目视核对，未展开 " + "、".join(sorted(hints)))
        )
    return w, h, labels, lines, shapes, rects


def pdf_pages(path, width_mm, out):
    try:
        import pdfplumber
    except ImportError as exc:
        raise ValueError("检查 PDF 需要工作库的 pdfplumber") from exc
    try:
        with pdfplumber.open(path) as pdf:
            if not pdf.pages:
                raise ValueError("PDF 无可用页面")
            for i, page in enumerate(pdf.pages, 1):
                for dim in (page.width, page.height):
                    positive(dim, "PDF 页尺寸")
                scale = width_mm * MM / page.width if width_mm else 1.0
                labels, lines = [], []
                if page.rotation or page.cropbox != page.mediabox:
                    out.append(
                        problem("裁切", f"P{i}", "页面有旋转或裁切，按媒体框计算，复看实际可见范围。")
                    )
                for j, word in enumerate(page.extract_words(return_chars=True), 1):
                    r = tuple(
                        (word[k] - page.bbox[q % 2]) * scale
                        for q, k in enumerate(("x0", "top", "x1", "bottom"))
                    )
                    size = min((float(c["size"]) for c in word["chars"]), default=0)
                    labels.append(Label(f"P{i} 词{j}", word["text"], r, size * scale if size else None))
                for segment in page.lines:
                    if segment.get("stroke", True) and (
                        abs(segment["width"]) < 0.05 or abs(segment["height"]) < 0.05
                    ):
                        lines.append(
                            tuple(
                                (segment[k] - page.bbox[q % 2]) * scale
                                for q, k in enumerate(("x0", "top", "x1", "bottom"))
                            )
                        )
                if page.images:
                    out.append(
                        problem("位图区域", f"P{i}", "位图内部文字无法用文本层核对，需查看实际图面。")
                    )
                rects = [
                    tuple(
                        (r[k] - page.bbox[q % 2]) * scale
                        for q, k in enumerate(("x0", "top", "x1", "bottom"))
                    )
                    for r in page.rects
                ]
                yield (
                    page.width * scale,
                    page.height * scale,
                    labels,
                    lines,
                    len(page.lines) + len(page.curves) + len(page.rects),
                    rects,
                )
                page.close()
    except (OSError, ValueError):
        raise
    except Exception as exc:
        raise ValueError("PDF 解析失败，请检查是否加密、损坏或依赖不符") from exc


def _line_hits(box, line):
    # Only the inner region counts: touching a border is not a crossing.
    x, y, u, v = box
    px, py, qx, qy = line
    low, high = 0.0, 1.0
    for a, b, o, d in ((x, u, px, qx - px), (y, v, py, qy - py)):
        a, b = a + (b - a) * 0.15, b - (b - a) * 0.15
        if d == 0:
            if not a < o < b:
                return False
            continue
        t1, t2 = (a - o) / d, (b - o) / d
        low, high = max(low, min(t1, t2)), min(high, max(t1, t2))
    return low < high


def _layout(labels, lines, out, p):
    located = sorted((t for t in labels if t.box), key=lambda t: t.box[1])
    if len(located) > 1500 or len(lines) * len(located) > 1_000_000:
        out.append(problem("复杂页面", p, "文字或线段过多，跳过碰撞检查，建议单图复核。"))
        return
    hits = 0
    for i, word in enumerate(located):
        x, y, u, v = word.box
        for j in range(i + 1, len(located)):
            other = located[j]
            a, b, c, d = other.box
            if b >= v:
                break
            if min(c, u) - max(x, a) > max(0.5, 0.15 * min(c - a, u - x)) and min(v, d) - b > max(
                0.5, 0.25 * min(d - b, v - y)
            ):
                out.append(
                    problem(
                        "文字相交",
                        word.pos + " / " + other.pos,
                        "复看“" + word.text[:24] + "”与“" + other.text[:24] + "”的边界。",
                    )
                )
                hits += 1
            if hits >= 80:
                out.append(problem("报告截断", p, "仅列前 80 处碰撞，修正布局后再查。"))
                return
        if any(_line_hits(word.box, segment) for segment in lines):
            out.append(problem("线段穿字", word.pos, "疑有直线穿过“" + word.text[:32] + "”。"))
            hits += 1


def _blocks(rects, labels, width, height, args, issues, page):
    # Count each label once inside the smallest enclosing rectangle, not all nested panels.
    if args.kind != "示意图" or not rects:
        return []
    if len(rects) * len(labels) > 1_000_000:
        issues.append(problem("复杂页面", page, "矩形过多，跳过分框汇总。"))
        return []
    candidates = sorted(
        ((u - x) * (v - y), i, x, y, u, v)
        for i, (x, y, u, v) in enumerate(rects, 1)
        if 0 < (u - x) * (v - y) < 0.92 * width * height
    )
    boxes = {}
    for word in labels:
        if not word.box:
            continue
        x, y, u, v = word.box
        cx, cy = (x + u) / 2, (y + v) / 2
        for _, i, a, b, c, d in candidates:
            if a <= cx <= c and b <= cy <= d:
                boxes.setdefault(i, []).append(word)
                break
    results = []
    for i, words in sorted(boxes.items()):
        count = sum(len(re.sub(r"\s+", "", t.text)) for t in words)
        pos = f"{page} 矩形{i}"
        left, top, right, bottom = rects[i - 1]
        for word in words:
            x, y, u, v = word.box
            if min(x - left, y - top, right - u, bottom - v) < -0.5:
                over = [
                    f"{side}约 {gap / MM:.2f} mm"
                    for side, gap in (
                        ("左", left - x),
                        ("上", top - y),
                        ("右", u - right),
                        ("下", v - bottom),
                    )
                    if gap > 0.5
                ]
                issues.append(
                    problem(
                        "文字可能越框",
                        pos + " / " + word.pos,
                        "“" + word.text[:36] + "”估计超出框线，" + "、".join(over) + "，复看相邻箭头。",
                    )
                )
        results.append(
            {
                "位置": pos,
                "文字位置": [t.pos for t in words],
                "非空白字符数": count,
                "矩形pt": [round(z, 2) for z in rects[i - 1]],
            }
        )
        if count > args.label_length and len(words) > 1:
            tips = [tip for exp, tip in CUES if re.search(exp, "".join(t.text for t in words))]
            issues.append(
                problem(
                    "框内减字",
                    pos,
                    f"多个短标签合计 {count} 字符，检查是否把说明拆成多行留在框内。"
                    + "".join(tips[:2] or ["保留一个对象或动作，其余说明移到图注或方法段。"]),
                )
            )
    return results


def _check_page(page, dims, args, issues):
    w, h, labels, lines, shapes, rects = dims
    positive(w * h / (MM * 10) ** 2, "图稿面积")
    if not labels:
        issues.append(problem("无可读文字", page, "可能为转曲文字、纯图或扫描页。未核对标签或字号。"))
    sizes = [t.pt for t in labels if t.pt is not None]
    long_labels, chars, area = 0, 0, 0.0
    for t in labels:
        count = len(re.sub(r"\s+", "", t.text))
        chars += count
        if t.box:
            x, y, u, v = t.box
            area += (u - x) * (v - y)
            if min(x, y, w - u, h - v) < -0.25:
                issues.append(problem("可能越界", t.pos, "“" + t.text[:30] + "”的文字框超出当前画布。"))
        if args.min_pt and t.pt is not None and t.pt < args.min_pt - 1e-5:
            issues.append(
                problem(
                    "字号偏小",
                    t.pos,
                    f"“{t.text[:30]}”约 {t.pt:.2f} pt，低于指定的 {args.min_pt:g} pt。",
                )
            )
        if args.kind == "示意图" and count > args.label_length:
            long_labels += 1
            advice = [tip for exp, tip in CUES if re.search(exp, t.text)]
            issues.append(
                problem(
                    "标签减字",
                    t.pos,
                    f"“{t.text[:60]}”含 {count} 个非空白字符。"
                    + "".join(advice[:2] or ["保留一个动作或对象，理由和操作细节移到正文。"]),
                )
            )
    _layout(labels, lines, issues, page)
    if any(t.pt is None for t in labels) and args.min_pt:
        issues.append(problem("字号未核", page, "部分文字字号未能计算，需看成稿。"))
    return {
        "页": page,
        "宽mm": round(w / MM, 2),
        "高mm": round(h / MM, 2),
        "可读标签或词数": len(labels),
        "非空白字符数": chars,
        "长标签数": long_labels,
        "字符数每平方厘米": round(chars / (w * h / (MM * 10) ** 2), 2),
        "已定位文字框面积之和占比": round(area / (w * h), 4) if any(t.box for t in labels) else None,
        "最小字号pt": round(min(sizes), 2) if sizes else None,
        "已算字号数": len(sizes),
        "分框估计": _blocks(rects, labels, w, h, args, issues, page),
        "矢量形状数": shapes,
        "已检查直线候选数": len(lines),
        "标签": [
            {
                "位置": t.pos,
                "文字": t.text,
                "字号pt": round(t.pt, 2) if t.pt is not None else None,
                "文字框pt": [round(x, 2) for x in t.box] if t.box else None,
            }
            for t in labels
        ],
    }


def _examples(root, query):
    from collection import Collection, filename
    from casebook import related_plots

    if not filename(root).is_file():
        return {"说明": "未接入工作库，未检索实刊。", "结果": []}
    with closing(Collection(root)) as lib:
        rows = related_plots(lib, query)
        return {
            "说明": "按文字描述检索实刊候选，未做图像比对。",
            "结果": [
                {k: r[k] for k in ("编号", "图号", "图题", "PDF页", "原文回读") if k in r}
                for r in rows["结果"]
            ],
        }


def inspect_figure(args):
    from workflows import manifest

    path = args.figure
    for value, label in (
        (args.width_mm, "宽度"),
        (args.min_pt, "字号"),
        (args.label_length, "标签长度"),
    ):
        if value is not None:
            positive(value, label)
    issues = []
    suffix = path.suffix.lower()
    if suffix == ".svg":
        source = [svg_page(path, args.width_mm, issues)]
    elif suffix == ".pdf":
        source = pdf_pages(path, args.width_mm, issues)
    else:
        raise ValueError("请提供单图 SVG 或图稿 PDF")
    pages = [_check_page(f"P{i}", dims, args, issues) for i, dims in enumerate(source, 1)]
    try:
        defaults = manifest()["journals"].get(args.journal, {}).get("columns_mm", [])
    except ValueError:
        defaults = []
    view = (
        "按成稿遮住标签，检查两路输入、处理顺序和分支去向。图标须指向真实对象。"
        if args.kind == "示意图"
        else "查看坐标、单位、图例、样本量与误差含义，数据标签不按长短删减。"
    )
    return report(
        "图稿",
        [path],
        issues,
        "SVG 估计文字框，PDF 按文本层分词。面积不去重，字号依文件变换折算。"
        "示意图用文字框中心与最小包围矩形估计框内字数。只查显式直线和文字框，未核对曲线、箭头语义、字形轮廓或图标是否贴切。"
        "未指定最小字号时只报告数值。",
        图类=args.kind,
        期刊=args.journal,
        试排栏宽mm=defaults,
        版面=pages,
        人工复核=view,
        **({"近似画法": _examples(args.root.resolve(), args.like)} if args.like else {}),
    )
