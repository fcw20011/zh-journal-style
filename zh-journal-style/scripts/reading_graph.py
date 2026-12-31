"""Follow scoped provenance in both directions. A search hit never creates a support edge."""
import re

import link_index
from claim_links import links as claims
from page_links import compact, LABEL
from readings import published
import supplement as v4


def _source(path, page):
    return path.as_uri() + "#page=" + str(page)


def _paragraph(g, identifier, path):
    b = g["parents"][identifier]
    out = {"段落": g["paper"] + "/" + identifier, "章节": b["section"], "位置": b["heading"],
           "章节来源": b.get("source", "自动解析，待核"), "PDF页": [b["first"], b["last"]],
           "原页": _source(path, b["first"]), "正文": b["text"]}
    if b["last"] > b["first"]:
        # The PDF text layer may insert table rows in the middle of a sentence.
        # Preserve the indexed text verbatim. Sharing a page is not a support edge.
        out["跨页核对"] = {
            "提示": "跨页抽取可能夹入图表、栏间文字或页眉。请对照前页末行和续页首行，勿直接拼句或取数。",
            "原页链接": [_source(path, i) for i in range(b["first"], b["last"] + 1)],
            "页内图表仅供定位": [
                name for name, t in g["targets"].items()
                if t["first"] <= b["last"] and t["last"] >= b["first"]
            ],
        }
    return out


def _anchor(a, path):
    hit = {"角色": a["role"], "PDF页": a["page"], "原页": _source(path, a["page"]),
           "栏": {0: "整行或未分栏", 1: "左", 2: "右"}[a["column"]],
           "行框": a["line_box"], "所在行": a["line"], "行内起点": a["offset"]}
    if a.get("continuation"):
        hit["续行框"] = a["continuation"]
    if a.get("number_box"):
        hit["编号框"] = a["number_box"]
    return hit


def _anchors(t):
    return sorted(t["anchors"], key=lambda a: (
        a["role"] != "正文提及", a["page"] != t.get("mention"), "parent" not in a,
        abs(a["page"] - t["first"]), a["page"], a["order"], a["offset"]
    ))


def _source_summary(t, g, path, *, full=False):
    body = [a for a in _anchors(t) if a["role"] == "正文提及"]
    eligible = [a for a in body if "mention" not in t or a["page"] == t["mention"]]
    concise = {"图表页": list(range(t["first"], t["last"] + 1)),
               "正文提及候选页": sorted({a["page"] for a in body}), "已核主张编号": t["claims"],
               "用途": "定位原文，编号和相邻内容不能单独证明比较结论。"}
    if "observed" in t:
        concise["图面复核"] = t["observed"]
    if "mention" in t:
        concise["对读登记提及页"] = t["mention"]
        concise["对读编号"] = t["note"]
    if eligible:
        a = eligible[0]
        concise["正文定位"] = _anchor(a, path)
        if "parent" in a:
            parent = _paragraph(g, a["parent"], path)
            if not full and len(parent["正文"]) > 300:
                # Return a window around the matched line, not the first 300 characters.
                text = parent.pop("正文")
                pos = text.find(a["line"])
                if pos >= 0:
                    start = max(0, min(len(text) - 300, pos - 105))
                    parent["段内节选"] = ("…" if start else "") + text[start:start + 300] + (
                        "…" if start + 300 < len(text) else "")
                else:
                    parent["段内节选"] = a["line"]
                parent["完整段落"] = "用 trace 按论文和图表号展开"
            concise["解释段候选"] = parent
        concise["状态"] = "登记页与正文编号吻合" if "mention" in t else "自动定位，需核页"
    else:
        concise["状态"] = "未定位登记页正文，保留原页" if "mention" in t else "仅图表页，正文待核"
    return concise


class Reader:
    """Use the same snapshot throughout one response. Only open requested papers."""
    def __init__(self, lib):
        self.lib = lib
        self.index, self.key = link_index.active(lib)
        self.docs = v4.docs_for(lib) if self.index else {}
        self.loaded = {}

    def get(self, paper):
        if not self.index:
            raise ValueError(self.key)
        if paper not in self.docs:
            raise ValueError("当前研究型学习集没有这篇论文")
        if paper not in self.loaded:
            self.loaded[paper] = link_index.graph(self.lib, self.index, self.key, self.docs[paper])
        return self.loaded[paper]

    def annotate(self, rows, kind):
        if not self.index:
            return
        for h in rows:
            p, name = (h["编号"], "图" + str(h["图号"])) if kind == "图" else (
                h["论文编号"], "表" + str(h["表号"]))
            try:
                g, path = self.get(p)
                t = g["targets"][name]
                h["原文回读"] = _source_summary(t, g, path)
            except link_index.ERRORS as exc:
                h["原文回读"] = {"状态": "关联不可用，回到已验证的原页。" + str(exc)}

    def parent(self, row):
        g, path = self.get(row["paper"])
        pid = g["unit_parent"].get(row["uid"])
        if pid is None:
            return {"状态": "未唯一定位同篇父段，仅用原片段。", "原页": _source(path, row["first"])}
        detail = _paragraph(g, pid, path)
        if (detail["章节"] != row["section"] or compact(row["text"]) not in compact(detail["正文"])
                or detail["PDF页"] != [row["first"], row["last"]]):
            raise ValueError("段落与原文片段不符")
        return {"状态": "同篇同页，片段文字唯一吻合", **detail}

    def add_context(self, items, raw):
        if not self.index:
            return
        for item, r in zip(items, raw):
            try:
                item["段落回读"] = self.parent(r)
            except link_index.ERRORS as exc:
                item["段落回读"] = {"状态": "关联不可用。" + str(exc)}


