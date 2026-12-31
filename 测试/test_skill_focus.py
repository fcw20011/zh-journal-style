"""Realistic author requests, isolated drafts and optional local-library lookups."""

from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "zh-journal-style" / "scripts"
sys.path.insert(0, str(SCRIPTS))

from casebook import concise, examples, plot_query
from claim_check import compare_claims
from evidence import review
from lint import lint_draft
from measurements import measurement_changes
from plot_intent import parse
from preferences import profile
from revision_check import style
from specified_source import resolve
from workflows import guide
from writing_query import route, scopes_for


class RequestScope(unittest.TestCase):
    def test_requested_chapter(self):
        for question, expected in [
            ("摘要先别动，帮我改结论", "结论"),
            ("先不改摘要，只改结论，别照抄摘要里的数字", "结论"),
            ("不要重写引言，只精简摘要", "摘要"),
            ("从实验结果中选证据，仅改写结论", "结论"),
            ("给我拟个标题，别改实验结果", None),
            ("摘要和引言先都不动，只帮我拟个标题", None),
            ("实验和结论都别改，只精简讨论", "讨论"),
            ("实验部分保留原样，只改引言", "引言"),
            ("引言、方法都写过了，只精简结论", "结论"),
            ("不要逐项列出全部实验结果", "实验"),
            ("要不要逐项列出所有结果", "实验"),
            ("结论如何避免重复摘要", "结论"),
        ]:
            with self.subTest(question=question):
                self.assertEqual(route(question)[0], expected)
        self.assertEqual(route("参考摘要，精简结论"), ("结论", ["摘要"]))
        self.assertEqual(route("改写结论", "方法")[0], "方法")

    def test_modules(self):
        for query, expected in [
            ("检查公式称谓和段首编号", {"polishing"}),
            ("拟个标题，别改实验结果", {"polishing"}),
            ("这段话有 AI 味吗", {"polishing"}),
            ("写得太像 AI 了", {"polishing"}),
            ("摘要和引言不动，只改标题", {"polishing"}),
            ("只改正文，不动图表", {"polishing"}),
            ("核对 R23 表 8", {"figure"}),
            ("实刊是怎样组织附录的", {"writing"}),
            ("相关工作怎么写", {"writing"}),
            ("只改标签", {"figure"}),
            ("做个体例快检", {"polishing"}),
            ("摘要不用动，先审稿", {"reviewer"}),
            ("是不是不用说出全部的实验结果", {"experiment"}),
            ("不要逐项列出全部实验结果", {"experiment"}),
        ]:
            with self.subTest(query=query):
                self.assertEqual({t["模块"] for t in guide(query)["任务"]}, expected)

    def test_question_does_not_change_preferences(self):
        with TemporaryDirectory() as d:
            home = Path(d)
            def active(q):
                scopes = scopes_for(q, route(q)[0], any(plot_query(q)))
                return {r["编号"] for r in profile(home, scopes, query=q)["默认偏好"]}
            for q in ("实验不用逐项列出所有结果", "不要逐项列出全部实验结果",
                      "实验结果是否必须逐项报数？", "实验需要逐项报数？", "要不要逐项列出全部结果？"):
                self.assertIn("D-5", active(q), q)
            for q in ("实验必须逐项报数", "请逐项列出所有实验结果", "实验正文保留所有读数", "请逐项报数"):
                self.assertNotIn("D-5", active(q), q)
            for q in ("图里别放图标，只帮我缩标签", "架构图内不要放图标", "只改标签", "只修改图中文字，保持原布局"):
                self.assertNotIn("D-3", active(q), q)
                self.assertIn("D-4", active(q), q)
            self.assertIn("D-3", active("架构图要不要用图标？"))
            self.assertIn("D-5", active("实验段怎样写"))
            self.assertFalse(list(home.iterdir()))

    def test_figure_subject_survives_a_negative_constraint(self):
        for q in ("架构图里不要放图标，只改文字", "架构图字太多，不用图标"):
            intent = parse(q)
            self.assertIn("图标", dict(intent.excluded))
            self.assertNotIn("框架图", dict(intent.excluded))
            self.assertEqual(plot_query(q), ("框架与流程", []))
        self.assertIn("图标", plot_query("架构图字太多，想用图标")[1])
        for q in ("不要删除图标", "架构图可以不用图标吗？"):
            self.assertFalse(parse(q).excluded)

    def test_draft_figure_or_model_number_is_not_a_paper(self):
        for q in ("图 8 中的柱高与正文相反", "模型R23在测试集上", "C24配置对比", "我的表8怎么做"):
            self.assertEqual(resolve(None, q, None), (None, None))
        with self.assertRaises(ValueError):
            resolve(None, "R23 表8", "R20")
        with self.assertRaises(ValueError):
            resolve(None, "R23 图7.2", None)


