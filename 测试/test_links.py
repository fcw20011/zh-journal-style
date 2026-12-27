"""Edition 5. Live library reads are read-only. Destructive cases use an isolated copy."""
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json
from urllib.parse import unquote
import shutil
import sys
import unittest

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "zh-journal-style/scripts"))
from test_readings import library
from casebook import examples, related_plots
from claim_links import links
from collection import Collection
from link_prose import reading_order
from page_links import LABEL, compact, parents, scan
from papers import Line
from plot_intent import eligible, parse
from query_scope import query_vector, request
from reading_graph import Reader, trace
from writing_query import table_search
import link_index as idx
import supplement as v4
import vectors


class Cache(unittest.TestCase):
    class Encoder:
        def __init__(self):
            self.calls = []

        def query(self, text):
            self.calls.append(text)
            return [len(self.calls)]

    def test_input_model_config_and_owned_value(self):
        a, b = self.Encoder(), self.Encoder()
        with request():
            vec = query_vector(a, "同篇")
            vec.clear()
            self.assertEqual(query_vector(a, "同篇"), [1])
            self.assertEqual(query_vector(b, "同篇"), [1])
            self.assertEqual(query_vector(a, "同篇 "), [2])
            with patch.object(vectors, "PROMPT", "different"):
                self.assertEqual(query_vector(a, "同篇"), [3])
            with patch.object(vectors, "SCHEMA", "different"):
                self.assertEqual(query_vector(a, "同篇"), [4])
            self.assertEqual(query_vector(a, "同篇"), [1])
        with request():
            self.assertEqual(query_vector(a, "同篇"), [5])
        self.assertEqual(query_vector(a, "同篇"), [6])

    def test_nested_scope_exception_and_retry(self):
        a = self.Encoder()
        with request():
            with patch.object(a, "query", side_effect=RuntimeError("offline")), self.assertRaises(RuntimeError):
                query_vector(a, "问题")
            self.assertEqual(query_vector(a, "问题"), [1])
            with self.assertRaises(ValueError), request():
                self.assertEqual(query_vector(a, "问题"), [2])
                raise ValueError()
            self.assertEqual(query_vector(a, "问题"), [1])
        self.assertEqual(query_vector(a, "问题"), [3])


class Layout(unittest.TestCase):
    @staticmethod
    def line(t, y=.2, x=.1, right=.48, h=.015):
        return Line(t, x, right, y, h)

    def test_integer_boundaries(self):
        text = "附图1，图10，图1.2，图2-3，表 3，附表4，图7(a)与图8(b)"
        self.assertEqual([compact(m[0]) for m in LABEL.finditer(text)], ["图10", "表3", "图7", "图8"])

    def test_caption_and_sentence_start_are_distinct(self):
        raw = [self.line("图 6 体系结构", .15), self.line("图 6 和图 7 分别展示两项配置。", .21)]
        t = {"图6": {"last": 1, "caption": "体系结构"}, "图7": {"last": 1}}
        labels = scan([raw], t)
        self.assertEqual([x["role"] for x in labels["图6"]], ["题注", "正文提及"])
        self.assertEqual(labels["图7"][0]["role"], "正文提及")

    def test_split_reference_requires_same_column(self):
        line = self.line
        t = {"表12": {"last": 2}}
        a = scan([[line("比较结果如表"), line("12 所示。", .22)]], t)["表12"]
        self.assertEqual(len(a), 1)
        self.assertIn("continuation", a[0])
        self.assertNotIn("number_box", a[0])
        self.assertFalse(scan([[line("比较结果如表")], [line("12 所示。")]], t))
        self.assertFalse(scan([[line("比较结果如表"), line("12 所示。", .35)]], t))

    def test_dense_table_cells_do_not_set_the_gutter(self):
        left = [self.line("左栏的正文占据整行", y, .09, .493) for y in (.2, .24)]
        right = [self.line("右栏的正文占据整行", y, .515, .91) for y in (.2, .24)]
        cells = [self.line("17", .5 + i * .02, .20, .37, .01) for i in range(12)]
        order = reading_order(left + right + cells)
        self.assertEqual([c for l, c in order if l in left + right], [1, 1, 2, 2])

    def test_never_join_repeated_text_or_mixed_blocks(self):
        block = dict(section="实验", heading="4 实验", first=3, last=3, text="完整的相同句子和后一小句。")
        unit = dict(section="实验", loc="4 实验", first=3, last=3, text="相同句子", block=1, uid="A")
        with patch("page_links.extract", return_value=[block, block.copy()]):
            self.assertFalse(parents([], [unit], {})[1])
        with patch("page_links.extract", return_value=[block]):
            self.assertFalse(parents([], [unit, dict(unit, uid="B", block=2, text="后一小句")], {})[1])
            self.assertFalse(parents([], [dict(unit, first=1)], {})[1])
            self.assertEqual(parents([], [unit], {})[1], {"A": "0"})


