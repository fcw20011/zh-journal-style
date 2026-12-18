"""Evaluate prespecified writing analogies. Holdout text never goes through build/embedding."""
import csv
from contextlib import closing
from pathlib import Path
import sys
import re

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "zh-journal-style" / "scripts"))
from papers import extract, read_pdf, sentences, compact
from corpus import load_json, save_json, partition, where, sha
from retrieval import Library, NOTE_K, DEPTH


def cases():
    pdfs, out = where(ROOT)
    expected = {d["id"]: d for d in partition(ROOT) if d["split"] == "validation"}
    with (out/"验证问题.psv").open(encoding="utf-8-sig") as f:
        rows = list(csv.reader(f, delimiter="|"))[1:]
    if set(r[0] for r in rows) != set(expected) or len(rows) != len(expected):
        raise ValueError("验证集题号不匹配")
    for key, page, span, cues, q, targets, criterion in rows:
        record = expected[key]
        pages, _ = read_pdf((pdfs / record["file"]).read_bytes())
        blocks = [r for r in extract(pages, journal=True) if r["section"] == "摘要"]
        a, b = map(int, span.split("-"))
        ss = sentences("".join(r["text"] for r in blocks))
        source = compact("".join(ss[a-1:b]))
        if blocks[0]["first"] != int(page) or not (1 <= a <= b <= len(ss)) or not all(compact(c) in source for c in cues.split()):
            raise ValueError(f"请核对 {key} 第{page}页的摘要句位 {span} 及 {cues}")
        yield dict(paper=key, page=int(page), span=span, query=q, targets=targets.split(), criterion=criterion)


def evaluate():
    _, out = where(ROOT)
    tests = list(cases())
    metrics = {}
    data = []
    with closing(Library(ROOT)) as lib:
        check = lib.verify()
        note_count = check["单元合计"] - check["检索单元"]["原文"]
        study = set(lib.meta["papers"])
        for t in tests:
            if t["paper"] in study or not set(t["targets"]) <= study:
                raise ValueError(t["paper"] + " 题目越界")
        for mode, title in (("bm25", "关键词"), ("vector", "两路向量"), ("hybrid", "混合检索")):
            hits = []
            for t in tests:
                result = lib.search(t["query"], kind="笔记", top=3, mode=mode)
                assert all(r["paper"] in study for r in result)
                rank = next((i for i,r in enumerate(result, 1) if r["paper"] in t["targets"]), 0)
                hits.append(rank)
                data.append(dict(**t, mode=mode, rank=rank, results=[
                    {k:r[k] for k in ("paper", "uid", "kind", "first", "loc", "logic", "score", "ranks")} for r in result]))
            metrics[title] = dict(top1=hits.count(1), top3=sum(n>0 for n in hits), count=len(hits))
    report = ["# 七个研究型写作问题的检索复核", "",
              "七篇验证论文各出一题。先按摘要句位核对题目，再用事先写下的自然语言问题检索。"
              f"参考论文取自学习集，每题预列三篇，匹配其中一篇即计为命中。所有方法在同一批 {note_count} 条笔记中查找，每篇优先返回一条。",
              "", "| 检索方式 | 首条命中 | 前三条命中 |", "|---|---:|---:|"]
    for title, m in metrics.items():
        report.append(f"| {title} | {m['top1']}/{m['count']} | {m['top3']}/{m['count']} |")
    report += ["", "## 逐题结果", "", "| 验证来源 | 想解决的写作问题 | 预列来源 | 混合检索前三条 | 首次匹配 |",
               "|---|---|---|---|---|"]
    for r in data:
        if r["mode"] != "hybrid":
            continue
        ids = "、".join(f"[{d['uid']}](写作规则标注.psv)" if "-W" in d["uid"] else
                       f"[{d['uid']}](结构卡/{d['paper']}.md)" for d in r["results"])
        report.append(f"| {r['paper']} 第{r['page']}页 S{r['span']} | {r['query']} | {'、'.join(r['targets'])} | {ids} | {r['rank'] or '未命中'} |")
    report += ["", "## 如何理解这次检查", "",
              "- 学习集的论文哈希、全部入库单元和两组向量均经核对。验证集和排除集都未入库。R26 经体裁复核排除。",
              "- 这是小样本的写作类比检查。题目与参考论文由同一写作助手拟定。完善笔记和检索排序时已看过这七题及结果，因此它们属于回归检查，不能代表新问题上的准确率。",
              "- 命中按论文编号判定，同一论文里的具体段落也可能不合用。结果不能证明改稿更清晰，不能估计整本期刊上的检索效果。",
              f"- 关键词用 FTS5 BM25。向量用内容与写作意图两路，混合检索再加入关键词。各路最多取前 {DEPTH} 名，笔记混合检索按倒数排名融合，常数为 {NOTE_K}。", "",
              "[题目与定位词](验证问题.psv)　·　[三种方法的逐条排名](检索验证.json)"]
    (out/"检索验证.md").write_text("\n".join(report)+"\n", encoding="utf8")
    save_json(out/"检索验证.json", dict(metrics=metrics, questions_sha256=sha(out/"验证问题.psv"),
             split=check["分组"], results=data))
    print(metrics)


if __name__ == "__main__":
    if "--sources" in sys.argv:
        print("已核对验证题来源", [t["paper"] for t in cases()])
    else:
        evaluate()