class Wording(unittest.TestCase):
    def test_polarity_and_conditions(self):
        for a, b, label in [
            ("该算法未满足10 ms的时延要求。", "该算法满足10 ms的时延要求。", "达标判断"),
            ("夜间检出率95%仍未达标。", "夜间检出率95%已达标。", "达标判断"),
            ("检出率并未提升3个百分点。", "检出率提升3个百分点。", "方向"),
            ("在开发集测得平均时延为5 ms。", "在测试集测得平均时延为5 ms。", "组别"),
            ("夜间组准确率为95%，但该组未通过检验。", "夜间组准确率为95%，各组均通过检验。", "例外待复核"),
        ]:
            with self.subTest(a=a):
                finding = compare_claims("\n" + a, b)[0]
                self.assertIn(label, finding["类别"])
                self.assertEqual((finding["改前"]["行"], finding["改后"]["行"]), (2, 1))
        self.assertFalse(compare_claims("准确率未达到95%。", "准确率没有达到95%。"))
        self.assertFalse(compare_claims("平均准确率未达到95%。", "准确率为95%。"))
        self.assertFalse(measurement_changes("时延未超过5 ms", "时延≤5毫秒"))
        self.assertTrue(measurement_changes("5 ms、5 ms、5 s", "5 ms、5 s、5 s"))


