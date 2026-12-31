"""Resolve explicit corpus references before ranking by similarity."""

import re

from edit_intent import active_text
from preferences import profile
from writing_query import route, scopes_for


# IDs are ASCII tokens. Do not treat an embedded model name or an unqualified
# 图8 in a user's own draft as a request for a particular published paper.
_ID = re.compile(r"(?<![A-Za-z0-9_])((?:R\d{2,3}|P[0-9a-f]{16}))(?:-(\d{3,}))?(?![A-Za-z0-9_-])")
_CLAIM = re.compile(r"(?<![A-Za-z0-9_])(C\d{2,3})(?![A-Za-z0-9_-])")
_PREFIX = re.compile(r"(?:查阅|查|核对|核查|查看|回查|定位|对照|看|论文|文献|原文|片段|主张|编号|实刊|写作库|库中|库里)\s*[：:]?\s*$")


def _explicit(match, query):
    before = query[:match.start()].strip()
    after = query[match.end():].lstrip()
    if re.search(r"型号|配置|模型|版本", before[-3:]) or re.match(r"(?:的)?(?:型号|配置|模型|版本)", after):
        return False
    return not before or _PREFIX.search(before) or re.match(r"(?:的)?\s*[图表]\s*\d", after)


def resolve(lib, query, paper):
    """Return a paper filter plus, when present, one verified trace."""
    from page_links import LABEL, compact
    from reading_graph import trace

    active = active_text(query)
    ids = list(_ID.finditer(active))
    checks = list(_CLAIM.finditer(active))
    if not paper and not any(m[2] or _explicit(m, active) for m in ids) and not any(
        _explicit(m, active) for m in checks
    ):
        return paper, None
    papers = {m[1] for m in ids}
    if paper:
        papers.add(paper)
    uids = {m[0] for m in ids if m[2]}
    claims = {m[0] for m in checks if _explicit(m, active) or papers}
    targets = {compact(m[0]) for m in LABEL.finditer(active)}
    if re.search(r"(?<![附图表])[图表]\s*\d+", active) and not targets:
        raise ValueError("请核对本库登记的完整图表号，如 图7 或 表12，分级编号先用 trace 查看目录")
    if max(map(len, (papers, uids, claims, targets))) > 1:
        raise ValueError("问题含多个论文或定位编号，请按论文和图表分别回查，并核对 --paper")
    paper = next(iter(papers), None)
    target = next(iter(targets), None)
    uid = next(iter(uids), None)
    claim = next(iter(claims), None)
    if uid and (claim or target):
        raise ValueError("请分别用原文片段编号和图表或主张编号回查，核对关联后再合并")
    if claim:
        from claim_links import links

        match = links(lib, paper, claim=claim, target=target)["结果"][0]
        paper = match["论文编号"]
    if not (target or uid or claim):
        return paper, None
    hit = trace(lib, paper, target=None if claim else target, claim=claim, uid=uid)
    return paper, hit


def direct(lib, hit, query, section, purpose, top, project, disabled):
    """Only show explicitly linked sources. Never backfill an unreviewed figure."""
    from casebook import brief, related_plots
    from reading_graph import Reader
    from writing_query import table_search

    paper = hit["论文编号"]
    target = hit.get("图表")
    checks = hit["主张回查"]
    ids = ([hit["原文编号"]] if "原文编号" in hit else
           list(dict.fromkeys(s["编号"] for c in checks for s in c["关联原文"])))
    rows = [lib.show(key)["记录"] for key in ids]
    if any(row["paper"] != paper or row["kind"] != "原文" for row in rows):
        raise ValueError("来源与指定论文不一致，请重新核验关联索引")
    task, _ = route(query, section)
    sections = {r["section"] for r in rows}
    if not task and len(sections) == 1:
        task = next(iter(sections))
    chosen = [r for r in rows if not task or r["section"] == task][:top]
    raw = [brief(r) for r in chosen]
    reader = Reader(lib)
    reader.add_context(raw, chosen)
    plots = tables = None
    if target:
        number = int(target[1:])
        if target.startswith("图"):
            plots = related_plots(lib, "", paper=paper, number=number, top=1)
        else:
            tables = table_search(lib, "", paper=paper, number=number, top=1)
    if reader.key != hit["关联批次"]:
        raise ValueError("关联索引已切换，请重新回查")
    fields = ("论文编号", "论文", "原件", "原件SHA256", "图表", "题名或主题", "起止页",
              "正文候选页", "原页链接", "原文编号", "涉及图表")
    focus = {k: hit[k] for k in fields if k in hit}
    focus["关联原文编号"] = ids
    focus["可用章节"] = sorted(sections)
    status = "已核对原页，请逐条查看关系和限制" if checks else "没有对应的已核主张，仅可定位原页"
    return {
        "库版本": lib.version, "关联索引": reader.key, "任务": purpose,
        "检索模式": "按编号回查", "适用章节": task, "精确定位": focus,
        "范围": "仅列指定来源。章节筛选只影响原文摘录，关联编号和主张限制完整保留。",
        "写作笔记": [], "章节案例": [], "通用笔记": [], "实验对读": [],
        "同章节原文": raw, "同篇对照": [], "对照章节原文": {},
        "配图": plots, "表格": tables, "主张回查": {"状态": status, "结果": checks},
        "个人偏好": profile(lib.root, scopes_for(query, task, plots), query=query,
                            project=project, disabled=disabled),
        "提示": "正文候选页仅供定位。冲突或受限的主张不能作为结果依据。未命中时查同篇原页，不借用其他论文补证。",
    }
