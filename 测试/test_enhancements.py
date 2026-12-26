"""V4 feature gates. All mutation uses disposable libraries and private fixtures."""

from contextlib import closing
from pathlib import Path
import json
import sys
import unittest
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "zh-journal-style/scripts"))
from collection import Collection
from figures import figures
from preferences import profile, update_profile, propose
from readings import trail
from writing_query import table_search
from chart_registry import registrations
from releases import sync, switch
from test_readings import library
from 扩建检查 import IsolatedLibrary
import supplement as s


class Context(IsolatedLibrary):
    def save(self, body="布局规则", **kw):
        f = self.root / "one.json"
        f.write_text(json.dumps({"范围": "图", "内容": body, **kw}), "utf8")
        return update_profile(self.root, f)["本地偏好"][-1]["编号"]

    def resolve(self, q="框架图", project=None, disabled=()):
        return profile(self.root, {"图"}, query=q, project=project, disabled=disabled)

    def test_preview_is_read_only(self):
        f = self.root / "draft.json"
        f.write_text('{"范围":"图","内容":"细节放图注。"}', "utf8")
        self.assertIn("未写入", propose(f)["状态"])
        self.assertFalse((self.root / "个人设置").exists())

    def test_single_use_override(self):
        self.assertNotIn("D-3", [x["编号"] for x in self.resolve("只改标签")["默认偏好"]])
        self.assertIn("D-3", [x["编号"] for x in self.resolve()["默认偏好"]])

    def test_direct_request_beats_matching_saved_and_default(self):
        self.save("输入用图标", 替代默认="D-3")
        self.save("每个节点用图标", 主题="节点", 条件词=["框架图"])
        for phrase in ["这次不要加图标", "不使用图标", "只改标签"]:
            got = self.resolve("画框架图，" + phrase)
            self.assertFalse(got["本地偏好"])
            self.assertNotIn("D-3", [r["编号"] for r in got["默认偏好"]])
        self.assertEqual(len(self.resolve()["本地偏好"]), 2)
        f = self.root / "experiment.json"
        f.write_text('{"范围":"实验","内容":"正文只报主趋势","替代默认":"D-5"}', "utf8")
        update_profile(self.root, f)
        got = profile(self.root, {"实验"}, query="实验必须逐项报数")
        self.assertFalse(got["本地偏好"])
        self.assertEqual([r["编号"] for r in got["默认偏好"]], ["D-6"])

    def test_conditional(self):
        self.save(条件词=["语音", "声音"])
        self.assertFalse(self.resolve()["本地偏好"])
        self.assertIn("语音", self.resolve("语音")["本地偏好"][0]["生效依据"])

    def test_exception(self):
        self.save(例外词=["强制"])
        self.assertFalse(self.resolve("强制保留")["本地偏好"])

    def test_scope(self):
        self.save()
        self.assertFalse(profile(self.root, {"实验"}, query="精简")["本地偏好"])

    def test_project_never_leaks(self):
        self.save("只在甲稿显示", 稿件="甲稿")
        for other in [None, "乙稿"]:
            self.assertNotIn("甲稿", json.dumps(self.resolve("甲稿", other), ensure_ascii=False))
        self.assertTrue(self.resolve(project="甲稿")["本地偏好"])

    def test_conflict_and_retirement(self):
        old = self.save("第一种", 主题="图注")
        latest = self.save("第二种", 主题="图注")
        self.assertEqual([r["编号"] for r in self.resolve()["本地偏好"]], [latest])
        update_profile(self.root, retire=latest)
        self.assertEqual([r["编号"] for r in self.resolve()["本地偏好"]], [old])

    def test_default_replacement(self):
        self.save(替代默认="D-3", 条件词=["总览"])
        self.assertNotIn("D-3", [x["编号"] for x in self.resolve("总览")["默认偏好"]])
        self.assertIn("D-3", [x["编号"] for x in self.resolve()["默认偏好"]])
        with self.assertRaises(ValueError):
            self.save(替代默认="D-5")

    def test_no_implicit_record(self):
        self.resolve("以后都用一张很特殊的图")
        self.assertFalse((self.root / "个人设置").exists())

    def test_no_manuscript_payload(self):
        for kw in [dict(原稿="私稿"), dict(例外词="句子"), dict(条件词=[""])]:
            with self.assertRaises(ValueError):
                self.save(**kw)
        self.assertFalse((self.root / "个人设置").exists())

    def test_skip_is_ephemeral(self):
        key = self.save()
        self.assertFalse(self.resolve(disabled=[key])["本地偏好"])
        self.assertTrue(self.resolve()["本地偏好"])

    def test_venue_not_silently_promoted(self):
        self.assertIn("规范提醒", self.resolve("按模板画"))
        self.assertFalse((self.root / "个人设置").exists())