class Intents(unittest.TestCase):
    def test_exclusions_and_unknown_short_names(self):
        for q in ("不要饼图和柱状图，改成折线图", "我不想要柱状图，要折线图"):
            v = parse(q)
            self.assertEqual([k for k, _ in v.requested], ["折线图"])
            self.assertIn("柱状图", dict(v.excluded))
        self.assertEqual(tuple(dict(parse("画个弦图").requested)), ("弦图",))
        self.assertEqual(tuple(dict(parse("有现成的火山图吗，看看标注").requested)), ("火山图",))
        self.assertIn("箱线图", dict(parse("小提琴图，箱线图就别拿来凑了").excluded))

    def test_background_does_not_become_a_requirement(self):
        self.assertEqual(tuple(dict(parse("已经有箱线图，想找热力图").requested)), ("热力图",))
        self.assertFalse(parse("已有总图，想找局部结构").requested)
        self.assertIn("交互", parse("交互图").focus)

    def test_no_inference_from_advice_or_neighbour(self):
        cue = {"图题": "精度", "读图问题": "用饼图如何", "迁移建议": "可以改成饼图"}
        pie = {"图题": "支出饼图"}
        line = {"图题": "变化曲线"}
        self.assertEqual(eligible([cue, pie, line], parse("画饼图")), [pie])
        self.assertFalse(eligible([pie, line], parse("同幅饼图和折线图")))
        self.assertEqual(eligible([pie, line], parse("饼图或折线图")), [pie, line])
        self.assertFalse(eligible([line], parse("系统组成，别推荐曲线图")))


