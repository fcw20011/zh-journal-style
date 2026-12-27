"""Offline behavior tests for journal.py v6. Only synthetic inputs and temporary output."""

import io
import json
from argparse import Namespace
from contextlib import redirect_stdout
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "zh-journal-style/scripts"))
from workflows import guide, V6
from argument_map import analyze
from audit_common import digest, load_json
from author_review import collect_reviews, response
from delivery import preflight
from evidence import review
from figure_audit import inspect_figure
import journal
from reference_audit import fetch, verify
from results_audit import audit
from revision_check import recheck

BASE = Path(__file__).resolve().parents[1]
EX = BASE / "测试/第6版样例"
SCRIPTS = BASE / "zh-journal-style/scripts"
DRAFT = EX / "示例稿.md"
AFTER = EX / "修订稿.md"
CSV = EX / "记录.csv"
PLAN = EX / "统计.json"
MAP = EX / "论证.json"


def entries(data):
    return {r["检查"] for r in data["待核项"]}


def pdf_bytes():
    text = b"BT /F1 12 Tf 20 50 Td (Label) Tj ET\n"
    parts = [
        b"<</Type /Catalog /Pages 2 0 R>>",
        b"<</Type /Pages /Kids [3 0 R] /Count 1>>",
        b"<</Type /Page /Parent 2 0 R /MediaBox [0 0 200 100] /Resources <</Font <</F1 4 0 R>>>> /Contents 5 0 R>>",
        b"<</Type /Font /Subtype /Type1 /BaseFont /Helvetica>>",
        b"<</Length " + str(len(text)).encode() + b">>\nstream\n" + text + b"endstream",
    ]
    buf = b"%PDF-1.4\n"
    offsets = []
    for i, body in enumerate(parts, 1):
        offsets.append(len(buf))
        buf += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
    start = len(buf)
    buf += b"xref\n0 6\n0000000000 65535 f \n"
    for pos in offsets:
        buf += f"{pos:010d} 00000 n \n".encode()
    return buf + b"trailer\n<</Root 1 0 R /Size 6>>\nstartxref\n" + str(start).encode() + b"\n%%EOF\n"


class Fixture(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="journal-test-")
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def save(self, name, data):
        p = self.dir / name
        if isinstance(data, bytes):
            p.write_bytes(data)
        else:
            p.write_text(
                data if isinstance(data, str) else json.dumps(data, ensure_ascii=False), encoding="utf8"
            )
        return p

    def svg(self, path, **kw):
        options = dict(
            root=self.dir,
            figure=path,
            width_mm=83,
            min_pt=8,
            kind="示意图",
            like=None,
            label_length=12,
            journal="信息安全学报",
        )
        return inspect_figure(Namespace(**{**options, **kw}))

    def runner(self, *args):
        return subprocess.run(
            [sys.executable, "-B", "-X", "utf8", SCRIPTS / "journal.py", "--root", self.dir, *args],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            cwd=self.dir,
        )