class Draft(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def save(self, name, content):
        file = self.root / name
        file.write_text(content, encoding="utf-8-sig")
        return file

    def test_tex(self):
        path = self.save("稿件.tex", r"""\title[短题]{语音检测的\textbf{时延}分析}
\newcommand{\other}{我们亦见式(1)}
\begin{document}
\section[短]{检测\textbf{条件}与代价}
我们发现我们需要复验。Wang 等人~\citep[见]{w}说明了误差。
\begin{verbatim}
我们亦使用固定64。式(8)。
\end{verbatim}
\subsubsection{时延与幅度}
（1）时延控制。见公式~\eqref{cost}。
\input{never-open}
\section*{结论与展望}\label{结论}
条件相同。% 我们
% 仅为注释
\par
仍有代价。
\appendix
\section{成本}
我们亦有记录。
\end{document}""")
        record = lint_draft(path)
        self.assertEqual(record["稿件SHA256"], sha256(path.read_bytes()).hexdigest())
        self.assertEqual(record["自称统计"]["我们"], 2)
        self.assertEqual(record["自称统计"]["亦"], 0)
        self.assertEqual(record["标题与分项"]["章节标题数"], 3)
        self.assertEqual(record["标题与分项"]["论文题名候选"]["行"], 1)
        self.assertEqual(record["公式称谓"]["公式(n)次数"], 1)
        self.assertEqual(record["公式称谓"]["裸式(n)次数"], 0)
        self.assertEqual(record["结论篇幅"]["标题行"], 12)
        self.assertEqual(record["结论篇幅"]["中文字数"], 8)
        self.assertEqual(record["结论篇幅"]["段落数"], 2)
        self.assertEqual(record["未展开"][0]["行"], 11)
        self.assertFalse(record["文内引用核查"]["署名后置句末引用待复核"])
        self.assertEqual(style([path])["样本"][0]["自称次数"]["我们"], 2)

    def test_markdown_text_and_citation_locations(self):
        path = self.save("稿.md", """# 样稿
## 结果
`我们亦说`<!--我们-->
~~~txt
我们亦见式(1)。
~~~
我们再次核对。我们在此复验。
**1）时延与代价**。检测率依次为91%、92%、93%、90%。
| 检测率 | 91% | 92% | 93% | 90% |
结论需要回读。[1,2] Wang 等采用了对照设计[3]。
### 5. 结论
测试成立。

仍需复验。
## 参考文献
[1] Wang et al. 我们亦见式(2)。
""")
        record = lint_draft(path)
        self.assertEqual(record["自称统计"]["我们"], 2)
        self.assertEqual(record["标题与分项"]["含与和及段首标题"][0]["行"], 8)
        self.assertEqual(record["标题与分项"]["论文题名候选"]["标题"], "样稿")
        self.assertEqual(record["命中总数"]["读数密集句"], 1)
        self.assertEqual(record["实验叙述"]["读数密集句"][0]["行"], 8)
        self.assertEqual(record["结论篇幅"]["段落数"], 2)
        self.assertEqual(record["结论篇幅"]["中文字数"], 8)
        self.assertFalse(record["文内引用核查"]["中文句内et_al"])
        for key in ("标点后引用倒置", "连续2篇逗号引用", "署名后置句末引用待复核"):
            self.assertEqual(record["文内引用核查"][key][0]["行"], 10)
        txt = self.save("稿.txt", "1 引言\n附录中还有证明。\n3 结语\n结果稳定。\n\n尚需复验。\n参考文献\n固定64")
        self.assertEqual(lint_draft(txt)["结论篇幅"]["中文字数"], 8)
        self.assertEqual(lint_draft(txt)["命中总数"]["口语参数简称"], 0)

    def test_samples_do_not_hide_total_or_overwrite(self):
        draft = self.save("稿.md", "我们使用固定64。\n" * 14)
        out = self.root / "报告.json"
        command = [sys.executable, "-B", "-X", "utf8", "-S", str(SCRIPTS / "journal.py"),
                   "lint", str(draft), "--out", str(out)]
        first = subprocess.run(command, capture_output=True)
        self.assertEqual(first.returncode, 0, first.stderr)
        original = out.read_bytes()
        report = json.loads(original)
        self.assertEqual(report["命中总数"]["口语参数简称"], 14)
        self.assertEqual(len(report["表述与术语提醒"]["口语参数简称(固定+数字)"]), 10)
        self.assertNotEqual(subprocess.run(command, capture_output=True).returncode, 0)
        self.assertEqual(out.read_bytes(), original)

    def test_explicit_limitation_is_not_a_general_claim(self):
        path = self.save("稿.md", "检出率达到95%，并非所有组均满足要求。\n未做统计显著性检验。")
        self.assertFalse(review(path)["待核项"])


class LocalReferences(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from collection import Collection
        import link_index

        home = Path(os.environ.get("ZH_JOURNAL_HOME") or ROOT)
        if not (home / "写作库数据" / "文献索引.sqlite").is_file():
            raise unittest.SkipTest("需要有同篇关联索引的本地工作库")
        cls.lib = Collection(home)
        cls.addClassCleanup(cls.lib.close)
        index, message = link_index.active(cls.lib)
        if not index or not {"R20", "R23"} <= set(index["papers"]):
            raise unittest.SkipTest("当前版本没有目标示例或关联索引")

    def find(self, q, **kwargs):
        return examples(self.lib, q, mode="bm25", **kwargs)

    def test_pages_and_checked_sources(self):
        row = self.find("R23 表8 的收益与代价")
        meta = row["精确定位"]
        self.assertEqual(meta["起止页"], [14, 14])
        self.assertIn(13, meta["正文候选页"])
        self.assertEqual([r["编号"] for r in row["同章节原文"]], ["R23-089", "R23-092", "R23-093"])
        self.assertEqual(row["表格"]["结果"][0]["表号"], 8)
        small = concise(row)
        claim = small["主张回查"]["结果"][0]
        self.assertEqual(claim["编号"], "C25")
        self.assertTrue(claim["必须保留的限制"])
        self.assertLess(len(str(small)), len(str(row)))
        cross = small["同章节原文"][-1]["段落回读"]["跨页核对"]
        self.assertEqual(len(cross["原页链接"]), 2)
        self.assertIn("表8", cross["页内图表仅供定位"])
        self.assertFalse(self.find("R23 表8", section="引言")["同章节原文"])
        self.assertEqual(self.find("核对 R23-089")["同章节原文"][0]["编号"], "R23-089")

    def test_conflicts_missing_and_unchecked(self):
        for q, kwargs in (("核对 C24", {}), ("正文与表3数字冲突", {"paper": "R20"})):
            c = concise(self.find(q, **kwargs))["主张回查"]["结果"][0]
            self.assertEqual((c["编号"], c["论文编号"], c["关系"]), ("C24", "R20", "冲突"))
            self.assertFalse(c["可用于实刊结果对照"])
        unverified = self.find("R23 图1")
        self.assertEqual(unverified["配图"]["结果"][0]["图号"], 1)
        self.assertFalse(unverified["主张回查"]["结果"])
        self.assertFalse(unverified["同章节原文"])
        for q in ("R23 图999", "R23 表8 和 R20 表3", "R23 C24", "R23 表7 C25"):
            with self.assertRaises(ValueError):
                self.find(q)

    def test_short_report_keeps_scope_and_comparisons(self):
        q = "结论怎么避免照抄摘要？另外，消融实验加了模块更慢又没有提高检出率，如何写？"
        r = self.find(q, top=1)
        copy = json.dumps(r, ensure_ascii=False)
        short = concise(r)
        self.assertEqual(copy, json.dumps(r, ensure_ascii=False))
        self.assertEqual(short["适用章节"], "结论")
        self.assertEqual(set(short["同篇对照"][0]["章节"]), {"摘要", "结论"})
        self.assertTrue(short["分项对读"]["实验对读"][0]["limit"])
        self.assertEqual(short["个人偏好"], r["个人偏好"])


if __name__ == "__main__":
    unittest.main()
