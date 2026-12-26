"""Read-only release tests, plus isolated imports and author preference storage."""

import hashlib
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from contextlib import closing

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "zh-journal-style" / "scripts"))
from collection import Collection, filename
from casebook import examples, related_plots, active_cards
from figures import figures
from preferences import profile, update_profile
from readings import SECTIONS, compile_pack, coverage, enrich, pending_notes, published, trail
from releases import sync, switch, edit_rule
from writing_query import route, table_search
from 扩建检查 import IsolatedLibrary


def library():
    choices = [BASE, BASE / "写作库快照" / "v2"]
    if os.environ.get("ZH_JOURNAL_HOME"):
        choices.insert(0, Path(os.environ["ZH_JOURNAL_HOME"]))
    return next((p for p in choices if filename(p).is_file()), None)


class WritingTasks(unittest.TestCase):
    def test_edit_target_not_background(self):
        for q, sec, other in [
            ("结论怎么写才不照抄摘要？", "结论", "摘要"),
            ("摘要已经给了数据，改一下结论", "结论", "摘要"),
            ("摘要如何避免复述结论？", "摘要", "结论"),
            ("摘要里是否要写出每个实验结果？", "摘要", "实验"),
            ("根据实验结果改写结论", "结论", "实验"),
            ("对照摘要重写引言", "引言", "摘要"),
            ("引言太长，怎么引出方法设计？", "引言", "方法"),
        ]:
            with self.subTest(q=q):
                target, comparison = route(q)
                self.assertEqual(target, sec)
                self.assertIn(other, comparison)
        self.assertEqual(route("结论里需要重复摘要吗", "方法")[0], "方法")

    def test_preferences_are_local_and_deliberate(self):
        with TemporaryDirectory() as d:
            home = Path(d)
            a = home / "accept.json"
            self.assertFalse(profile(home)["本地偏好"])
            self.assertFalse((home / "个人设置").exists())
            a.write_text("{}", encoding="utf8")
            with self.assertRaises(ValueError):
                update_profile(home, a)
            self.assertFalse((home / "个人设置").exists())
            a.write_text(json.dumps({"范围": "图", "内容": "总图优先交代输入输出。"}), encoding="utf-8-sig")
            saved = update_profile(home, a)["本地偏好"]
            self.assertEqual(len(saved), 1)
            self.assertEqual(update_profile(home, a)["本地偏好"], saved)
            self.assertFalse(profile(home, {"实验"})["本地偏好"])
            self.assertEqual(profile(home, {"图"})["本地偏好"], saved)
            self.assertFalse(update_profile(home, retire=saved[0]["编号"])["本地偏好"])
            self.assertEqual(update_profile(home, a)["本地偏好"], saved)
            self.assertFalse(filename(home).exists())


class ImportQueue(IsolatedLibrary):
    def test_new_sources_remain_candidates(self):
        p = self.paper("信息安全学报/研究型/待核.pdf", b"new")
        self.paper("信息安全学报/综述/综述.pdf", b"review")
        self.paper("乙刊/研究型/另一篇.pdf", b"other")
        self.assertNotIn("新增论文待核笔记", sync(self.root, dry_run=True))
        report = sync(self.root)
        queue = report["新增论文待核笔记"]
        self.assertEqual(queue["待核篇数"], 1)
        item = queue["论文"][0]
        key = item["论文编号"]
        self.assertEqual(item["文献SHA256"], hashlib.sha256(p.read_bytes()).hexdigest())
        self.assertEqual({r["章节"] for r in item["待核笔记"]}, set(SECTIONS))
        with closing(Collection(self.root)) as lib:
            self.assertEqual(pending_notes(lib), queue)
            self.assertFalse(lib.db.execute("select count(*) from rules").fetchone()[0])
            self.assertFalse(list(published(lib)))
        self.assertFalse(enrich(self.root)["变更"])
        self.assertFalse((self.root / "个人设置").exists())
        switch(self.root, "remove", key)
        with closing(Collection(self.root)) as lib:
            self.assertFalse(pending_notes(lib)["论文"])
        switch(self.root, "restore", key)
        p.write_bytes(b"new revision")
        newer = sync(self.root)["新增论文待核笔记"]["论文"][0]
        self.assertNotEqual(newer["论文编号"], key)
        with closing(Collection(self.root)) as lib:
            self.assertEqual(pending_notes(lib)["论文"], [newer])

    def test_rule_authorization_is_separate(self):
        self.paper("信息安全学报/研究型/示例.pdf", b"paper")
        source = sync(self.root)["新增论文待核笔记"]["论文"][0]["待核笔记"][0]["原文编号"]
        f = self.root / "rule.json"
        f.write_text(
            json.dumps(
                {
                    "原文编号": source,
                    "主题": "条件",
                    "读者问题": "比较条件是什么？",
                    "样本观察": "交代了场景。",
                    "写作建议": "比较前先说条件。",
                }
            ),
            encoding="utf8",
        )
        rule = edit_rule(self.root, "add-rule", f)["规则编号"]
        self.assertFalse(enrich(self.root)["变更"])
        with closing(Collection(self.root)) as lib:
            self.assertEqual(lib.show(rule)["记录"]["source_uid"], source)
            self.assertEqual(pending_notes(lib)["待核篇数"], 1)
            self.assertFalse(profile(self.root)["本地偏好"])