class LiveIndex(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = library()
        if not root:
            raise unittest.SkipTest("需本地工作库")
        cls.lib = Collection(root)
        cls.addClassCleanup(cls.lib.close)
        cls.index, cls.key = idx.active(cls.lib)
        if not cls.index:
            if (idx.home(cls.lib) / "current").is_file():
                raise AssertionError(cls.key)
            raise unittest.SkipTest("关联索引未在此工作库启用")
        cls.docs = v4.docs_for(cls.lib)

    @contextmanager
    def isolated(self, full=False):
        source = idx.directory(self.lib, self.key)
        with TemporaryDirectory() as name:
            base = Path(name)
            if full:
                shutil.copytree(source, base / self.key)
            else:
                (base / self.key).mkdir()
                shutil.copyfile(source / "manifest.json", base / self.key / "manifest.json")
            (base / "current").write_text(self.key, "ascii")
            with patch.object(idx, "home", return_value=base):
                yield base

    def test_verified_catalog_excludes_other_genres(self):
        report = idx.verify(self.lib, self.key)
        self.assertEqual(report["论文"], len(self.docs))
        self.assertEqual(set(self.index["papers"]), set(self.docs))
        self.assertEqual(report["精读图表"], report["精读提及页与父段吻合"])
        self.assertEqual(report["原关联未含编号"], report["补回提及与父段"])
        self.assertEqual(report["新增核对表"], report["新表提及页与父段吻合"])
        self.assertEqual(sum(report["关系"].values()), report["主张与图表关系"])
        self.assertLessEqual(report["已定位父段"], report["原文片段"])
        self.assertGreaterEqual(report["异页精读"], 21)

    def test_verified_location_per_selected_figure_and_table(self):
        for p, doc in self.docs.items():
            g, _ = idx.graph(self.lib, self.index, self.key, doc)
            for name, t in g["targets"].items():
                if "note" not in t:
                    continue
                candidates = [a for a in t["anchors"] if a["page"] == t["mention"] and
                              a["role"] == "正文提及" and "parent" in a and "number_box" in a]
                self.assertTrue(candidates, (p, name))
                for a in candidates:
                    self.assertIn(compact(a["line"]), compact(g["parents"][a["parent"]]["text"]))
                    self.assertTrue(v4.valid_box(a["number_box"]))
                    self.assertEqual(compact(LABEL.match(a["line"], a["offset"])[0]), name)

    def test_trace_both_directions_and_conflicts(self):
        result = trace(self.lib, "R23", claim="C25")
        self.assertEqual(result["起止页"], [14, 14])
        self.assertIn(13, result["正文候选页"])
        self.assertTrue(result["主张回查"][0]["可用于实刊结果对照"])
        reverse = trace(self.lib, "R23", uid="R23-089")
        self.assertIn("C25", {r["编号"] for r in reverse["主张回查"]})
        self.assertIn("段落", reverse["段落回读"])
        for p, c in (("R20", "C24"), ("Pcd9cd268669926b1", "C08"), ("R07", "C22"), ("R20", "C23")):
            row = trace(self.lib, p, claim=c)["主张回查"][0]
            self.assertFalse(row["可用于实刊结果对照"])
            self.assertIn(row["关系"], ("冲突", "限制"))
        for args in (dict(claim="C24"), dict(uid="R01-076"), dict(target="图7.2"),
                     dict(target="表999"), dict(target="表8", claim="C25")):
            with self.assertRaises((ValueError, KeyError)):
                trace(self.lib, "R23", **args)

    def test_specific_comparisons(self):
        for q, expected in (("提高了准确率，却拖慢了推理时间", "C25"),
                            ("整体更好但部分分组出现退化", "C26"),
                            ("消融替换组件怎么概括", "C27"),
                            ("参数量低能说推理更快吗", "C04"),
                            ("表文小数点有冲突", "C24")):
            self.assertEqual(links(self.lib, question=q)["结果"][0]["编号"], expected)
        for p, n in (("R01", 3), ("R07", 3), ("R23", 8)):
            r, = table_search(self.lib, "无关词", paper=p, number=n)["结果"]
            self.assertEqual((r["论文编号"], r["表号"]), (p, n))
            self.assertNotEqual(r["表页"], r["正文提及页"])
            self.assertIn("解释段候选", r["原文回读"])

    def test_intent_missing_exclusions_and_page_scope(self):
        for q in ("甘特图", "别用柱子，我要饼图", "横纵轴是两项指标的散点图，每个点代表一个样本",
                  "只能是跨页的雷达图", "对应的弦图，排除折线"):
            self.assertFalse(related_plots(self.lib, q)["结果"], q)
        for q in ("系统架构示意，别推荐曲线图，也不要流程图", "想找步骤图，不要曲线图"):
            rows = related_plots(self.lib, q)["结果"]
            self.assertTrue(rows, q)
            self.assertTrue(all("折线" not in r["主图形"] for r in rows))
        spans = related_plots(self.lib, "跨页图")["结果"]
        self.assertTrue(spans and all(len(r["PDF页"]) > 1 for r in spans))

    def test_multimodal_exclusion_and_continuation(self):
        rows = related_plots(self.lib, "对比语谱图，别给我波形")["结果"]
        self.assertTrue(rows)
        self.assertNotIn(("R23", 1), {(r["编号"], r["图号"]) for r in rows})
        self.assertIn(("R23", 8), {(r["编号"], r["图号"]) for r in rows})
        rows = related_plots(self.lib, "接到下一页的图，题名怎么排")["结果"]
        self.assertTrue(rows and all(len(x["PDF页"]) > 1 for x in rows))
        self.assertTrue(all(len(x["PDF页"]) == 1 for x in related_plots(self.lib, "不要跨页图")["结果"]))

    def test_explicit_visual_condition_beats_general_similarity(self):
        rows = related_plots(self.lib, "训练和推理放在一起，怎样用虚实线型区分")["结果"]
        self.assertTrue(rows)
        self.assertRegex(rows[0].get("观察", ""), "实线|虚线")
        rows = related_plots(self.lib, "有同时显示中位数和离群点的箱线图吗")["结果"]
        self.assertTrue(rows and all("中位线" in h.get("图面复核", "") for h in rows))
        rows = related_plots(self.lib, "平面图怎样标距离，不用实拍照")["结果"]
        self.assertTrue(rows and all("照片" not in h.get("观察", "") for h in rows))
        rows = related_plots(self.lib, "误差棒的图")["结果"]
        self.assertTrue(rows and all("证据边界" in h for h in rows))

    def test_same_comparison_does_not_borrow_an_unrelated_note(self):
        for q, expected in [("准确率更好但推理变慢", "C25"), ("总分高，个别类漏检却更多", "C26")]:
            result = examples(self.lib, q, section="实验", mode="bm25")
            note, check = result["写作笔记"][0], result["主张回查"]["结果"][0]
            self.assertEqual(note["同篇核对"]["编号"], expected)
            self.assertEqual(note["编号"].split("-")[0], check["论文编号"])
            self.assertIn(result["同章节原文"][0]["编号"], {s["编号"] for s in check["关联原文"]})
        self.assertFalse(links(self.lib, "R07", claim="C22")["结果"][0]["可用于实刊结果对照"])

    def test_unchanged_input_reuse_and_pointer_rollback(self):
        with self.isolated(full=True) as home:
            with patch.object(idx, "read_pdf", side_effect=AssertionError("unchanged")):
                r = idx.build(self.lib)
            self.assertEqual(r["复用论文"], len(self.docs))
            self.assertEqual(r["批次"], self.key)
            with patch.object(idx.os, "replace", side_effect=OSError("simulated interruption")):
                with self.assertRaises(OSError):
                    idx.switch(self.lib, self.key)
            self.assertEqual(idx.active(self.lib)[1], self.key)
            self.assertFalse(list(home.glob(".next-*")))
            with self.assertRaises(ValueError):
                idx.switch(self.lib, "../bad")
            idx.switch(self.lib, None)
            self.assertIsNone(idx.active(self.lib)[0])
            self.assertEqual(links(self.lib, "R23", claim="C01")["结果"][0]["编号"], "C01")
            with self.assertRaises(ValueError):
                links(self.lib, "R23", claim="C25")
            self.assertTrue((home / self.key).is_dir())
            self.assertTrue(idx.switch(self.lib, self.key)["启用"])

    def test_invalid_dependency_or_pdf_is_not_used(self):
        with patch.object(v4, "active", return_value=(None, "stale")):
            self.assertIsNone(idx.active(self.lib)[0])
        with patch.object(idx, "RECIPE", -42):
            self.assertIsNone(idx.active(self.lib)[0])
        with patch.object(v4, "original", side_effect=ValueError("changed original")):
            with self.assertRaises(ValueError):
                trace(self.lib, "R23", target="图7")
            with self.assertRaises(ValueError):
                links(self.lib, "R23", claim="C25")
        with self.assertRaises(ValueError):
            Reader(self.lib).get("not-a-study-paper")

    def test_corruption_never_yields_fresh_evidence(self):
        with self.isolated() as base:
            dest = base / self.key
            (dest / (self.index["papers"]["R23"]["digest"] + ".json")).write_bytes(b"{}")
            with self.assertRaises(ValueError):
                trace(self.lib, "R23", target="表8")
            with self.assertRaises(ValueError):
                links(self.lib, "R23", claim="C25")
            (dest / "manifest.json").write_bytes(b"{}")
            self.assertIsNone(idx.active(self.lib)[0])
            old = related_plots(self.lib, "", paper="R23", number=7)["结果"][0]
            self.assertIn("图题", old)
            self.assertNotIn("原文回读", old)

    def test_gallery_matches_bound_content(self):
        folder = idx.directory(self.lib, self.key)
        html = (folder / "index.html").read_text("utf-8")
        data = json.loads(html.split('<script id="data" type="application/json">')[1].split("</script>", 1)[0])
        rows = data["records"]
        self.assertEqual(len(rows), self.index["counts"]["图目"] + self.index["counts"]["表目"])
        self.assertEqual(len(set((r["id"], r["name"]) for r in rows)), len(rows))
        self.assertEqual(set(data["evidence"]), {k for r in rows for k in r["checks"]})
        self.assertNotIn(str(self.lib.root), html)
        for r in rows:
            doc = self.docs[r["id"]]
            self.assertEqual((folder / unquote(r["pdf"])).resolve(), (self.lib.root / doc["path"]).resolve())
            self.assertTrue(all(1 <= p <= doc["pages"] for p in r["pages"] + r["body"]))
            for image in r["images"]:
                path = (folder / unquote(image)).resolve()
                self.assertTrue(path.is_relative_to(v4.home(self.lib).resolve()) and path.is_file())

    def test_gallery_metadata_is_text(self):
        from link_gallery import _url, render
        for invalid in ["../outside", "C:/bad.pdf", "/bad.pdf", "https://bad.org/x"]:
            with self.assertRaises(ValueError):
                _url(invalid)
        rows = [dict(images=[], checks=[], note=None, id="R01", name="图3",
                     title="</script><script>window.open()</script>")]
        html = render(rows, []).decode("utf8")
        self.assertNotIn("<script>window.open()", html)

    def test_bm25_works_without_the_encoder(self):
        with patch.object(self.lib.vectors.encoder, "query", side_effect=AssertionError("unneeded")):
            self.assertTrue(examples(self.lib, "实验结论怎么写", mode="bm25")["任务"])
            self.assertTrue(related_plots(self.lib, "", paper="R23", number=7)["结果"])


if __name__ == "__main__":
    unittest.main()