class Routes(Fixture):
    def test_modules_and_templates(self):
        data = guide("改实验结果段的数字取舍", expand=True, check=True)
        self.assertEqual({r["模块"] for r in data["任务"]}, {"experiment"})
        self.assertIn("modules/experiment/guide.md", data["内容"])
        self.assertNotIn("modules/figure/guide.md", data["内容"])
        self.assertEqual(data["试排栏宽mm"], [83, 174])
        other = guide("核对 DOI", journal="其他刊")
        self.assertFalse(other["试排栏宽mm"])
        self.assertFalse(any(x.startswith("journals/") for x in other["先读"]))
        self.assertEqual(len(data["可选模块"]), 8)
        manual = guide("实验", modules=["citation", "citation", "writing"])
        self.assertEqual([r["模块"] for r in manual["任务"]], ["citation", "writing"])
        with self.assertRaises(ValueError):
            guide(modules=["../../bad"])

    def test_real_queries(self):
        probes = [
            ("先不管综述，是不是不用说出全部的实验结果", {"experiment"}),
            ("先别润色只查数据", {"statistics"}),
            ("图像内文字太多，怎么用图标", {"figure"}),
            ("核对架构图字号、误差线和样本量，别改正文", {"figure", "statistics"}),
            ("组织全文，检查引文", {"writing", "citation"}),
            ("精简标题，统一符号", {"polishing"}),
            ("只审稿，不做实验", {"reviewer"}),
            ("逐条回复外审意见，复查 Word", {"reviewer", "revision"}),
            ("区分帧级、会话级样本数", {"statistics"}),
            ("识别正确率的均值", {"statistics"}),
            ("先不审稿，不改文献", set()),
        ]
        for q, want in probes:
            with self.subTest(q=q):
                self.assertEqual({r["模块"] for r in guide(q)["任务"]}, want)

    def test_real_cli_route_and_no_overwrite(self):
        out = self.dir / "report.json"
        first = self.runner("guide", "--check", "--out", out)
        self.assertEqual(first.returncode, 0, first.stderr)
        sha = digest(out)
        second = self.runner("guide", "--out", out)
        self.assertEqual(second.returncode, 2)
        self.assertEqual(digest(out), sha)
        self.assertNotIn("Traceback", second.stderr)
        self.assertFalse((self.dir / "写作库数据").exists())

    def test_ordinary_python_without_site_packages(self):
        cmd = [sys.executable, "-S", "-B", "-X", "utf8", SCRIPTS / "journal.py", "--root", self.dir]
        for case in [["lint", DRAFT], ["stats", CSV, "--plan", PLAN, "--draft", DRAFT]]:
            r = subprocess.run(
                cmd + case, capture_output=True, encoding="utf8", errors="replace", cwd=self.dir
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue(json.loads(r.stdout))

    def test_skill_links(self):
        skill = SCRIPTS.parent
        for doc in skill.rglob("*.md"):
            for link in re.findall(r"\]\(([^)\n]+)\)", doc.read_text("utf-8-sig")):
                if link.startswith(("https:", "http:", "#")):
                    continue
                target = (doc.parent / link.split("#", 1)[0]).resolve()
                self.assertTrue(target.is_file(), f"{doc.name} {link}")
                self.assertTrue(target.is_relative_to(skill))

    def test_guide_registered_commands(self):
        stream = io.StringIO()
        with patch.object(sys, "argv", ["journal.py", "guide", "--check"]), redirect_stdout(stream):
            journal.main()
        result = json.loads(stream.getvalue())
        commands = set()
        for k in result["可选模块"]:
            commands.update(guide(modules=[k])["任务"][0]["相关命令"])
        self.assertEqual(set(V6) - commands, {"guide"})


class Graphics(Fixture):
    def test_example_pair_and_boundaries(self):
        a = self.svg(EX / "示意.svg")
        b = self.svg(EX / "改图.svg")
        self.assertEqual(a["版面"][0]["最小字号pt"], 7.09)
        self.assertEqual(b["版面"][0]["最小字号pt"], 8.79)
        self.assertEqual(a["版面"][0]["分框估计"][0]["非空白字符数"], 20)
        self.assertTrue({"字号偏小", "框内减字", "标签减字", "文字可能越框"} <= entries(a))
        risk = next(x for x in a["待核项"] if x["检查"] == "文字可能越框")
        self.assertEqual(risk["说明"].count("2.50 mm"), 2)
        self.assertFalse(b["待核项"])

    def test_data_plot_does_not_shorten(self):
        r = self.svg(EX / "示意.svg", kind="数据图", min_pt=None)
        self.assertFalse(entries(r) & {"框内减字", "标签减字", "字号偏小"})
        self.assertFalse(r["版面"][0]["分框估计"])

    def test_svg_inheritance_transform_and_overlap(self):
        path = self.save(
            "nested.svg",
            """<svg xmlns="http://www.w3.org/2000/svg" width="100mm" height="50mm" viewBox="0 0 200 100">
        <g style="font-size:10px;stroke:black" transform="translate(5 10) scale(.5)">
        <text x="10" y="30">声学</text><text x="11" y="30">声学</text>
        <line x1="17" y1="9" x2="17" y2="42"/><text x="400" y="30">越界</text>
        <text x="10" y="5" display="none">隐藏项</text></g></svg>""",
        )
        data = self.svg(path, width_mm=100)
        self.assertEqual(data["版面"][0]["可读标签或词数"], 3)
        self.assertAlmostEqual(data["版面"][0]["最小字号pt"], 7.09, places=2)
        self.assertTrue({"线段穿字", "文字相交", "可能越界"} <= entries(data))

    def test_svg_no_text_and_complex(self):
        scan = self.save(
            "scan.svg",
            '<svg viewBox="0 0 120 50"><image href="https://invalid.example/image.png"/></svg>',
        )
        result = self.svg(scan)
        self.assertIn("无可读文字", entries(result))
        self.assertIn("部分检查", entries(result))
        self.assertIsNone(result["版面"][0]["最小字号pt"])
        with self.assertRaises(ValueError):
            self.svg(scan, width_mm=None)
        with self.assertRaises(ValueError):
            self.svg(scan, width_mm=float("nan"))
        with self.assertRaises(ValueError):
            self.svg(self.save("bad.svg", "<!DOCTYPE svg><svg/>"))
        with self.assertRaises(ValueError):
            self.svg(
                self.save(
                    "deep.svg", '<svg viewBox="0 0 20 20">' + "<g>" * 101 + "</g>" * 101 + "</svg>"
                )
            )

    def test_pdf_sizing(self):
        pdf = self.save("plot.pdf", pdf_bytes())
        data = self.svg(pdf, width_mm=100 * 25.4 / 72)
        self.assertEqual(data["版面"][0]["最小字号pt"], 6)
        self.assertIn("字号偏小", entries(data))
        self.assertEqual(self.svg(pdf, width_mm=None)["版面"][0]["最小字号pt"], 12)
        with self.assertRaises(ValueError):
            self.svg(self.save("broken.pdf", b"hello"))

    def test_like_requires_no_import_or_rebuild(self):
        data = self.svg(EX / "改图.svg", like="水印波形")
        self.assertIn("未接入", data["近似画法"]["说明"])
        self.assertFalse(list(self.dir.iterdir()))


class Statistics(Fixture):
    def plan(self):
        plan = load_json(PLAN)
        plan.pop("核稿")
        plan["指标"][0]["误差"] = "无"
        return plan

    def test_counts_and_pairwise_direction(self):
        data = audit(CSV, PLAN, DRAFT)
        self.assertEqual(data["排除行"], [10])
        self.assertEqual(len(data["核稿"]), 7)
        self.assertFalse(entries(data))
        self.assertEqual(len(data["分组结果"]), 4)
        a, b = data["分组结果"][:2]
        self.assertEqual((a["合计分子"], a["合计分母"], a["值"]), (28, 40, "70.00"))
        self.assertEqual(
            (b["独立单位数"], b["有效条件命中行数"], b["值"], b["SD"]), (3, 4, "14.00", "6.24")
        )
        c, d = data["对照结果"]
        self.assertEqual(
            (c["差值"], c["单位"], c["区间下限"], c["区间上限"]), ("5.00", "百分点", "0.00", "10.00")
        )
        self.assertEqual(c["无变化的单位"], ["S2", "S3"])
        self.assertEqual(c["逐对明细"][0]["基线行"], [2, 3])
        self.assertEqual((d["差值"], d["配对差SD"]), ("2.00", "0.00"))
        repeat = audit(CSV, PLAN, DRAFT)
        self.assertEqual(repeat["对照结果"], data["对照结果"])

    def test_unfavorable_session_and_weighting(self):
        sheet = self.save("adverse.csv", CSV.read_text("utf8").replace("乙,S2,是,5", "乙,S2,是,4"))
        opts = self.plan()
        test = audit(sheet, self.save("plan.json", opts))
        a = test["对照结果"][0]
        self.assertEqual(a["与整体反向的单位"], ["S2"])
        self.assertEqual(a["差值"], "2.50")
        self.assertEqual(a["逐对明细"][1]["差值"], "-10.00")
        opts["指标"][0]["汇总"] = "单位等权"
        weighted = audit(sheet, self.save("plan.json", opts))
        self.assertEqual(weighted["对照结果"][0]["差值"], "0.00")
        self.assertNotEqual(weighted["分组结果"][0]["值"], "70.00")

    def test_count_and_critical_terms(self):
        opts = self.plan()
        cases = [
            ("提高 5.00 个百分点", True),
            ("提高 5.00%", False),
            ("下降 5.00 个百分点", False),
            ("提高 15.00 个百分点", False),
            ("平均增加 5.00 个百分点", True),
            ("三个会话均提高 5.00 个百分点", False),
            ("提高 5.0 个百分点", False),
            ("差值为 +5.00 个百分点", True),
        ]
        for sentence, expected in cases:
            opts["核稿"] = [{"对照": "D1", "字段": "差值", "行": 1, "原句": sentence}]
            data = audit(CSV, self.save("spec.json", opts), self.save("claim.md", sentence))
            self.assertEqual(data["核稿"][0]["匹配"], expected, sentence)

    def test_n_and_error_in_same_caption(self):
        for sentence, ok in [
            ("平均时延（n=3，误差线为SD）", True),
            ("平均时延（n=4，误差线为SD）", False),
            ("平均时延（n=3，误差线为SE）", False),
        ]:
            opts = self.plan()
            opts["核稿"] = [
                {
                    "行": 1,
                    "原句": sentence,
                    "字段": "独立单位数",
                    "指标": "时延",
                    "分组": {"配置": "甲"},
                }
            ]
            r = audit(CSV, self.save("spec.json", opts), self.save("draft.md", sentence))
            self.assertEqual(r["核稿"][0]["匹配"], ok, sentence)

    def test_zero_denominator_stops_only_affected_estimate(self):
        for wrong in ("0,0", "11,10", "1.5,10", ",10", "-1,10"):
            sheet = self.save("bad.csv", CSV.read_text("utf8").replace("7,10,8", wrong + ",8"))
            r = audit(sheet, self.save("plan.json", self.plan()))
            self.assertNotIn("值", r["分组结果"][0])
            self.assertIn("L2", r["待核项"][0]["说明"])
            self.assertTrue({"无效数据", "对照缺失"} <= entries(r))
            self.assertEqual([x["编号"] for x in r["对照结果"]], ["D2"])

    def test_invalid_plans(self):
        obj = self.plan()
        for wrong in [
            {"独立单位列": "配置"},
            {"有效条件": {"有误": "是"}},
            {"有效条件": {"有效": "否呀"}},
            {"分组列": [" 配置"]},
            {"指标": [dict(obj["指标"][0], 误差="SD")]},
            {"指标": [dict(obj["指标"][1], 小数位=True)]},
            {"指标": [obj["指标"][0]] * 2},
            {"指标": [dict(obj["指标"][0], 分子列="分母列")]},
            {"对照": [dict(obj["对照"][0], 配对="true")]},
        ]:
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                audit(CSV, self.save("plan.json", {**obj, **wrong}))
        with self.assertRaises(ValueError):
            audit(CSV, PLAN)
        with self.assertRaises(ValueError):
            audit(self.save("bad.csv", "配置,配置\n1,2"), PLAN)
        for bad in ['{"主张":1,"主张":2}', '{"a":NaN}']:
            with self.assertRaises(ValueError):
                load_json(self.save("bad.json", bad))

    def test_no_pair_truncation_or_independence_by_default(self):
        p = self.plan()
        changed = self.save("other.csv", CSV.read_text("utf8").replace("乙,S3", "乙,S5"))
        results = audit(changed, self.save("plan.json", p))
        self.assertEqual(entries(results), {"配对不完整"})
        self.assertFalse(results["对照结果"])
        for comparison in p["对照"]:
            comparison["配对"] = False
        self.assertIn("跨组重号", entries(audit(CSV, self.save("plan.json", p))))
        separate = self.save("ind.csv", CSV.read_text("utf8").replace("乙,S", "乙,T"))
        results = audit(separate, self.save("plan.json", p))
        self.assertEqual(len(results["对照结果"]), 2)
        self.assertFalse(entries(results))

    def test_single_unit_and_quantiles(self):
        opts = {
            "分组列": [],
            "独立单位列": "id",
            "指标": [{"编号": "t", "数值列": "t", "单位": "s", "汇总": "均值", "误差": "SE"}],
        }
        r = audit(self.save("one.csv", "id,t\nx,9\nx,11"), self.save("plan.json", opts))
        self.assertIn("单个独立单位", entries(r))
        self.assertNotIn("SE", r["分组结果"][0])
        data = self.save("sample.csv", "id,t\nx,9\nx,11\ny,20\nz,30\n")
        r = audit(data, self.save("plan.json", opts))
        self.assertEqual(r["分组结果"][0]["SE"], "5.77")
        for mode, value in [("P95", "29.00"), ("P99", "29.80"), ("中位数", "20.00")]:
            opts["指标"][0].update({"汇总": mode, "误差": "无"})
            self.assertEqual(audit(data, self.save("plan.json", opts))["分组结果"][0]["值"], value)

    def test_direction_signed_differences(self):
        opts = self.plan()
        comp = opts["对照"][1]
        comp["基线"], comp["方案"] = comp["方案"], comp["基线"]
        for sentence, ok in [
            ("减少 2.00 ms", True),
            ("增加 2.00 ms", False),
            ("差值为 -2.00 ms", True),
            ("缩短 2.00 s", False),
        ]:
            opts["核稿"] = [{"对照": "D2", "字段": "差值", "行": 1, "原句": sentence}]
            data = audit(CSV, self.save("plan.json", opts), self.save("claim.md", sentence))
            self.assertEqual(data["核稿"][0]["匹配"], ok, sentence)


class Argument(Fixture):
    def test_bound_claim_and_stale_rejection(self):
        src = self.save("stat.json", audit(CSV, PLAN, DRAFT))
        data = analyze(DRAFT, (), MAP, src)
        self.assertFalse(entries(data))
        self.assertEqual(len(data["论证"][0]["已绑定差值"]), 2)
        with self.assertRaises(ValueError):
            analyze(AFTER, (), MAP, src)
        self.assertIn("未登记论证", entries(analyze(DRAFT)))

    def test_edited_statistics_cannot_be_rebound(self):
        for attr, new in [("差值", "55.00"), ("差值", None)]:
            stats = audit(CSV, PLAN, DRAFT)
            stats["对照结果"][0][attr] = new
            with self.assertRaises(ValueError):
                analyze(DRAFT, (), MAP, self.save("altered.json", stats))
        stats = audit(CSV, PLAN, DRAFT)
        stats["核稿"][-1]["原句"] = "改填的无关句子"
        with self.assertRaises(ValueError):
            analyze(DRAFT, (), MAP, self.save("wrong.json", stats))

    def test_missing_role_and_self_citation(self):
        cfg = load_json(MAP)
        c = cfg["主张"][0]
        del c["方法"]
        c["证据"] = [c["结论"]]
        data = analyze(DRAFT, (), self.save("slots.json", cfg))
        self.assertTrue({"缺少方法", "证据自指", "缺少复算"} <= entries(data))

    def test_partial_evidence_does_not_match_another_difference(self):
        cfg = load_json(MAP)
        cfg["主张"][0]["结论"]["原句"] = "检出率提高 5.00 个百分点"
        data = analyze(
            DRAFT, (), self.save("slots.json", cfg), self.save("stats.json", audit(CSV, PLAN, DRAFT))
        )
        self.assertEqual(entries(data), {"未绑定差值"})
        self.assertEqual([r["编号"] for r in data["论证"][0]["已绑定差值"]], ["D1"])

    def test_part_and_term(self):
        part = self.save("part.md", "有一处改写为检出比例。")
        cfg = load_json(MAP)
        cfg["主张"][0]["证据"].append({"文件": "part.md", "行": 1, "原句": "检出比例"})
        doc = self.save("map.json", cfg)
        with self.assertRaises(ValueError):
            analyze(DRAFT, (), doc)
        self.assertIn("术语异写", entries(analyze(DRAFT, [part], doc)))
        part.write_text("已修订", encoding="utf8")
        self.assertIn("定位失效", entries(analyze(DRAFT, [part], doc)))

    def test_limit_is_not_an_assertion(self):
        self.assertFalse(any("显著" in r["问题"] for r in review(DRAFT)["待核项"]))
        changed = self.save(
            "draft.md",
            DRAFT.read_text("utf8").replace("未检验统计显著性", "检出率显著提高 5.00 个百分点"),
        )
        self.assertTrue(any("显著" in r["问题"] for r in review(changed)["待核项"]))


class References(Fixture):
    def test_source_comparison_and_intext(self):
        draft = self.save("main.tex", r"参考\cite{demo,noSuchKey}。")
        with patch("reference_audit.build_opener", side_effect=AssertionError("禁止外查")):
            data = verify(EX / "书目.bib", [EX / "元数据甲.json", EX / "元数据乙.json"], draft)
        self.assertEqual(entries(data), {"字段差异", "来源间差异", "缺少条目"})
        self.assertEqual(data["记录"][0]["逐字段"]["页码"]["状态"], "有差异")
        self.assertEqual(data["记录"][0]["逐字段"]["题名"]["状态"], "多源相符")
        self.assertIn("未核", data["记录"][0]["引文支持"])
        self.assertEqual([r["匹配数"] for r in data["文内引用"]], [1, 0])

    def test_single_and_missing_sources(self):
        one = EX / "元数据甲.json"
        self.assertEqual(entries(verify(EX / "书目.bib", [one, one])), {"单来源"})
        self.assertEqual(entries(verify(EX / "书目.bib")), {"没有匹配来源"})
        with self.assertRaises(ValueError):
            verify(EX / "书目.bib", keys=["not-an-entry"])
        with patch("reference_audit.fetch", side_effect=AssertionError("禁止外查")):
            self.assertIn("未联网", entries(verify(EX / "书目.bib", online=["crossref"])))

    def test_supported_external_formats_without_network(self):
        bib = self.save(
            "paper.bib",
            """@article{x,
          title={Testing {A, B}: Measurement},author={Chen, Lan and Wang, Hao},
          year=2025,pages={11--19},journal={J},doi={https://doi.org/10.9999/Example}}""",
        )
        cross = self.save(
            "cross.json",
            {
                "message": {
                    "title": ["Testing A, B: Measurement"],
                    "author": [{"family": "Chen", "given": "Lan"}, {"family": "Wang", "given": "Hao"}],
                    "page": "11–19",
                    "issued": {"date-parts": [[2025, 10]]},
                    "container-title": ["J"],
                    "DOI": "10.9999/example",
                }
            },
        )
        alex = {
            "display_name": "Testing A, B: Measurement",
            "publication_year": 2025,
            "biblio": {"first_page": 11, "last_page": 19},
            "primary_location": {"source": {"display_name": "J"}},
            "authorships": [{"author": {"display_name": n}} for n in ("Lan Chen", "Hao Wang")],
            "doi": "https://doi.org/10.9999/example",
        }
        res = verify(bib, [cross, self.save("alex.json", alex)])
        self.assertFalse(entries(res))
        alex["is_retracted"] = True
        alex["authorships"].reverse()
        res = verify(bib, [cross, self.save("alex.json", alex)])
        self.assertIn("撤回线索", entries(res))
        self.assertEqual(res["记录"][0]["逐字段"]["作者"]["状态"], "有差异")

    def test_no_redirect_bad_doi_or_bad_source(self):
        with patch("reference_audit.build_opener", side_effect=AssertionError("禁止外查")):
            for doi in ("10.9999/../x", "10.9999//x", "https://invalid.example", "10.9999/x?token=1"):
                with self.assertRaises(ValueError):
                    fetch("crossref", doi)
        bad = self.save("bad.json", {"title": "x", "issued": {"date-parts": [1234]}})
        with self.assertRaises(ValueError):
            verify(EX / "书目.bib", [bad])

    def test_http_failure_preserves_unverified(self):
        bib = self.save(
            "check.bib",
            "@article{x,title={X},doi={10.9999/example}}\n@article{y,title={Y},doi={10.9999/z}}",
        )
        with patch(
            "reference_audit.fetch", side_effect=HTTPError("fake", 429, "rate", {}, None)
        ) as pull:
            res = verify(bib, online=["openalex"])
            self.assertEqual(pull.call_count, 1)
            self.assertTrue({"来源不可用", "暂停查询", "没有匹配来源"} <= entries(res))
        with patch("reference_audit.fetch", side_effect=OSError("offline")) as pull:
            verify(bib, online=["openalex"], keys=["y"])
            pull.assert_called_once_with("openalex", "10.9999/z")

    def test_duplicate_keys_and_macros_are_visible(self):
        bib = self.save(
            "macro.bib", '@string{j="J"}\n@article{x,title="A"#"B",journal=j}\n@article{x,title={B}}'
        )
        self.assertTrue({"重复键", "未展开"} <= entries(verify(bib)))
        with self.assertRaises(ValueError):
            verify(self.save("broken.bib", "@article{x,title={bad}"))


class Reviews(Fixture):
    def helper(self, name="甲", parts=(), **extra):
        report = collect_reviews(DRAFT, parts)
        row = {
            "编号": "1",
            "位置": "L11",
            "问题": "应说明独立单位",
            "依据": "每会话记录数不同。",
            "验收条件": "注明 n 所指。",
            **extra,
        }
        return self.save(
            name + ".json", {**report["空白报告"], "审读标识": name, "范围": "图注", "意见": [row]}
        )

    def packed(self):
        a, b = self.helper(), self.helper("乙", 位置="L14", 问题="说明统计边界。")
        return self.save("issues.json", collect_reviews(DRAFT, (), [a, b]))

    def test_freeze_and_disagreement(self):
        pack = collect_reviews(DRAFT, [CSV, MAP])
        self.assertEqual(pack["类型"], "审读清单")
        self.assertEqual(pack["材料SHA256"], collect_reviews(DRAFT, [MAP, CSV])["材料SHA256"])
        self.assertNotEqual(pack["材料SHA256"], collect_reviews(AFTER, [CSV, MAP])["材料SHA256"])
        a = self.helper()
        b = self.helper("乙", 问题="请精简此处。")
        m = collect_reviews(DRAFT, (), [a, b])
        self.assertEqual(m["同位置意见"][0]["意见"], ["甲/1", "乙/1"])
        self.assertEqual(m["待核数"], 2)
        with self.assertRaises(ValueError):
            collect_reviews(AFTER, (), [a])
        with self.assertRaises(ValueError):
            collect_reviews(DRAFT, (), [a, a])
        with self.assertRaises(ValueError):
            collect_reviews(DRAFT, [CSV], [a])
        with self.assertRaises(ValueError):
            collect_reviews(DRAFT, (), [self.helper(位置="L900")])

    def test_attachments_do_not_map_to_main(self):
        report = self.helper(parts=[CSV], 文件=CSV.name, 位置="L7")
        issues = self.save("pack.json", collect_reviews(DRAFT, [CSV], [report]))
        check = recheck(DRAFT, AFTER, issues)
        self.assertEqual(check["原意见复核"][0]["对照"], [])
        self.assertEqual(check["原意见复核"][0]["原位置"], "L7")

    def test_no_automatic_closure(self):
        issues = self.packed()
        result = response(DRAFT, AFTER, issues, EX / "回复.json")
        self.assertEqual(result["仍待复核数"], 2)
        self.assertFalse(result["待核项"])
        self.assertEqual(result["已提供回复数"], 2)
        self.assertIn("未回复", entries(response(DRAFT, AFTER, issues)))
        prior = result["改稿复核"]
        first = prior["待核项"][0]
        first["处理结论"] = "已解决"
        with self.assertRaises(ValueError):
            recheck(AFTER, AFTER, self.save("pending.json", prior))
        first["复核依据"] = "复核图注第 11 行，n 是会话数。"
        closed = recheck(AFTER, AFTER, self.save("closed.json", prior))
        self.assertEqual(len(closed["历史结案"]), 1)
        self.assertEqual(len(closed["待核项"]), 1)

    def test_same_revision_manual_disposition(self):
        issues = self.packed()
        replies = EX / "回复.json"
        ledger = recheck(DRAFT, AFTER, issues)
        for r in ledger["待核项"]:
            r["处理结论"] = "已解决"
            r["复核依据"] = "演练已按图 1 的样本定义与结论第 14 行复核。"
        saved = recheck(AFTER, AFTER, self.save("registration.json", ledger))
        path = self.save("verified.json", saved)
        latest = response(DRAFT, AFTER, issues, replies, path)
        self.assertEqual(latest["仍待复核数"], 0)
        self.assertEqual(len(latest["登记结论"]), 2)
        self.assertFalse(
            entries(
                preflight(
                    AFTER,
                    reports=[self.save("answer.json", latest)],
                    inputs=[DRAFT, issues, replies, path],
                )
            )
        )
        self.assertIn("未回复", entries(response(DRAFT, AFTER, issues, None, path)))
        for field in ("复核依据", "核对版本", "验收条件", "问题"):
            edited = load_json(path)
            edited["历史结案"][0][field] = ""
            with self.assertRaises(ValueError):
                response(DRAFT, AFTER, issues, replies, self.save("unverified.json", edited))
        saved["历史结案"].pop()
        with self.assertRaises(ValueError):
            response(DRAFT, AFTER, issues, replies, self.save("removed.json", saved))

    def test_wrong_version_unknown_duplicate_and_incomplete(self):
        data = load_json(EX / "回复.json")
        issues = self.packed()
        with self.assertRaises(ValueError):
            response(AFTER, DRAFT, issues)
        for bad in [
            {"稿件SHA256": "0" * 64},
            {"回复": [data["回复"][0]] * 2},
            {"回复": [{"编号": "不存在", "处理": "拟补充", "答复": "拟补测。"}]},
        ]:
            with self.assertRaises(ValueError):
                response(DRAFT, AFTER, issues, self.save("bad.json", {**data, **bad}))
        for row in [
            {"行": 10},
            {"处理": "拟补充"},
            {"处理": "未采纳"},
            {"行": 14, "原句": "未检验统计显著性"},
        ]:
            actual = self.save("replies.json", {"回复": [{**data["回复"][0], **row}]})
            result = response(DRAFT, AFTER, issues, actual)
            self.assertTrue({"回复待核", "未回复"} <= entries(result))
        valid = self.save(
            "reason.json",
            {
                "回复": [
                    {
                        "编号": "甲/1",
                        "处理": "未采纳",
                        "答复": "保留当前统计定义。",
                        "依据": "会话内记录相关，无法按独立观测计数。",
                    }
                ]
            },
        )
        self.assertNotIn("回复待核", entries(response(DRAFT, AFTER, issues, valid)))
        blank = self.save("frozen.json", collect_reviews(DRAFT))
        with self.assertRaises(ValueError):
            response(DRAFT, AFTER, blank)
        wrong = self.save("other.json", audit(CSV, PLAN, DRAFT))
        with self.assertRaises(ValueError):
            response(DRAFT, AFTER, wrong)


class Delivery(Fixture):
    def test_support_files_excluded_and_checked(self):
        stat = self.save("stat.json", audit(CSV, PLAN, DRAFT))
        good = preflight(
            DRAFT, [EX / "书目.bib"], [stat], ["图", "参考文献"], [CSV, PLAN], figures=[EX / "改图.svg"]
        )
        self.assertFalse(entries(good))
        self.assertEqual({z["类别"] for z in good["交付件"]}, {"图", "参考文献"})
        self.assertEqual(len(good["仅核对用"]), 2)
        stale = self.save(CSV.name, CSV.read_text("utf8") + "\n")
        broken = preflight(AFTER, [], [stat], ["图", "数据", "回复"], [stale])
        self.assertTrue({"输入已更新", "未提供核查输入", "稿件版本", "缺交付件"} <= entries(broken))
        with self.assertRaises(ValueError):
            preflight(AFTER, [CSV], inputs=[CSV])

    def test_older_figure_cannot_stand_in_for_delivery(self):
        old = EX / "改图.svg"
        current = self.save(old.name, old.read_text("utf8").replace("逐帧嵌入", "逐帧写入"))
        audit = self.save("figure.json", self.svg(old))
        self.assertIn("输入已更新", entries(preflight(DRAFT, figures=[current], reports=[audit])))
        self.assertIn(
            "交付件多版本", entries(preflight(DRAFT, figures=[current], inputs=[old], reports=[audit]))
        )
        self.assertFalse(entries(preflight(DRAFT, figures=[old], reports=[audit])))

    def test_role_not_inferred_from_any_pdf(self):
        fig = self.save("图.pdf", pdf_bytes())
        res = preflight(DRAFT, [fig], require=["正文PDF"])
        self.assertIn("缺交付件", entries(res))
        body = self.save("示例稿.pdf", pdf_bytes())
        reply = self.save("回复信.md", "感谢审阅。")
        result = preflight(DRAFT, [body], require=["正文PDF", "图", "回复"], reply=reply, figures=[fig])
        self.assertFalse(entries(result))
        self.assertEqual(len(result["交付件"]), 3)
        self.assertIn("缺交付件", entries(preflight(DRAFT, require=["图"], figures=[body])))

    def test_broken_artifacts_and_placeholders(self):
        draft = self.save("demo.md", "图?? 还有待填写项。")
        pdf = self.save("demo.pdf", b"wrong file")
        word = self.save("demo.docx", b"not a zip")
        fig = self.save("demo.svg", "<svg/>")
        data = self.save("demo.csv", "field\n")
        res = preflight(draft, [pdf, word, fig, data], require=["正文PDF", "正文Word", "图", "数据"])
        self.assertTrue({"疑似占位", "交付件异常", "缺交付件"} <= entries(res))
        self.assertEqual(sum(z["检查"] == "缺交付件" for z in res["待核项"]), 4)

    def test_native_word_structure(self):
        path = self.dir / "示例稿.docx"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr(
                "word/document.xml",
                """<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
              xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math"><w:body>
              <w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>结果</w:t></w:r></w:p>
              <w:p><w:ins><w:r><w:t>待补</w:t><w:t>数据</w:t></w:r></w:ins></w:p><w:tbl/><m:oMath/>
              </w:body></w:document>""",
            )
        result = preflight(DRAFT, [path], require=["正文Word"])
        self.assertEqual(entries(result), {"修订痕迹", "疑似占位"})
        self.assertEqual([result["交付件"][0][k] for k in ("表", "原生公式", "显式标题")], [1, 1, 1])

    def test_bad_report_and_input_are_not_silently_accepted(self):
        unknown = self.save("input.json", {"待核项": []})
        self.assertIn("报告无效", entries(preflight(DRAFT, reports=[unknown])))
        r = audit(CSV, PLAN, DRAFT)
        r["待核数"] = 3
        self.assertIn("报告无效", entries(preflight(DRAFT, reports=[self.save("bad.json", r)])))
        self.assertIn(
            "报告无效",
            entries(preflight(DRAFT, reports=[self.save("list.json", collect_reviews(DRAFT))])),
        )

    def test_offline_walkthrough(self):
        child = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", EX / "演练.py"],
            cwd=self.dir,
            capture_output=True,
            encoding="utf8",
            errors="replace",
        )
        self.assertEqual(child.returncode, 0, child.stderr)
        res = json.loads(child.stdout)
        self.assertEqual(res["核稿通过"], 7)
        self.assertEqual(res["待人工复核数"], 2)
        self.assertEqual(set(res["交付待核"]), {"仍有未结意见", "缺交付件"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