@unittest.skipUnless(library(), "需要本地写作库或第 2 版快照")
class Release(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = Collection(library())
        cls.addClassCleanup(cls.lib.close)
        cls.entries, cls.missing = compile_pack(cls.lib)
        cls.active = list(published(cls.lib))

    def require_all(self):
        if self.missing or len(self.active) != 204:
            self.skipTest("需要已发布完整对读包的 49 篇样本")

    def test_manifest_and_dry_run(self):
        lib = self.lib
        before = filename(lib.root).read_bytes()
        results = enrich(lib.root, dry_run=True)
        self.assertFalse(results["变更"])
        self.assertEqual(before, filename(lib.root).read_bytes())
        self.assertEqual(sum(results["对读单元"].values()), len(self.entries))
        if not self.missing:
            self.assertEqual(
                results["对读单元"], {"结构": 64, "实验案例": 16, "对读": 49, "图解": 52, "表解": 23}
            )
            if self.active:
                self.assertFalse(results["新增笔记"])
        with patch("readings.sha", return_value="stale"):
            if self.entries:
                with self.assertRaises(ValueError):
                    compile_pack(lib)

    def test_all_links_and_group_boundaries(self):
        self.require_all()
        lib = self.lib
        self.assertEqual({r["uid"] for r in self.entries}, {r["uid"] for r in self.active})
        self.assertEqual(coverage(lib)["分类"]["图解"], {"条数": 52, "论文数": 29})
        self.assertEqual(coverage(lib)["分类"]["表解"], {"条数": 23, "论文数": 17})
        sources = {u["uid"]: u for u in lib.excerpts() if u["kind"] == "原文"}
        for r in self.active:
            self.assertEqual((r["journal"], r["paper_type"]), ("信息安全学报", "研究型"))
            for uid in r["source_uids"]:
                self.assertEqual(sources[uid]["paper"], r["paper"])
                if r["kind"] in ("实验案例", "结构"):
                    self.assertEqual(sources[uid]["section"], r["section"])
            if r["source_uids"]:
                self.assertEqual([x["编号"] for x in lib.show(r["uid"])["关联原文"]], r["source_uids"])
        self.assertEqual(figures(lib, cases=True)["匹配图数"], 52)
        self.assertEqual(
            coverage(lib)["图表来源"],
            {"正文提及页已定位": 75, "关联片段含图表号": 63, "片段不含图表号": 4, "仅定位原页": 8},
        )
        spec = figures(lib, paper="R23", number=8)["结果"][0]
        self.assertEqual((spec["PDF页"], spec["正文提及页"], spec["关联原文编号"]), ([13], 12, []))
        self.assertIn("仅定位原页", spec["关联方式"])
        self.assertEqual(len(list(active_cards(lib))), 16)
        self.assertEqual(
            {r["paper"] for r in self.active if r["kind"] == "对读"}, {r["paper"] for r in self.active}
        )
        self.assertFalse(
            any(r.get("package") for r in lib.search("问题到证据", kind="笔记", mode="bm25", top=10))
        )
        self.assertTrue(
            any(r.get("package") for r in lib.search("问题到证据", kind="全部笔记", mode="bm25", top=10))
        )

    def test_new_papers_are_searchable_by_all_five_sections(self):
        self.require_all()
        lib = self.lib
        papers = {r["paper"] for r in self.active if r["kind"] == "实验案例"}
        self.assertEqual(len(papers), 16)
        for paper in papers:
            path = trail(lib, paper)["章节"]
            self.assertEqual(tuple(p["章节"] for p in path), SECTIONS)
            for part in path:
                sec = part["章节"]
                with self.subTest(paper=paper, sec=sec):
                    self.assertTrue(part["原文"])
                    self.assertEqual(part["依据"], "逐段对读")
                    data = examples(lib, "这段怎么修改更好", section=sec, paper=paper, mode="bm25", top=1)
                    note = data["章节案例"][0]
                    self.assertEqual(note["原文章节"], [sec])
                    self.assertEqual(note["对应原文编号"], [x["编号"] for x in part["原文"]])
                    self.assertIn(data["同章节原文"][0]["编号"], note["对应原文编号"])

    def test_legacy_gaps_are_not_fabricated(self):
        self.require_all()
        for key in ["R09", "R11"]:
            part = trail(self.lib, key)["章节"][3]
            self.assertEqual((part["依据"], part["原文"]), ("未定位", []))
        self.assertEqual(trail(self.lib, "R41")["章节"][3]["章节"], "理论分析")

    def test_rules_and_original_locations(self):
        self.require_all()
        data = examples(self.lib, "如何精简结论", paper="R36", mode="bm25")
        n = next(r for r in data["写作笔记"] if r["编号"] == "R36-W03")
        self.assertEqual(n["适用章节"], "结论")
        self.assertNotIn("原文章节", n)
        self.assertIn("实验", n["页内候选原文章节"])
        self.assertFalse(n["同篇同章页内候选编号"])

    def test_compound_question_same_article(self):
        self.require_all()
        data = examples(
            self.lib,
            "语音论文的结论要重复摘要吗？另外，消融实验加了模块更慢且没有提高检测率怎么办？",
            mode="bm25",
            top=1,
        )
        pair = data["同篇对照"][0]
        self.assertEqual(pair["论文编号"], "R23")
        self.assertEqual(pair["章节"]["摘要"]["原文"][0]["编号"], "R23-011")
        self.assertEqual(data["同章节原文"][0]["原文章节"], "结论")
        self.assertFalse(data["实验对读"])
        self.assertEqual(data["分项对读"]["实验对读"][0]["topic"], "消融饱和与开销")
        partial = examples(self.lib, "摘要怎么避免重复结论", paper="Pf6656308bc1dd843", mode="bm25")
        self.assertIn("不能据此", partial["同篇对照"][0]["提示"])

    def test_read_tables_and_conflict(self):
        self.require_all()
        lib = self.lib
        for key, n, pg, ref in [
            ("R23", 7, 12, [12]),
            ("Pce881e6b1980a3ce", 4, 8, [9]),
            ("Pf6656308bc1dd843", 12, 12, [12, 13]),
        ]:
            row = table_search(lib, "", paper=key, number=n)["结果"][0]
            self.assertEqual((row["表页"], row["正文页"]), (pg, ref))
        with patch("writing_query.sha", return_value="wrong"):
            self.assertEqual(table_search(lib, "", paper="R23", number=7)["原件缺失或不符"], ["R23"])
        plot = related_plots(lib, "图8柱高与文字相反，能说反转吗？", top=1)["结果"][0]
        self.assertEqual(plot["图号"], 8)
        self.assertIn("禁止", plot["核对提醒"])
        self.assertEqual(related_plots(lib, "框架图中训练与推理用什么线型", top=1)["结果"][0]["编号"], "R36")


if __name__ == "__main__":
    unittest.main()