class Release(IsolatedLibrary):
    def setUp(self):
        super().setUp()
        self.paper("信息安全学报/研究型/甲.pdf", b"sample-A")
        self.paper("信息安全学报/综述/乙.pdf", b"sample-B")
        sync(self.root)
        with closing(Collection(self.root)) as lib:
            doc = next(iter(s.docs_for(lib).values()))
        self.subject = doc["id"]
        self.input = self.root / "approval.json"
        self.entry = {
            "论文编号": doc["id"],
            "文献SHA256": doc["sha256"],
            "类型": "图",
            "编号": 1,
            "题名": "对照图",
            "起页": 1,
            "题页": 1,
            "版位": "左栏",
            "主图形": "框架与流程",
            "已确认": True,
        }
        self.input.write_text(json.dumps([self.entry, dict(self.entry, 类型="表", 题名="指标")]), "utf8")
        with closing(Collection(self.root)) as lib:
            self.batch = s.build(lib, text_only=True, approved=self.input)["批次"]
            self.assertFalse(s.active(lib)[0])
            s.switch(lib, self.batch)

    def test_registration_and_retirement(self):
        with closing(Collection(self.root)) as lib:
            self.assertEqual(figures(lib, paper=self.subject, number=1)["匹配图数"], 1)
            self.assertEqual(table_search(lib, "", self.subject, number=1)["结果"][0]["题名"], "指标")
            s.switch(lib, None)
            self.assertEqual(figures(lib, paper=self.subject)["匹配图数"], 0)
            s.switch(lib, self.batch)
            self.assertEqual(figures(lib, paper=self.subject)["匹配图数"], 1)

    def test_review_duplicate_bad_page_and_unconfirmed(self):
        with closing(Collection(self.root)) as lib:
            excluded = next(d for d in lib.documents() if d["id"] != self.subject)
            for items in [
                [self.entry, self.entry],
                [dict(self.entry, 题页=200)],
                [dict(self.entry, 已确认=False)],
                [dict(self.entry, 论文编号=excluded["id"], 文献SHA256=excluded["sha256"])],
            ]:
                self.input.write_text(json.dumps(items), "utf-8")
                with self.assertRaises(ValueError):
                    registrations(lib, s.docs_for(lib), self.input)
            with self.assertRaises(ValueError):
                s.switch(lib, "../bad")
            self.assertEqual(s.active(lib)[1], self.batch)

    def test_rollback_by_membership(self):
        with closing(Collection(self.root)) as lib:
            before = lib.version
        switch(self.root, "remove", self.subject)
        with closing(Collection(self.root)) as lib:
            self.assertIsNone(s.active(lib)[0])
            self.assertFalse(figures(lib)["结果"])
            with self.assertRaises(ValueError):
                s.switch(lib, self.batch)
        switch(self.root, "rollback", before)
        with closing(Collection(self.root)) as lib:
            self.assertNotEqual(lib.version, before)
            self.assertTrue(s.active(lib)[0])
            self.assertEqual(figures(lib)["匹配图数"], 1)

    def test_replaced_document(self):
        self.paper("信息安全学报/研究型/甲.pdf", b"sample-C")
        sync(self.root)
        with closing(Collection(self.root)) as lib:
            self.assertFalse(s.active(lib)[0])
            self.assertFalse(figures(lib)["结果"])
            self.assertFalse(registrations(lib, s.docs_for(lib), None))

    def test_failed_pointer_switch(self):
        with closing(Collection(self.root)) as lib:
            with patch("supplement.os.replace", side_effect=OSError("simulated interruption")):
                with self.assertRaises(OSError):
                    s.switch(lib, self.batch)
            self.assertEqual(s.active(lib)[1], self.batch)

    def test_corrupt_manifest_disables_overlay(self):
        with closing(Collection(self.root)) as lib:
            self.assertTrue(s.active(lib)[0])
            (s.batch_path(lib, self.batch) / "manifest.json").write_bytes(b" ")
            self.assertIsNone(s.active(lib)[0])
            self.assertFalse(figures(lib)["结果"])


