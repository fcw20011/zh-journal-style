"""RAG integration checks. Use the active library or the unchanged v2 snapshot."""

import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

BASE = Path(__file__).resolve().parent
if not (BASE / "zh-journal-style").is_dir():
    BASE = BASE.parent
sys.path.insert(0, str(BASE / "zh-journal-style" / "scripts"))
from casebook import CARDS, active_cards, examples, learn, related_plots
from collection import Collection, filename
from ingest import JOURNAL, RESEARCH
from retrieval import fuse


def library():
    candidates = [BASE, BASE / "写作库快照" / "v2"]
    if os.environ.get("ZH_JOURNAL_HOME"):
        candidates.insert(0, Path(os.environ["ZH_JOURNAL_HOME"]))
    return next((p for p in candidates if filename(p).is_file()), None)


class Ranking(unittest.TestCase):
    def test_ranking_intent(self):
        rows = [
            dict(uid=f"R0{i}", paper=article, kind="规则", file="a.pdf", first=1, last=1, loc="摘要")
            for i, article in enumerate(["A", "A", "B", "C"])
        ]
        ranks = {i: {"BM25": i + 1} for i in range(len(rows))}

        def retrieve(mode):
            return [r["paper"] for r in fuse(ranks, rows.__getitem__, None, "规则", 3, "hybrid", mode)]

        self.assertEqual(retrieve("diverse"), ["A", "B", "C"])
        self.assertEqual(retrieve("relevance"), ["A", "A", "B"])


@unittest.skipUnless(library(), "需要写作库或第 2 版快照")
class Casebook(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = Collection(library())
        cls.addClassCleanup(cls.lib.close)

    def test_active_sources_and_no_review(self):
        docs = {d["id"] for d in self.lib.documents(JOURNAL, RESEARCH)}
        cards = list(active_cards(self.lib))
        expected = {c["paper"] for c in json.loads(CARDS.read_text("utf-8"))} & docs
        self.assertEqual({c["paper"] for c in cards}, expected)
        self.assertEqual(len(cards), len(expected))
        self.assertEqual({i["编号"] for i in learn(self.lib)["论文"]}, docs)
        excluded = {d["id"] for d in self.lib.documents(JOURNAL, "综述")}
        for key in excluded:
            with self.assertRaises(ValueError):
                examples(self.lib, "模型", paper=key, mode="bm25")

    def test_inactive_and_stale(self):
        with patch.object(self.lib, "documents", return_value=[]):
            self.assertEqual(list(active_cards(self.lib)), [])
        with patch("casebook.sha", return_value="wrong"):
            self.assertEqual(list(active_cards(self.lib)), [])
        with patch.object(self.lib, "show", side_effect=KeyError):
            self.assertEqual(list(active_cards(self.lib)), [])

    def test_same_page_context(self):
        paper = "P177fa804b4c56be0"
        if paper not in {d["id"] for d in self.lib.documents(JOURNAL, RESEARCH)}:
            self.skipTest("本库无分组趋势样例")
        hits = examples(self.lib, "样本数量改变时两个数据集的分组趋势", section="实验", mode="bm25")
        record = hits["实验对读"][0]
        self.assertEqual(record["paper"], paper)
        self.assertEqual(
            [e["编号"] for e in record["对应原文"]],
            [paper + suffix for suffix in ("-0053", "-0054", "-0055")],
        )
        self.assertTrue(all(e["原文章节"] == "实验" for e in hits["同章节原文"]))
        self.assertTrue(any(e["同篇同章页内候选编号"] for e in hits["写作笔记"]))
        self.assertIn("表4", learn(self.lib, paper)["论文"][0]["正文图表指引"])

    def test_author_questions(self):
        current = {d["id"] for d in self.lib.documents(JOURNAL, RESEARCH)}
        if not {"P177fa804b4c56be0", "P9d6a09f46bcead50"} <= current:
            self.skipTest("当前库缺少统计口径或分组趋势案例")
        for question, tag in [
            ("实验不用每个结果都写吧", "精简报数"),
            ("语音水印的帧恢复率与语句覆盖率能直接对比吗", "分母"),
            ("白天和夜间两组表现不一致，怎么写？", "分组趋势"),
        ]:
            with self.subTest(question=question):
                response = examples(self.lib, question, mode="bm25")
                self.assertEqual(response["适用章节"], "实验")
                self.assertIn(tag, response["实验对读"][0]["扩展意图"])
        abstract = examples(self.lib, "摘要里需要写出每个实验结果吗", mode="bm25")
        self.assertEqual(abstract["适用章节"], "摘要")
        self.assertFalse(abstract["实验对读"])

    def test_overview_and_detail(self):
        key = "Pf43060ff63f54783"
        if key not in {d["id"] for d in self.lib.documents(JOURNAL, RESEARCH)}:
            self.skipTest("当前库无总图和局部图对照案例")
        for query in ["架构图文字太多", "画的图像内文字太多。没有图标就会显得很乱"]:
            with self.subTest(query=query):
                hit = related_plots(self.lib, query, top=1)["结果"][0]
                self.assertEqual((hit["编号"], hit["图号"], hit["PDF页"]), (key, 1, [4]))
                self.assertIn("观察", hit["特征出处"]["图标"])
                other = hit["同篇对照图"][0]
                self.assertEqual((other["编号"], other["图号"], other["PDF页"]), (key, 2, [5]))
        detail = related_plots(self.lib, "框架图", paper=key, number=2)["结果"][0]
        self.assertEqual(detail["图号"], 2)
        self.assertEqual(detail["同篇对照图"][0]["图号"], 1)

    def test_figure_binding(self):
        query = "架构图的文字太多，如何用图标和箭头表达？"
        plots = related_plots(self.lib, query)
        if self.lib.version == 2 and "Pf43060ff63f54783" in {
            d["id"] for d in self.lib.documents(JOURNAL, RESEARCH)
        }:
            self.assertTrue(plots["结果"])
            self.assertTrue(any("图标" in t for t in plots["结果"][0]["匹配依据"]))
        for plot in plots["结果"]:
            for row in plot["同篇提及该图的候选原文"]:
                self.assertTrue(row["编号"].startswith(plot["编号"] + "-"))
                self.assertIn(
                    "图" + str(plot["图号"]), "".join(self.lib.show(row["编号"])["记录"]["text"].split())
                )
        self.assertEqual(examples(self.lib, query, mode="bm25")["实验对读"], [])


if __name__ == "__main__":
    unittest.main()
