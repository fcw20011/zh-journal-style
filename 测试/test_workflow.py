"""Single-file and multi-round behavior, including negative controls. No model needed."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

BASE = Path(__file__).resolve().parent
if not (BASE / "zh-journal-style").is_dir():
    BASE = BASE.parent
SCRIPTS = BASE / "zh-journal-style" / "scripts"
sys.path.insert(0, str(SCRIPTS))
from revision_check import bind_data, recheck, draft_diff, bibliography
from evidence import review, evidence


class Workflow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def save(self, name, value):
        file = self.folder / name
        file.write_text(
            value if isinstance(value, str) else json.dumps(value, ensure_ascii=False), encoding="utf-8"
        )
        return file

    def run_cli(self, *args, ok=True):
        res = subprocess.run(
            [
                sys.executable,
                "-S",
                "-X",
                "utf8",
                "-B",
                str(SCRIPTS / "journal.py"),
                "--root",
                str(self.folder / "does-not-exist"),
                *map(str, args),
            ],
            encoding="utf-8",
            capture_output=True,
            cwd=self.folder,
        )
        self.assertEqual(res.returncode, 0 if ok else 2, res.stderr)
        return res

    def test_offline_and_no_overwrite(self):
        old = self.save("底稿.tex", r"\section{实验}" + "\n" + r"平均耗时5 ms，见\ref{abc}。")
        new = self.save("修改.tex", r"\section{实验}" + "\n" + r"最大耗时5 ms。")
        log = self.folder / "意见.json"
        self.run_cli("review", old, "--out", log)
        data = json.loads(log.read_text("utf-8"))
        self.assertEqual(data["稿件SHA256"], hashlib.sha256(old.read_bytes()).hexdigest())
        self.assertTrue(data["待核项"])
        snapshot = log.read_bytes()
        self.run_cli("review", new, "--out", log, ok=False)
        self.assertEqual(snapshot, log.read_bytes())
        self.assertEqual(json.loads(self.run_cli("outline", old).stdout)["章节"][0]["标题"], "实验")
        self.assertEqual(len(json.loads(self.run_cli("style", old, new).stdout)["样本"]), 2)
        a = json.loads(self.run_cli("recheck", old, new, "--issues", log).stdout)
        self.assertTrue(a["语义变化待复核"])
        self.assertTrue(a["数字及引用变化"]["减少"])
        self.assertEqual(a["待核项"][0]["编号"], data["待核项"][0]["编号"])
        self.assertTrue(json.loads(self.run_cli("check", old, new, "--offline").stdout)["语义变化待复核"])
        self.run_cli("recheck", new, old, "--issues", log, ok=False)

    def test_explicit_parts(self):
        main = self.save("主.tex", r"\input{a}\input{b}\input{secret}")
        a = self.save("a.tex", r"\section{方法}见表\ref{tab:x}，准确率提高3个百分点。")
        b = self.save("b.tex", r"\begin{table}\label{tab:x}\end{table}")
        self.save("secret.tex", r"\label{tab:x}")
        linked = json.loads(self.run_cli("evidence", main, "--parts", a, b).stdout)
        self.assertEqual(len(linked["文件清单"]), 3)
        self.assertEqual(linked["交叉引用"][0]["状态"], "已定位")
        self.assertEqual(linked["候选主张"][0]["关联定义位置"], [{"文件": str(b.resolve()), "行": 1}])
        self.run_cli("outline", main, "--parts", a, a, ok=False)

    def test_data_binding(self):
        draft = self.save("结果.md", "## 实验\n白天的检出率为93.75%。")
        table = self.save("数据.csv", "分组,指标,读数\n白天,检出率,93.75%\n夜间,检出率,50%\n")
        pair = {"行": 2, "原句": "白天的检出率为93.75%。", "条件": {"分组": "白天"}, "列": "读数"}
        cfg = self.save("绑定.json", [pair])
        r = json.loads(self.run_cli("evidence", draft, "--data", table, "--links", cfg).stdout)
        self.assertEqual(r["原始数据核对"]["核对"][0]["状态"], "原句含源值")
        self.run_cli("evidence", draft, "--data", table, ok=False)
        for condition, status in [
            ({"分组": "夜间"}, "原句未找到同格式源值"),
            ({"分组": "傍晚"}, "数据行不唯一或缺失"),
            ({"指标": "检出率"}, "数据行不唯一或缺失"),
        ]:
            cfg = self.save("绑定.json", [{**pair, "条件": condition}])
            self.assertEqual(bind_data(draft, table, cfg)["核对"][0]["状态"], status)
        cfg = self.save("绑定.json", [{**pair, "行": 1}])
        self.assertEqual(bind_data(draft, table, cfg)["核对"][0]["状态"], "原句未定位")

    def test_counts_and_ambiguous_sentences(self):
        draft = self.save("统计.tex", "按语句统计，覆盖率为3.13\\%。\n白天93.75%，夜间50%。")
        table = self.save(
            "计数.csv", "分组,成功,有效,比例\n语句,1,32,3.13%\n帧,0,0,\n无效,21,20,\n白天,15,16,93.75%\n"
        )
        pair = {
            "行": 1,
            "原句": r"覆盖率为3.13\%。",
            "条件": {"分组": "语句"},
            "分子列": "成功",
            "分母列": "有效",
            "百分比小数位": 2,
        }

        def run(item):
            return bind_data(draft, table, self.save("绑定.json", [item]))["核对"][0]

        result = run(pair)
        self.assertEqual(result["复算百分比"], "3.13%")
        self.assertEqual(result["状态"], "原句含复算百分比")
        self.assertEqual(run({**pair, "百分比小数位": 0})["复算百分比"], "3%")
        for group in ["帧", "无效"]:
            self.assertIn("计数无效", run({**pair, "条件": {"分组": group}})["状态"])
        for changes in [{"列": "比例"}, {"分子列": "有效"}, {"百分比小数位": -1}, {"分母列": "分组"}]:
            with self.assertRaises(ValueError):
                run({**pair, **changes})
        ambiguous = {"行": 2, "原句": "白天93.75%，夜间50%。", "条件": {"分组": "白天"}, "列": "比例"}
        self.assertIn("需核对归属", run(ambiguous)["状态"])
        self.assertEqual(run({**ambiguous, "原句": "夜间50%。"})["状态"], "原句未找到同格式源值")

    def test_bibliography_scope(self):
        text = self.save("投稿.tex", r"\cite{a,b,c}")
        bib = self.save("文献.bib", "@article{a, title={A}}\n@book{a, title={B}}\n@article{b, title={C}}\n")
        r = evidence(text)
        bibliography(r, bib)
        self.assertEqual([row["指定文献库匹配数"] for row in r["文献"]], [2, 1, 0])
        self.assertEqual(r["文献库"]["重复键"], ["a"])

    def test_carry_and_closure(self):
        a = self.save("v1.md", "## 实验\n见表 4。")
        b = self.save("v2.md", "## 实验")
        c = self.save("v3.md", "## 实验\n结果显著提高。")
        initial = review(a)
        self.assertTrue(initial["待核项"])
        first = recheck(a, b, self.save("a.json", initial))
        self.assertEqual(first["待核项"][0]["位置"], "需重定位")
        second = recheck(b, c, self.save("b.json", first))
        self.assertEqual(second["轮次"], 2)
        self.assertEqual(second["原意见复核"][0]["编号"], initial["待核项"][0]["编号"])
        self.assertGreater(len(second["待核项"]), 1)
        first["待核项"][0]["处理结论"] = "已解决"
        with self.assertRaises(ValueError):
            recheck(b, c, self.save("b.json", first))
        first["待核项"][0]["复核依据"] = "已对照原表，正文取消该主张。"
        last = recheck(b, c, self.save("b.json", first))
        self.assertEqual(last["历史结案"][0]["核对版本"], first["稿件SHA256"])
        self.assertNotIn(initial["待核项"][0]["编号"], [x["编号"] for x in last["待核项"]])

    def test_scope_and_grouping(self):
        rows = draft_diff(
            "调参集平均SNR为39.23 dB，测试集平均SNR为39.34 dB。",
            "测试集平均SNR为39.23 dB，调参集平均SNR为39.34 dB。",
        )
        self.assertEqual(len(rows["语义变化待复核"]), 2)
        self.assertTrue(draft_diff("准确率提高3%。", "准确率提高3个百分点。")["单位及阈值待复核"])
        self.assertTrue(draft_diff("耗时不超过5 ms。", "耗时小于5 ms。")["单位及阈值待复核"])


if __name__ == "__main__":
    unittest.main()