class ReadingPack(unittest.TestCase):
    def setUp(self):
        self.lib = Collection(library())
        self.addCleanup(self.lib.close)
        self.pack, self.batch = s.active(self.lib)
        if not self.pack or not self.pack["plates"]:
            self.skipTest("仅用于启用图文增强的工作副本")

    def test_claims_check_limits_and_conflict(self):
        self.assertGreaterEqual(len(self.pack["claims"]), 12)
        self.assertEqual(len({r["paper"] for r in self.pack["claims"]}), 8)
        for r in self.pack["claims"]:
            detail = trail(self.lib, r["paper"], claim=r["id"])["主张回查"]["结果"][0]
            self.assertTrue(detail["必须保留的限制"] and detail["关联原文"] and detail["比较位置"])
            self.assertEqual(detail["可用于实刊结果对照"], r["relation"] == "支持")
        bad = trail(self.lib, "Pcd9cd268669926b1", target="图8")["主张回查"]["结果"][0]
        self.assertFalse(bad["可用于实刊结果对照"])
        with self.assertRaises(ValueError):
            trail(self.lib, "R23", claim=bad["编号"])

    def test_writing_question_distinguishes_evidence(self):
        from claim_links import links

        for q, focus in [
            ("消融表里每组结果都要写吗？", "C03"),
            ("实验结果是不是不用全部都说出来？", "C03"),
            ("参数量和计算量更少，能说运行更快吗？", "C04"),
            ("图里的柱高和正文方向相反，还能说反转吗？", "C08"),
            ("架构图文字太多，怎么用图标减字？", "C09"),
            ("语音质量有多个指标，怎样概括？", "C02"),
        ]:
            with self.subTest(q=q):
                first = links(self.lib, question=q)["结果"][0]
                self.assertEqual(first["编号"], focus)
                self.assertTrue(first["必须保留的限制"])
                self.assertEqual(first["可用于实刊结果对照"], focus != "C08")

    def test_missing_and_theoretical(self):
        for p in ("R09", "R11"):
            self.assertIn("实验", trail(self.lib, p)["未定位章节"])
            self.assertFalse(trail(self.lib, p)["主张回查"]["结果"])
        self.assertEqual(trail(self.lib, "R41")["阅读路径"], "理论分析")

    def test_verified_previews(self):
        self.assertEqual(len(self.pack["plates"]), 64)
        stats = s.verify(self.lib, self.batch)
        self.assertEqual((stats["分片"], stats["校正图数"]), (65, 2))
        result = figures(self.lib, paper="Pce881e6b1980a3ce", number=7)["结果"][0]
        self.assertEqual([p["PDF页"] for p in result["预览"]], [11, 12])

    def test_gallery_points_to_each_original_page_and_slice(self):
        from html.parser import HTMLParser
        from urllib.parse import unquote

        class LocalLinks(HTMLParser):
            def __init__(self):
                super().__init__()
                self.cards, self.links, self.images = 0, [], []

            def handle_starttag(self, tag, attrs):
                attrs = dict(attrs)
                if tag == "article":
                    self.cards += 1
                if tag == "a":
                    self.links.append(unquote(attrs["href"]))
                if tag == "img":
                    self.images.append(attrs["src"])

        folder = s.batch_path(self.lib, self.batch)
        html = (folder / "index.html").read_text("utf8")
        parser = LocalLinks()
        parser.feed(html)
        parts = [(p, u) for p in self.pack["plates"] for u in p["parts"]]
        self.assertEqual((parser.cards, len(parser.links), len(parser.images)), (64, 65, 65))
        self.assertIn("图文方向冲突", html)
        for link, img, (p, u) in zip(parser.links, parser.images, parts):
            href, page = link.rsplit("#page=", 1)
            self.assertEqual((folder / href).resolve(), (self.lib.root / p["pdf"]).resolve())
            self.assertEqual(int(page), u["page"])
            self.assertEqual(img, u["path"])
            self.assertTrue((folder / img).is_file())

    def test_real_cross_page_request(self):
        from casebook import related_plots

        result = related_plots(self.lib, "一幅图横跨两页，先查两处原页预览", top=2)
        self.assertTrue(result["结果"])
        self.assertEqual(result["结果"][0]["PDF页"], [11, 12])
        self.assertTrue(all(len(r["PDF页"]) > 1 for r in result["结果"]))

    def test_real_automatic_cross_page_candidates(self):
        from plate_layout import proposed_slices

        item = figures(self.lib, paper="Pce881e6b1980a3ce", number=7)["结果"][0]
        proposed = proposed_slices(item)
        self.assertEqual([r["页"] for r in proposed], [11, 12])
        self.assertTrue(all(s.valid_box(r["归一化边界"]) and "候选" in r["状态"] for r in proposed))
        self.assertEqual(s.active(self.lib)[1], self.batch)

    def test_hybrid_fallback_and_exact_bypass(self):
        from casebook import related_plots

        original_search = self.lib.search

        def offline(q, mode, **kw):
            if mode == "hybrid":
                raise RuntimeError("offline")
            return original_search(q, mode=mode, **kw)

        with patch.object(self.lib, "search", side_effect=offline) as search:
            exact = related_plots(self.lib, "ignored", paper="R23", number=8)
            self.assertEqual(exact["结果"][0]["图号"], 8)
            search.assert_not_called()
            found = related_plots(self.lib, "架构图框内长句太多，怎么用图标减字")
            self.assertIn("关键词", found["匹配说明"])
            self.assertTrue(found["结果"])

    def test_bad_slice_suppresses_whole_image(self):
        item = {"编号": "Pce881e6b1980a3ce", "图号": 7, "PDF页": [11, 12]}
        ref = next(r for r in self.pack["plates"] if r["paper"] == item["编号"] and r["number"] == 7)
        bad = ref["parts"][1]["path"]
        real = s.sha
        with patch(
            "supplement.sha", side_effect=lambda p: "bad" if p.as_posix().endswith(bad) else real(p)
        ):
            s.attach_plates(self.lib, [item])
        self.assertNotIn("预览", item)
        self.assertIn("原页", item["预览状态"])


if __name__ == "__main__":
    unittest.main()
