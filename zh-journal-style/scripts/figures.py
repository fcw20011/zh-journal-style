"""Find annotated figures from the research papers still present in a live collection."""
import csv
from itertools import chain
import re
from pathlib import Path

from corpus import sha
from ingest import JOURNAL, RESEARCH

INDEX = Path(__file__).resolve().parents[1] / "references" / "figures-v2.csv"
CAPTION = "中文图题（检索用）"
GRID = "折线柱条面板（行×列）"
NOTES = ("精读主题", "读图问题", "观察", "迁移建议")
FIELDS = ("库内编号", "论文题名（据文件名）", "第一作者", CAPTION,
          "主图形", "主要内容", "版位", GRID, "折线柱条用色", *NOTES)


def matches_term(term, row, text):
    if term == "单栏":
        return row["版位"] in ("左栏", "右栏")
    if term in ("左栏", "右栏", "跨栏"):
        return term == row["版位"]
    if re.fullmatch(r"\d+[x×]\d+", term):
        return term.replace("x", "×") == row[GRID]
    if term in ("折线图", "柱状图"):
        return row["主图形"] == {"折线图": "折线与波形", "柱状图": "柱条与直方图"}[term]
    return term in text


def normalized(title):
    return " ".join(title.casefold().split())


def figures(lib, query="", *, paper=None, number=None, cases=False, top=3, offset=0, previews=True):
    """Use the active PDF path, not a historical path from the annotation table."""
    docs = {d["id"]: d for d in lib.documents(JOURNAL, RESEARCH)}
    from readings import published
    notes={(r["paper"],r["visual"]["number"]):r for r in published(lib,"图解")}
    exact_key = bool(paper and number is not None)
    wanted = "" if exact_key else normalized(query)
    terms = wanted.split()
    verified = {}
    matches = []
    with INDEX.open(encoding="utf-8-sig", newline="") as stream:
        from chart_registry import figure_rows
        for row in chain(csv.DictReader(stream), figure_rows(lib, FIELDS)):
            key = row["库内编号"]
            doc = docs.get(key)
            if not doc or doc["sha256"] != row["原件SHA256"]:
                continue
            if not row["论文题名（据文件名）"]:
                row["论文题名（据文件名）"] = doc["file"]
                row["第一作者"] = Path(doc["file"]).stem.rsplit("_",1)[-1]
            if paper and key.casefold() != paper.casefold():
                continue
            if number is not None and int(row["图号"]) != number:
                continue
            more=notes.get((key,int(row["图号"])))
            if more and more["original_sha256"]==doc["sha256"]:
                row.update({"精读主题":more["topic"],"读图问题":more["question"],
                            "观察":more["observation"],"迁移建议":more["advice"]})
            if cases and not row["精读主题"]:
                continue
            haystack = " ".join(row[k] for k in FIELDS).casefold()
            if normalized(row[CAPTION]) != wanted and not all(matches_term(term, row, haystack) for term in terms):
                continue
            first, last = int(row["PDF起页"]), int(row["PDF图题页"])
            if not 1 <= first <= last <= doc["pages"]:
                raise ValueError(f"{key} 图 {row['图号']} 的页码超出原件范围")
            path = lib.root / doc["path"]
            if key not in verified:
                verified[key] = path.is_file() and sha(path) == doc["sha256"]
            if not verified[key]:
                continue
            item = {"编号": key, "第一作者": row["第一作者"], "论文": row["论文题名（据文件名）"],
                    "图号": int(row["图号"]), "图题": row[CAPTION], "主要内容": row["主要内容"],
                    "主图形": row["主图形"], "版位": row["版位"], "原件": str(path),
                    "PDF页": list(range(first, last + 1))}
            if row[GRID]:
                item["面板"] = row[GRID]
                item["用色"] = row["折线柱条用色"]
            if row["精读主题"]:
                item.update({k: row[k] for k in NOTES})
            if more:
                item["对读编号"]=more["uid"]
                item["正文提及页"]=more["visual"]["mention_page"]
                item["关联原文编号"]=more["source_uids"]
                item["关联方式"]=("已关联含图号的片段" if more["visual"]["mentioned"] else
                                 "同篇相关片段不含图号，查正文提及页" if more["source_uids"] else "仅定位原页，入库片段不完整")
                if more.get("risk"):item["核对提醒"]=more["risk"]
            matches.append(item)
    exact = [r for r in matches if wanted and normalized(r["图题"]) == wanted]
    matches.sort(key=lambda x: (bool(wanted) and normalized(x["图题"]) != wanted,
                                not paper and "精读主题" not in x))
    if exact_key or exact:
        for item in exact if exact else matches:
            item["定位方式"] = "论文编号和图号" if exact_key else "完整图题"
    if len(exact) > 1:
        for item in exact:
            item["同名提醒"] = "有多个相同图题，请按作者、页码或论文编号区分。"
    selected = matches[offset:offset + top]
    if previews and selected:
        from supplement import attach_plates
        attach_plates(lib,selected)
        from reading_graph import annotate
        annotate(lib, selected, "图")
    return {"当前库版本": lib.version, "绘图标注版本": 2, "在库图解":len(notes),"已叠加在库图解":sum(r["visual"]["added"] for r in notes.values()),
            "范围": f"{JOURNAL} · {RESEARCH} · 当前在库且原件一致的已标注图",
            "同名图题数":len(exact), "匹配篇数": len({item["编号"] for item in matches}), "匹配图数": len(matches),
            "原件缺失或不符": [k for k, ok in verified.items() if not ok],
            "结果": selected}
