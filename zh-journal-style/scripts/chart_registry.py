"""Extract possible captions on demand. Only explicit review records enter the catalogue."""

import csv
import re
import json

from plate_layout import caption_lines, page_chars


def candidates(path):
    # The optional second parser must not fail an already committed sync.
    # Never synthesize a caption if the text layer is unreadable.
    try:
        return _captions(path)
    except Exception as exc:
        return [{"状态": "无法自动定位图题，保留原文检索，需回看原件", "原因": type(exc).__name__}]


def _captions(path):
    """Bilingual captions share one entry. Standalone Chinese numbers are proposals only."""
    import pdfplumber

    result = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            for _, line in caption_lines(page_chars(page)):
                # Separate columns on a wide horizontal gap before another caption.
                for i, c in enumerate(line):
                    if c[0] not in ("图", "表") or (i and c[1] - line[i - 1][3] < 10):
                        continue
                    end = next(
                        (j for j in range(i + 2, len(line)) if line[j][1] - line[j - 1][3] > 18),
                        len(line),
                    )
                    text = "".join(x[0] for x in line[i:end])
                    m = re.match(r"^([图表])0*([1-9]\d{0,2})(?!\d)(.{2,160})$", text)
                    if not m or re.match("所示|给出|展示|显示|说明|中|可知|可以|表示", m[3]):
                        continue
                    result.append(
                        {
                            "类型": m[1],
                            "编号": int(m[2]),
                            "题名候选": m[3],
                            "题页": page.page_number,
                            "状态": "待核，须确认实际图界、题名、版位和跨页情况",
                        }
                    )
            page.close()
    return result


def registrations(lib, docs, approved):
    """Load a complete explicitly supplied overlay. Preserve valid past entries on rebuild."""
    from supplement import active, CATALOG
    from readings import published

    if approved is None:
        pack, _ = active(lib)
        if pack:
            return pack["approved"]
        # After sync only carry over per-PDF approvals from the current pointer.
        # Do not restore text claims, previews or withdrawn originals from a stale batch.
        from supplement import home, batch_path, digest, file_in

        path = home(lib) / "current"
        if not path.is_file():
            return []
        key = path.read_text("ascii").strip()
        data = file_in(batch_path(lib, key), "manifest.json").read_bytes()
        if digest(data) != key:
            raise ValueError("上一批清单异常，不能沿用登记记录")
        items = [
            r
            for r in json.loads(data)["approved"]
            if r["论文编号"] in docs and r["文献SHA256"] == docs[r["论文编号"]]["sha256"]
        ]
    else:
        items = json.loads(approved.read_text("utf-8-sig"))
    if not isinstance(items, list):
        raise ValueError("登记文件须为已核图表的 JSON 数组")
    with CATALOG.open(encoding="utf-8-sig", newline="") as f:
        used = {
            (r["库内编号"], "图", int(r["图号"]))
            for r in csv.DictReader(f)
            if r["库内编号"] in docs and r["原件SHA256"] == docs[r["库内编号"]]["sha256"]
        }
    used.update((r["paper"], "表", r["visual"]["number"]) for r in published(lib, "表解"))
    required = {
        "论文编号",
        "文献SHA256",
        "类型",
        "编号",
        "题名",
        "起页",
        "题页",
        "版位",
        "主图形",
        "已确认",
    }
    result = []
    for r in items:
        if not isinstance(r, dict) or set(r) != required or r["已确认"] is not True:
            raise ValueError("图表登记必须完整且逐项确认")
        doc = docs.get(r["论文编号"])
        if (
            not doc
            or r["文献SHA256"] != doc["sha256"]
            or r["类型"] not in ("图", "表")
            or not all(type(r[k]) is int and r[k] > 0 for k in ("编号", "起页", "题页"))
            or not 1 <= r["起页"] <= r["题页"] <= doc["pages"]
            or r["版位"] not in ("左栏", "右栏", "跨栏")
            or not all(
                isinstance(r[k], str) and 0 < len(r[k].strip()) <= 260 for k in ("题名", "主图形")
            )
        ):
            raise ValueError("图表来源、版位或页码无效")
        unique = (doc["id"], r["类型"], r["编号"])
        if unique in used:
            raise ValueError("同一原件中图表编号重复")
        used.add(unique)
        result.append(r)
    return result


def overlay(lib):
    from supplement import active

    pack, _ = active(lib)
    return pack["approved"] if pack else []


def figure_rows(lib, fields):
    from figures import CAPTION

    for a in overlay(lib):
        if a["类型"] != "图":
            continue
        row = dict.fromkeys(fields, "")
        row.update(
            {
                "库内编号": a["论文编号"],
                "图号": a["编号"],
                "PDF起页": a["起页"],
                "PDF图题页": a["题页"],
                "版位": a["版位"],
                "主图形": a["主图形"],
                "原件SHA256": a["文献SHA256"],
                CAPTION: a["题名"],
            }
        )
        yield row


def registered_tables(lib, q, paper, number):
    from supplement import docs_for, original

    docs = docs_for(lib)
    for r in overlay(lib):
        p = r["论文编号"]
        if r["类型"] != "表" or (paper and p != paper) or (number and r["编号"] != number):
            continue
        if p not in docs or r["文献SHA256"] != docs[p]["sha256"]:
            continue
        if not (paper and number) and not all(t in r["题名"].casefold() for t in q.casefold().split()):
            continue
        f = original(lib, docs[p])
        yield {
            "编号": f"{p}-table-{r['编号']}",
            "论文编号": p,
            "论文": docs[p]["file"],
            "表号": r["编号"],
            "表页": r["题页"],
            "题名": r["题名"],
            "PDF": str(f),
            "正文页": [],
            "原文编号": [],
            "关联方式": "已核原页，尚无表解",
        }
