"""Inspect only explicitly selected delivery files. Never package, upload or follow embedded links."""

import csv
import re
import zipfile

from audit_common import (
    digest,
    fields,
    load_json,
    problem,
    report,
    sequence,
    stamp,
    string,
    text,
    xml_document,
)

_MARKER = re.compile(
    r"\b(?:TODO|FIXME|TBD|XXX)\b|待填(?:写)?|待补(?:图|表|数据|引用|充)|"
    r"引用源未找到|未找到引用源|Error!\s*Reference source not found|"
    r"(?:图|表|公式|文献)\s*(?:\?\?|？？|[xX]+)|\\(?:todo|missingfigure)\b",
    re.I,
)
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"


def _marks(lines, name, issues, tag="L"):
    for i, line in enumerate(lines, 1):
        for hit in _MARKER.finditer(line):
            issues.append(problem("疑似占位", f"{name} {tag}{i}", hit.group()))


def _word(path, issues):
    try:
        with zipfile.ZipFile(path) as z:
            if z.namelist().count("word/document.xml") != 1:
                raise ValueError("缺少唯一的 Word 正文部件")
            info = z.getinfo("word/document.xml")
            if info.file_size > 32 * 1024 * 1024:
                raise ValueError("Word 正文部件过大，请单独核查")
            body = xml_document(z.read(info)).find(_W + "body")
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError) as exc:
        raise ValueError("无法读取 Word 包") from exc
    if body is None:
        raise ValueError("未找到 Word 正文")
    paras = list(body.iter(_W + "p"))
    paragraphs = ["".join(x.text or "" for x in p.iter(_W + "t")) for p in paras]
    _marks(paragraphs, path.name, issues, "段")
    heads = 0
    for p in paras:
        style = p.find(_W + "pPr/" + _W + "pStyle")
        if p.find(_W + "pPr/" + _W + "outlineLvl") is not None or (
            style is not None
            and re.fullmatch(r"(?:Heading|标题)\s*[1-9]", style.get(_W + "val", ""), re.I)
        ):
            heads += 1
    if not heads:
        issues.append(
            problem("Word 大纲", path.name, "未识别显式大纲或常用标题样式，请在导航窗格核对。")
        )
    if not any(p.strip() for p in paragraphs):
        issues.append(problem("Word 正文", path.name, "缺少可读正文。"))
    edits = sum(1 for key in ("del", "ins", "moveFrom", "moveTo") for _ in body.iter(_W + key))
    if edits:
        issues.append(problem("修订痕迹", path.name, "仍有修订标记，确认需要清稿还是带修订稿。"))
    return {
        "段落": len(paras),
        "显式标题": heads,
        "表": len(list(body.iter(_W + "tbl"))),
        "原生公式": len(list(body.iter(_M + "oMath"))),
        "修订标记": edits,
    }


def _pdf(path, issues):
    try:
        import pdfplumber
    except ImportError as exc:
        raise ValueError("缺少 pdfplumber，不能确认 PDF 页") from exc
    try:
        with pdfplumber.open(path) as pdf:
            if not pdf.pages:
                raise ValueError("PDF 无页面")
            pages = len(pdf.pages)
            blank = []
            for i, page in enumerate(pdf.pages, 1):
                content = page.extract_text() or ""
                if not content.strip():
                    blank.append(i)
                _marks([content], f"{path.name} P{i}", issues, "文本层")
                page.close()
    except Exception as exc:
        raise ValueError("PDF 无法完整读取 " + type(exc).__name__) from exc
    if len(blank) == pages:
        issues.append(problem("PDF 文本层", path.name, "未读出文字，请查看图像或转曲版原件。"))
    return {"页数": pages, "无可读文本页": blank}


def _inspect(path, draft, issues, reply=False):
    ext = path.suffix.lower()
    kind, info = "其他", {}
    if not path.stat().st_size:
        raise ValueError("空文件")
    if ext == ".docx":
        info = _word(path, issues)
        kind = "正文Word" if path.stem.casefold() == draft.stem.casefold() else "其他"
    elif ext == ".pdf":
        info = _pdf(path, issues)
        kind = "正文PDF" if path.stem.casefold() == draft.stem.casefold() else "其他PDF"
    elif ext == ".svg":
        doc = xml_document(path.read_bytes())
        if doc.tag.split("}")[-1] != "svg":
            raise ValueError("非 SVG 根元素")
        if not any(
            x.tag.split("}")[-1]
            in (
                "path",
                "text",
                "image",
                "rect",
                "use",
                "line",
                "circle",
                "polygon",
                "polyline",
                "ellipse",
            )
            for x in doc.iter()
        ):
            raise ValueError("未发现 SVG 图元")
        kind = "图"
    elif ext in (".png", ".jpeg", ".jpg", ".tiff", ".tif"):
        try:
            from PIL import Image

            with Image.open(path) as img:
                info.update({"像素尺寸": list(img.size), "格式": img.format})
                img.verify()
        except Exception as exc:
            raise ValueError("未能验证位图 " + type(exc).__name__) from exc
        kind = "图"
    elif ext in (".csv", ".tsv"):
        try:
            with path.open("r", encoding="utf-8-sig", newline="") as stream:
                rows = csv.reader(stream, delimiter="," if ext == ".csv" else "\t", strict=True)
                first = next(rows, [])
                if (
                    not first
                    or not any(v.strip() for v in first)
                    or not any(any(cell.strip() for cell in r) for r in rows)
                ):
                    raise ValueError("缺表头或数据行")
        except csv.Error as exc:
            raise ValueError("表格无法读取") from exc
        kind = "数据"
    elif ext == ".bib":
        from reference_audit import _records

        info["条目"] = len(list(_records(text(path))))
        if not info["条目"]:
            raise ValueError("未找到 BibTeX 条目")
        kind = "参考文献"
    elif ext in (".md", ".txt", ".tex"):
        body = text(path)
        if not body.strip():
            raise ValueError("空白文档")
        _marks(body.splitlines(), path.name, issues)
    if reply:
        if ext not in (".txt", ".md", ".tex", ".docx", ".pdf"):
            raise ValueError("回复信请提供文本、DOCX 或 PDF")
        kind = "回复"
    return kind, info


