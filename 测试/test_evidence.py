"""Offline regression checks for single-file manuscript inspection."""

import hashlib
from pathlib import Path
import sys
from unittest.mock import patch
import unittest

BASE = Path(__file__).resolve().parent
if not (BASE / "zh-journal-style").is_dir():
    BASE = BASE.parent
sys.path.insert(0, str(BASE / "zh-journal-style" / "scripts"))
from evidence import evidence, outline, review


def by_key(data, group="交叉引用"):
    return {row["键"]: row for row in data[group]}


class ManuscriptTest(unittest.TestCase):
    def draft(self, text, ext="tex"):
        path = BASE / ("test-fixture." + ext)

        def read_only(target):
            self.assertEqual(target, path)
            return text.encode("utf-8-sig")

        mimic = patch.object(Path, "read_bytes", read_only)
        mimic.start()
        self.addCleanup(mimic.stop)
        return path

    def test_tex_cross_refs(self):
        p = self.draft(r"""\addbibresource{external.bib}
\begin{document}
% \label{ghost}
\section{实验}\label{sec:e}
在白天，见图~\ref{fig:a}及\eqref{eq:k}，恢复率达到 93.75\%。 % \ref{ghost}
\begin{figure}\caption{样例}\label{fig:a}\end{figure}
\begin{equation}\label{eq:k} s=1 \end{equation}
\subsection*{边界}
仅在夜间失效，见\cref{tab:k,fig:a}和\citep[见][第 3 页]{z,y}。
\begin{thebibliography}{9}
\bibitem{y} 题名。
\end{thebibliography}
\end{document}
\ref{ignored}""")
        d = evidence(p)
        self.assertEqual([h["行"] for h in d["章节"]], [4, 8])
        rows = by_key(d)
        self.assertEqual(set(rows), {"sec:e", "fig:a", "eq:k", "tab:k"})
        self.assertEqual(rows["fig:a"]["定义行"], [6])
        self.assertEqual(rows["fig:a"]["引用行"], [5, 9])
        self.assertEqual(rows["eq:k"]["定义行"], [7])
        self.assertEqual(rows["eq:k"]["类型"], "式")
        self.assertEqual(rows["fig:a"]["类型"], "图")
        self.assertEqual(d["候选主张"][0]["关联定义行"], [6, 7])
        self.assertEqual(rows["tab:k"]["状态"], "单文件未定位")
        self.assertEqual(by_key(d, "文献")["y"]["定义行"], [11])
        self.assertEqual(by_key(d, "文献")["z"]["状态"], "单文件未定位")
        self.assertEqual(d["候选主张"][0]["同句引用"], ["fig:a", "eq:k"])
        self.assertEqual(d["候选主张"][1]["类别"], "边界或例外")
        self.assertEqual(d["未展开"][0]["目标"], "external.bib")
        self.assertNotIn("候选主张", outline(p))

    def test_markdown_refs_and_external(self):
        p = self.draft(
            """# 研究
## 4 结果 {#sec:results}
与方法[1-2]相比，准确率提高3个百分点（见表 2）。
表 2 结果
[结果](#sec:results)见[@refA; @refB]。
```tex
\\ref{ignored}
```
## 参考文献
[1] 文献甲
[2] 文献乙""",
            "md",
        )
        d = evidence(p)
        self.assertEqual(by_key(d)["表2"]["定义行"], [4])
        self.assertEqual(by_key(d)["sec:results"]["引用行"], [5])
        self.assertNotIn("ignored", by_key(d))
        self.assertEqual(set(by_key(d, "文献")), {"1", "2", "refA", "refB"})
        self.assertEqual(by_key(d, "文献")["1"]["定义行"], [10])

    def test_reviewer_locations_hash_and_no_follow(self):
        p = self.draft(r"""\section{性能}
\input{other.tex}
结果显著提升，见\ref{fig:b}。
\label{x}\label{x}""")
        original = p.read_bytes()
        d = review(p)
        self.assertEqual(d["稿件SHA256"], hashlib.sha256(original).hexdigest())
        items = d["待核项"]
        self.assertEqual(len(items), len({x["编号"] for x in items}))
        self.assertTrue(all({"编号", "位置", "问题", "验收条件"} <= x.keys() for x in items))
        self.assertTrue(any(x["位置"] == "L3" and "fig:b" in x["问题"] for x in items))
        self.assertTrue(any("多处定义" in x["问题"] for x in items))
        self.assertEqual(original, p.read_bytes())

    def test_do_not_mix_citation_and_label_keys(self):
        p = self.draft(r"""\begin{table}\label{a}\end{table}
恢复率提升，见文献\cite{a}。
\begin{thebibliography}{1}
\bibitem{a} 文献。
\end{thebibliography}""")
        d = evidence(p)
        self.assertEqual(d["候选主张"][0]["关联定义行"], [4])
        self.assertEqual(by_key(d)["a"]["类型"], "表")
        self.assertNotIn("_keys", d["候选主张"][0])

    def test_plain_and_clean(self):
        p = self.draft("1 引言\n2 实验\n在测试条件下，结果保持稳定。\n3 结论", "txt")
        d = evidence(p)
        self.assertEqual(len(d["章节"]), 3)
        self.assertEqual(d["候选主张"][0]["条件线索"], ["在测试条件下"])
        self.assertEqual(review(p)["待核项"], [])


if __name__ == "__main__":
    unittest.main()