def annotate(lib, items, kind):
    if items:
        Reader(lib).annotate(items, kind)


def source_context(lib, result):
    r = result["记录"]
    if r["kind"] == "原文":
        Reader(lib).add_context([result], [r])
    return result


def _raw(lib, paper, uid):
    r = lib.show(uid)["记录"]
    if r["kind"] != "原文" or r["paper"] != paper:
        raise ValueError("片段不属于指定论文的原文")
    return r


def _name(name):
    value = compact(name)
    if not LABEL.fullmatch(value):
        raise ValueError("须指定完整图表号，如 图7 或 表12")
    return value


def trace(lib, paper, *, target=None, claim=None, uid=None):
    """Expose paths, not arbitrary graph completion. All edge IDs are scoped to this paper."""
    if sum(x is not None for x in (target, claim, uid)) > 1:
        raise ValueError("每次从一个图表、主张或原文片段查起")
    reader = Reader(lib)
    g, path = reader.get(paper)
    records = g["targets"]
    selected = claims(lib, paper, claim=claim)["结果"] if claim is not None else []
    if claim is not None:
        if not selected or not claim:
            raise ValueError("没有对应主张")
        target = selected[0]["图表"]
    answer = {"论文编号": paper, "论文": reader.docs[paper]["file"], "原件": str(path),
              "原件SHA256": g["sha"], "关联批次": reader.key, "主库版本": lib.version,
              "范围": "仅回读同篇实刊。页码从 1 起。坐标依次为左、上、右、下的页面比例。"
                      "正文位置与相邻段落只作线索，支持范围以已核主张的条件、比较和限制为准。"}
    outline = next(published(lib, "对读", paper), None)
    if outline:
        answer["研究问题"] = outline["question"]
        answer["章节导航"] = [{"章节": x["section"], "读法": x["focus"], "原文编号": x["uids"],
                               "依据": x["basis"]} for x in outline["trail"]]
    def index_row(name):
        t = records[name]
        return {"图表": name, "题名或主题": t.get("caption") or t.get("topic"),
                "起止页": [t["first"], t["last"]], "主张编号": t["claims"],
                "正文候选页": sorted({a["page"] for a in t["anchors"] if a["role"] == "正文提及"})}

    def order(name):
        return name[0], int(name[1:])

    edges = []
    def edge(src, relation, dst):
        record = [src, relation, dst]
        if record not in edges:
            edges.append(record)

    if uid is not None:
        row = _raw(lib, paper, uid)
        parent = reader.parent(row)
        answer.update({"原文编号": uid, "原文": row["text"], "段落回读": parent})
        if "段落" in parent:
            edge(uid, "属于", parent["段落"])
        matches = set()
        for m in LABEL.finditer(row["text"]):
            name = compact(m[0])
            if name in records:
                matches.add(name)
                edge(uid, "提及", name)
        for name, item in records.items():
            if uid in item.get("linked", ()):
                matches.add(name)
                edge(item["note"], "登记关联", uid)
        # Only manual links may make a passage a source of a particular claim.
        linked = [c for c in claims(lib, paper)["结果"] if uid in {s["编号"] for s in c["关联原文"]}]
        for c in linked:
            matches.add(c["图表"])
            edge(c["编号"], "已核来源", uid)
            edge(c["编号"], c["关系"], c["图表"])
        answer.update({"涉及图表": [index_row(n) for n in sorted(matches, key=order)],
                       "主张回查": linked, "关系": edges})
    elif target is None:
        answer["图表目录"] = [index_row(n) for n in sorted(records, key=order)]
        answer["主张回查"] = claims(lib, paper)["结果"]
    else:
        name = _name(target)
        if name not in records:
            raise ValueError("本篇尚未登记该图表，请查原页")
        t = records[name]
        answer.update(index_row(name))
        answer["原文回读"] = _source_summary(t, g, path, full=True)
        answer["原页链接"] = [_source(path, i) for i in range(t["first"], t["last"] + 1)]
        answer["页内定位"] = []
        parents = {}
        if "note" in t:
            edge(t["note"], "解读", name)
            for source in t["linked"]:
                edge(t["note"], "登记关联", source)
        for a in _anchors(t):
            loc = _anchor(a, path)
            if "parent" in a:
                pid = a["parent"]
                block = parents.setdefault(pid, _paragraph(g, pid, path))
                loc["所在段"] = block["段落"]
                edge(block["段落"], "提及", name)
            answer["页内定位"].append(loc)
        answer["解释段候选"] = list(parents.values())
        answer["主张回查"] = selected if claim else claims(lib, paper, target=name)["结果"]
        referenced = {}
        for c in answer["主张回查"]:
            if c["编号"] not in t["claims"]:
                raise ValueError("主张已变化，请重新核验关联索引")
            edge(c["编号"], c["关系"], name)
            for ref in c["关联原文"]:
                source = ref["编号"]
                edge(c["编号"], "已核来源", source)
                if source not in referenced:
                    r = _raw(lib, paper, source)
                    referenced[source] = {"编号": source, "原文": r["text"], "段落回读": reader.parent(r)}
        answer["主张来源"] = list(referenced.values())
        answer["关系"] = edges
        if name[0] == "图":
            from figures import figures
            match = figures(lib, paper=paper, number=int(name[1:]), top=1)["结果"]
            if match:
                answer["图像"] = {k: match[0][k] for k in ("图题", "预览状态", "预览", "核对提醒") if k in match[0]}
    if link_index.active(lib)[1] != reader.key:
        raise ValueError("关联批次已切换，请重试")
    return answer