def _review(path, current, supplied, issues):
    audit = load_json(path)
    kind = audit.get("类型", "")
    if audit.get("核查版") != 6 or kind not in ("统计", "论证", "返修回复", "图稿", "书目", "汇总审读"):
        raise ValueError("请提供本版 stats、argument、response、figcheck、refcheck 或审读汇总")
    rows = sequence(audit.get("待核项"), "待核项", True)
    if type(audit.get("待核数")) is not int or len(rows) != audit["待核数"]:
        raise ValueError("待核数与条目不符")
    inputs = sequence(audit.get("输入"), "报告输入")
    if kind in ("论证", "返修回复", "汇总审读") and not audit.get("稿件SHA256"):
        raise ValueError("缺少稿件版本")
    if "稿件SHA256" in audit and audit["稿件SHA256"] != current:
        issues.append(problem("稿件版本", path.name, "报告针对其他版本，需在本轮稿件上复算。"))
    for ref in inputs:
        fields(ref, ("文件", "SHA256"))
        key = string(ref["文件"])
        sha = string(ref["SHA256"])
        if not re.fullmatch("[0-9a-f]{64}", sha):
            raise ValueError("无效的报告输入指纹")
        if key not in supplied:
            issues.append(
                problem("未提供核查输入", path.name, key + " 未列入本次材料，可用 --input 指定。")
            )
        elif sha not in supplied[key]:
            issues.append(problem("输入已更新", path.name, key + " 的内容与生成报告时不符。"))
    if rows:
        issues.append(problem("报告待核", path.name, f"另有 {len(rows)} 条记录要回查。"))
    if kind == "返修回复":
        open_rows = audit.get("仍待复核数")
        if (
            type(open_rows) is not int
            or open_rows < 0
            or open_rows != len(sequence(audit.get("仍待复核编号"), "未结编号", True))
        ):
            raise ValueError("缺少有效的未结意见数")
        if open_rows:
            issues.append(problem("仍有未结意见", path.name, f"{open_rows} 项须依据原始意见复核。"))
    if kind == "统计" and not audit.get("核稿"):
        issues.append(problem("未绑定稿件", path.name, "统计结果尚未绑定正文读数。"))
    if kind == "论证" and not audit.get("论证"):
        issues.append(problem("未登记论证", path.name, "候选清单未标明主张与证据的对应关系。"))
    return {"类型": kind, "待核数": len(rows)}


def preflight(draft, files=(), reports=(), require=(), inputs=(), reply=None, figures=()):
    if draft.suffix.lower() not in (".tex", ".txt", ".md") or not text(draft).strip():
        raise ValueError("请提供非空的 UTF-8 正文源文件")
    artifacts = [*files, *figures, *([reply] if reply else [])]
    all_files = [draft, *artifacts, *inputs, *reports]
    if len({p.resolve() for p in all_files}) != len(all_files):
        raise ValueError("各文件只需指定一次，请核对用途")
    if len({p.name.casefold() for p in [draft, *artifacts]}) != len(artifacts) + 1:
        raise ValueError("交付件存在同名文件，请核对版本")
    problems, items, verified, seen, supplied = [], [], [], set(), {}
    for path in all_files:
        supplied.setdefault(path.name, set()).add(digest(path))
    delivery_versions = {p.name.casefold(): digest(p) for p in artifacts}
    for p in inputs:
        current = delivery_versions.get(p.name.casefold())
        if current and digest(p) != current:
            problems.append(
                problem("交付件多版本", p.name, "核查输入中有同名旧版，需用实际交付件重跑有关检查。")
            )
    _marks(text(draft).splitlines(), draft.name, problems)
    for path in artifacts:
        try:
            category, info = _inspect(path, draft, problems, reply == path)
            if path in figures:
                if category not in ("其他PDF", "图"):
                    raise ValueError("指定图需为独立的 PDF、SVG 或位图")
                category = "图"
            seen.add(category)
        except ValueError as exc:
            problems.append(problem("交付件异常", path.name, str(exc)))
            category, info = "未核实", {}
        items.append({**stamp(path), "类别": category, **info})
    for p in reports:
        try:
            verified.append({**stamp(p), **_review(p, digest(draft), supplied, problems)})
        except ValueError as exc:
            problems.append(problem("报告无效", p.name, str(exc)))
    for label in sorted(set(require) - seen):
        problems.append(problem("缺交付件", label, "未找到能识别为此类别的有效文件。"))
    return report(
        "投稿预检",
        all_files,
        problems,
        "只核对明确提供的文件、指定类别、占位词与本轮报告的直接输入。"
        "不自动读入嵌套路径，不判定排版、匿名、引用支撑、内容一致或符合投稿要求。"
        "未打包、联网或投稿。",
        draft,
        交付件=items,
        核查报告=verified,
        仅核对用=[stamp(p) for p in inputs],
        要求=sorted(set(require)),
        结果="存在待核项" if problems else "所选检查未见异常，仍需人工签核",
        人工复核=[
            "核对目标刊清单、作者和匿名要求。",
            "比较源稿、Word、PDF 的公式、图表、引用与换页。",
            "核清未答意见、投稿信、声明及附件，排除原始数据和不拟公开的内部报告。",
        ],
    )
