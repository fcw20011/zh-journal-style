"""Run the writing library's local integrity and behaviour checks without external services."""
from pathlib import Path
from urllib.parse import unquote
from collections import Counter
import csv
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "zh-journal-style" / "scripts"))
import papers
from corpus import load_json, where, sha, stats
from retrieval import Library, changes, tokens, measurement_changes

PDFS, OUT = where(ROOT)


class LocalLibrary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = Library(ROOT)
        cls.report = cls.lib.verify()
        cls.docs = {r["id"]: r for r in load_json(OUT/"结构与句序.json")}

    @classmethod
    def tearDownClass(cls):
        cls.lib.close()

    def test_partition_and_index(self):
        self.assertEqual(self.report["分组"], {"study":33,"validation":7,"excluded":19})
        self.assertEqual(self.report["向量库"], {"text":[3074,768],"logic":[3074,768]})
        self.assertEqual(self.report["检索单元"], {"结构":33,"精读":3,"规则":39,"证据":12,"原文":2987})
        heldout = {r["id"] for r in load_json(OUT/"实际分组.json") if r["split"]!="study"}
        self.assertFalse(set(self.docs) & heldout)
        self.assertIn("R26", heldout)
        self.assertEqual(set(self.docs), set(self.lib.meta["papers"]))
        self.assertEqual(self.report["摘要与章节"], stats(list(self.docs.values())))
        self.assertEqual(self.report["摘要与章节"]["sentences"], 296)
        self.assertEqual(self.report["摘要与章节"]["pages"], 507)

    def test_sources(self):
        count = Counter()
        for r in self.lib.units.values():
            doc = self.docs[r["paper"]]
            self.assertTrue(1 <= r["first"] <= r["last"] <= doc["pages"])
            self.assertEqual(doc["file"],r["file"])
            if r["kind"] == "结构":
                self.assertIn("跨章节对读",self.lib.show(r["uid"]))
            self.assertNotIn("程序测试专用", r["text"])
            if r["kind"]=="原文":
                # Inline attributions such as 根据参考文献[10] are legitimate prose.
                self.assertFalse(re.search(r"致谢|通讯作者|基金项目|^参考文献(?:\s|[：:]|$)",r["text"]),r["uid"])
                self.assertFalse(papers.STOP.fullmatch(r["loc"]),r["uid"])
            count[r["paper"]]+=1
        for key, doc in self.docs.items():
            self.assertEqual(count[key],doc["units"])
            self.assertEqual(len(doc["abstract"]),len(doc["note"]["roles"]))
            self.assertTrue((OUT/"结构卡"/(key+".md")).exists())
        self.assertEqual(self.docs["R03"]["abstract_page"],2)
        self.assertIn("偏差现象分析", self.docs["R12"]["outline"][4]["title"])
        self.assertIn("ROP 检测的影响", self.docs["R28"]["outline"][3]["title"])
        self.assertEqual(self.docs["R41"]["outline"][5]["section"],"理论分析")

    def test_search_pilot(self):
        for q, key in [
            ("统计分母和成功判据不同，两组检测率可以直接比较吗","R17"),
            ("用时更短是比谁快，处理一条命令的时间怎么报告？","R23"),
            ("摘要讲两类信息，正文写三组特征，分类如何对应？","R16")]:
            result = self.lib.search(q,top=3)
            self.assertEqual(result[0]["paper"],key)
            self.assertEqual(len(set(r["paper"] for r in result)),3)
            self.assertTrue(all(r["kind"]!="原文" for r in result))

    def test_style_questions(self):
        cases = [
            ("什么情况下论文需要设置附录？", "附录取舍"),
            ("补充证明在文末怎么标号？", "附录编号"),
            ("多组实验的数值全放在正文会不会太长？", "实验表格"),
            ("本文、本节和本小节怎么选？", "章节指代"),
            ("论文里可以用我们作为主语吗？", "研究归属"),
            ("什么时候用三级标题和段内编号？", "标题层级"),
            ("怎样撰写研究型论文的标题？", "标题命名"),
            ("陌生术语首次出现时哪些要解释？", "术语解释"),
            ("摘要和引言都要交代英文缩写吗？", "缩写复用"),
            ("怎么画论文里的架构图？", "架构图"),
            ("实验图的图注和坐标轴应怎么标？", "图表表达"),
            ("实验段需要最后再总结一句吗？", "结果收束"),
        ]
        for question, topic in cases:
            with self.subTest(question=question):
                hits = self.lib.search(question, top=3)
                self.assertTrue(any(topic in r["moves"] for r in hits))

    def test_style_sources(self):
        from corpus import writing_rules
        rules = list(writing_rules(OUT, list(self.docs.values())))
        self.assertEqual(len(rules), 33)
        for rule in rules:
            source = self.lib.show(rule["uid"])["记录"]
            self.assertEqual(source, dict(rule, file=self.docs[rule["paper"]]["file"]))
        hits = self.lib.search("推导过程在附录里怎样说明", section="附录", kind="规则", paper="R41")
        self.assertEqual([(r["first"],r["last"]) for r in hits],[(17,18)])
        self.assertFalse(self.lib.search("附录",kind="原文",section="附录"))

    def test_filters(self):
        result=self.lib.search("检测率的分母", section="实验", paper="R17", kind="原文")
        self.assertTrue(result)
        for item in result:
            self.assertEqual((item["paper"],item["kind"],item["section"]),("R17","原文","实验"))
        self.assertFalse(self.lib.search("待查",paper="R26"))
        self.assertFalse(self.lib.search("待查",paper="R02"))
        self.assertFalse(self.lib.search("zzzzq8438931",mode="bm25"))
        with self.assertRaises(ValueError):
            self.lib.search("  ")
        self.assertEqual(list(tokens("分母不同 BGE")),["分母","母不","不同","bge"])
        with self.assertRaises(KeyError):
            self.lib.show("R02-001")

    def test_changes_and_overlap(self):
        self.assertEqual(changes(r"正确率12\%","正确率12%"),{"减少":{},"增加":{}})
        self.assertEqual(changes(r"3.5 dB \ref{a}",r"3.6 dB \ref{b}")["增加"],{"3.6":1,r"\ref{b}":1})
        self.assertEqual(self.lib.overlap("这个句子很短"),[])
        snippet=self.lib.show("R17-004")["记录"]["text"]
        self.assertIn("R17-004",self.lib.overlap(snippet)[0]["来源"])
        example=OUT/"改写对照"
        a,c=[next(example.glob(let+"-*.txt")).read_text(encoding="utf8") for let in "AC"]
        self.assertEqual(changes(a,c),{"减少":{},"增加":{}})
        self.assertFalse(self.lib.overlap(c))

    def test_measurement_changes(self):
        self.assertEqual(measurement_changes("误差不超过20 毫秒", "误差≤ 20 ms"), [])
        self.assertEqual(measurement_changes(r"误差$\leq 0.1$~dB，至少95\%", "误差至多0.1 分贝，不低于95%"), [])
        self.assertEqual(measurement_changes("处理 50 帧需 5 ms", "处理 50 帧需 5 s"),
                         [{"数值":"5","改前":["5ms"],"改后":["5s"]}])
        self.assertEqual(measurement_changes("小于2 s", "不超过 2 s")[0]["改后"], ["≤2s"])
        self.assertTrue(measurement_changes("上升5%", "上升5个百分点"))
        self.assertTrue(measurement_changes("样本为30条和50帧", "样本为30帧和50条"))
        self.assertFalse(measurement_changes("数据量为 6 MB", "数据量为 8 MB"))

    def test_evidence_questions(self):
        with (ROOT/"测试/新问题初评.psv").open(encoding="utf8") as f:
            rows = list(csv.reader(f, delimiter="|"))[1:]
        self.assertEqual(len(rows), 12)
        issues = {"T06":"模块归因", "T08":"实时性依据", "T10":"摘要精简"}
        for key, q, rank, before, _ in rows:
            hits = self.lib.search(q,top=3)
            if key in issues:
                self.assertIn(issues[key],hits[0]["moves"])
            else:
                self.assertIn(before.split()[int(rank)-1],[r["uid"] for r in hits], key)

    def test_note_relevance(self):
        with (ROOT/"测试/写作检索用例.psv").open(encoding="utf8") as f:
            rows = list(csv.reader(f, delimiter="|"))[1:]
        self.assertEqual(len(rows),24)
        positions = []
        for key, _, q, targets in rows:
            ids = targets.split()
            self.assertLessEqual(set(ids), set(self.lib.uids), key)
            hits = self.lib.search(q, top=3)
            positions.append(next((i for i,h in enumerate(hits,1) if h["uid"] in ids),0))
        self.assertGreaterEqual(positions.count(1),19)
        self.assertGreaterEqual(sum(k>0 for k in positions),23)

    def test_full_reading_sources(self):
        """核实七篇的分组、目录、阅读定位词和页码，防止切错正文或引错同名论文。"""
        import unicodedata
        def normalized(value):
            text = unicodedata.normalize("NFKC", value).lower()
            return re.sub(r"[^a-z0-9%\u4e00-\u9fff.]+", "", text)

        folder = OUT / "全文验证"
        notes = load_json(folder / "页码核对.json")
        held = {p["id"]:p for p in load_json(OUT / "实际分组.json") if p["split"] == "validation"}
        self.assertEqual(set(notes), set(held))
        self.assertFalse(set(notes) & set(self.lib.meta["papers"]))
        for pid, rec in notes.items():
            with self.subTest(pid=pid):
                pdf = PDFS / held[pid]["file"]
                self.assertEqual(sha(pdf), rec["原件哈希"])
                pages, engine = papers.read_pdf(pdf.read_bytes())
                self.assertEqual(len(pages), rec["页数"])
                rows = papers.extract(pages, journal=True)
                outline = [[r["first"],r["heading"]] for i,r in enumerate(rows)
                           if not i or rows[i-1]["heading"] != r["heading"]]
                self.assertEqual(outline, rec["摘要与一级标题"], engine)
                body = [normalized("".join(line.text for line, _ in
                        papers.reading_order(papers.journal_lines(page)))) for page in pages]
                self.assertGreaterEqual(len(rec["定位词"]), 6)
                for page, cue in rec["定位词"]:
                    self.assertTrue(1 <= page <= len(pages))
                    self.assertIn(normalized(cue), body[page-1], f"{pid} p{page} {cue}")
                md = (folder / (pid + ".md")).read_text(encoding="utf8")
                links = re.findall(r"\]\(([^)]+?)#page=(\d+)\)", md)
                for raw, page in links:
                    self.assertEqual((folder / unquote(raw)).resolve(), pdf.resolve())
                    self.assertTrue(1 <= int(page) <= len(pages))
                linked = {int(p) for _,p in links}
                self.assertTrue(set(rec["图文核读页"]) <= linked)
                self.assertTrue({p for p,_ in outline} <= linked)

    def test_reading_queries(self):
        """新增的开发问题要能直接检索到对应主题，来源仍属学习集。"""
        cases = load_json(OUT / "全文验证" / "检索复核.json")["probes"]
        self.assertEqual(len(cases), 6)
        for case in cases:
            with self.subTest(q=case["q"]):
                results = self.lib.search(case["q"], top=3)
                self.assertEqual([r["uid"] for r in results], case["new"])
                self.assertIn(case["topic"], results[0]["moves"])
                self.assertIn(results[0]["paper"], self.docs)

    def test_markdown_links(self):
        guides = [ROOT/"README.md",ROOT/"本地运行说明.md",ROOT/"zh-journal-style/SKILL.md",
                  ROOT/"信息安全学报/写作规则/研究型论文写作指南.md", *OUT.rglob("*.md")]
        for guide in guides:
            for value in re.findall(r"\]\(([^)]+)\)",guide.read_text(encoding="utf8")):
                path = unquote(value.split("#")[0])
                if not path or path.startswith(("http://","https://")):
                    continue
                self.assertTrue((guide.parent/path).is_file(),f"{guide.name} -> {path}")

    def test_optional_pdf_fixture(self):
        f = ROOT/".runtime/test-docs/fixture.pdf"
        if not f.is_file():
            self.skipTest("未生成可选的双栏测试 PDF")
        pages,_ = papers.read_pdf(f.read_bytes())
        rows = papers.extract(pages)
        self.assertEqual(list(dict.fromkeys(r["section"] for r in rows)),
                         ["摘要","引言","相关工作","方法","实验","结论"])
        self.assertTrue(any(r["first"]==1 and r["last"]==2 for r in rows))
        self.assertFalse(any("严禁进入" in r["text"] for r in rows))

    def test_validation_reproducible(self):
        test = load_json(OUT/"检索验证.json")
        self.assertEqual(sha(OUT/"验证问题.psv"),test["questions_sha256"])
        self.assertEqual(len(test["results"]),21)
        for r in test["results"]:
            current=self.lib.search(r["query"],mode=r["mode"],top=3)
            self.assertEqual([x["uid"] for x in current],[x["uid"] for x in r["results"]])


if __name__ == "__main__":
    unittest.main(verbosity=2)
