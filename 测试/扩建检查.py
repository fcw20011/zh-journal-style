"""Offline V2 integration tests. No local papers or model weights required."""
from contextlib import closing
import hashlib
import json
from pathlib import Path
import shutil
import sys
import unittest
from unittest.mock import patch
from uuid import uuid4
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"zh-journal-style/scripts"))
from collection import Collection, filename
from releases import initialize, sync, switch, edit_rule, history
from vector_store import ExactSearch
from vectors import DIMS
from papers import Line


class TestEncoder:
    def __init__(self, root):
        pass

    def encode(self, texts):
        rows = []
        for text in texts:
            seed = int.from_bytes(hashlib.sha256(text.encode()).digest()[:4], "big")
            row = np.random.default_rng(seed).normal(size=DIMS).astype("float32")
            rows.append(row / np.linalg.norm(row))
        return np.stack(rows)

    def query(self, q):
        return self.encode([q])


def pages(data):
    if data == b"invalid":
        raise ValueError("无法读取")
    marker = data.decode()
    text = ["摘要 针对无线信号传输中的干扰问题，本文提出一种编码方法。实验结果表明，可靠性提高。",
            "关键词 无线信号", "1 引言", "随着无线网络应用的增加，干扰问题日益突出。",
            "2 编码方法", "首先，采用新的编码方法" + marker + "来提升通信可靠性。",
            "3 实验结果", "与基线相比，实验结果表明本节方法能减少误差，见图1。",
            "4 结论", "本文设计的装置可以降低噪声干扰。", "参考文献", "绝不应进入段落的文字材料。"]
    return [[Line(t, .10, .80, .1+.06*i, .015) for i,t in enumerate(text)]], "mock"


class IsolatedLibrary(unittest.TestCase):
    def setUp(self):
        self.base = ROOT/".runtime"/"扩建自测"
        self.root = self.base/uuid4().hex
        self.root.mkdir(parents=True)
        self.addCleanup(self.clean)
        self.enterContext(patch("vector_store.Encoder", TestEncoder))
        self.reader = self.enterContext(patch("ingest.read_pdf", side_effect=pages))
        initialize(self.root)

    def clean(self):
        path = self.root.resolve()
        if path.parent == self.base.resolve() and len(path.name) == 32:
            shutil.rmtree(path)

    def paper(self, name, data=b"sample"):
        path = self.root/"待导入"/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path


class Expansion(IsolatedLibrary):
    def test_preview_duplicates_and_only_changed(self):
        self.paper("甲刊/研究型/甲.pdf")
        self.paper("乙刊/研究型/重名.PDF")
        before = filename(self.root).read_bytes()
        self.assertEqual(len(sync(self.root, dry_run=True)["导入"]), 1)
        self.assertEqual(before, filename(self.root).read_bytes())
        self.assertFalse((self.root/"写作库数据/原件").exists())
        self.reader.reset_mock()
        result = sync(self.root)
        self.assertEqual(result["论文数"], 1)
        self.assertEqual(self.reader.call_count, 1)
        self.assertFalse(sync(self.root)["变更"])
        self.assertEqual(self.reader.call_count, 1)
        self.paper("另一个刊/研究型/稿件.pdf", b"two")
        result = sync(self.root)
        self.assertEqual(result["论文数"], 2)
        self.assertEqual(self.reader.call_count, 2)
        self.assertEqual(result["新编码文本数"], 1)
        self.assertFalse(initialize(self.root)["变更"])

    def test_filters_trace_and_observations(self):
        self.paper("研究论文.pdf")
        self.paper("信息安全学报/综述/无线综述.pdf", b"survey")
        self.paper("乙刊/其他/标准.pdf", b"standard")
        self.assertEqual(sync(self.root)["论文数"], 3)
        with closing(Collection(self.root)) as lib:
            self.assertEqual(lib.verify()["分组"]["study"], 3)
            self.assertEqual(lib.features()["论文数"], 1)
            self.assertEqual(lib.features()["特征"]["本文"]["出现论文数"], 1)
            self.assertEqual(len(lib.search("本文")), 1)
            for mode in ("bm25","hybrid","vector"):
                rows = lib.search("基线实验结果", section="实验", kind="原文", journal="乙刊",
                                  paper_type="其他", mode=mode)
                self.assertTrue(rows)
                for row in rows:
                    self.assertEqual((row["journal"], row["paper_type"]), ("乙刊", "其他"))
                    self.assertTrue((self.root/row["pdf"]).is_file())
                    self.assertIn("第 1 页", lib.show(row["uid"])["出处"])
            self.assertEqual(len(lib.search("本文", paper_type="综述", kind="观察")), 1)
            self.assertEqual(len(lib.search("本文", journal="全部", paper_type="全部")), 3)
            self.assertFalse(any("绝不应" in r["text"] for r in lib.excerpts()))

    def test_heldout_alias_and_bad_pdf(self):
        self.paper("验证集/甲.pdf")
        self.paper("排除/乙.pdf", b"excluded")
        self.paper("重命名.pdf")
        self.paper("另一份.pdf", b"excluded")
        self.paper("坏文件.pdf", b"invalid")
        self.paper("信息安全学报/研究型/算法综述.pdf", b"conflict")
        self.paper("有效.pdf", b"ok")
        r = sync(self.root)
        self.assertEqual((len(r["新增隔离"]),len(r["待复核"]),len(r["跳过"])),(2,2,2))
        self.assertEqual(r["论文数"],1)
        with closing(Collection(self.root)) as lib:
            self.assertEqual(lib.verify()["分组"],dict(study=1,validation=1,excluded=1))
        self.paper("验证集/已见过.pdf", b"ok")
        self.assertTrue(any("曾经入库" in x[1] for x in sync(self.root)["待复核"]))

    def test_failed_batch_and_regression_are_atomic(self):
        self.paper("好.pdf")
        bad = self.paper("损坏.pdf", b"invalid")
        with self.assertRaises(ValueError):
            sync(self.root, strict=True)
        with closing(Collection(self.root)) as lib:
            self.assertEqual(lib.version, 1)
            self.assertEqual(lib.verify()["单元合计"], 0)
        bad.write_bytes(b"valid")
        with patch("releases.evaluate", side_effect=RuntimeError("评测中断")):
            with self.assertRaises(RuntimeError):
                sync(self.root)
        with closing(Collection(self.root)) as lib:
            self.assertEqual(lib.verify()["单元合计"], 0)
            self.assertEqual(len(history(lib)), 1)
            self.assertEqual(lib.db.execute("SELECT count(*) FROM embeddings").fetchone()[0], 0)
        self.assertEqual(sync(self.root)["论文数"], 2)

    def test_replace_remove_restore_and_rollback(self):
        path = self.paper("研究.pdf")
        first = sync(self.root)
        key = first["新增"][0]
        path.write_bytes(b"new")
        second = sync(self.root, rehash=True)
        self.assertEqual(second["移出"], [key])
        new = second["新增"][0]
        self.assertNotEqual(new, key)
        switch(self.root, "remove", new)
        self.assertFalse(sync(self.root)["变更"])
        with closing(Collection(self.root)) as lib:
            self.assertFalse(lib.search("图",kind="全部"))
            self.assertEqual(lib.verify()["单元合计"], 0)
        switch(self.root, "restore", new)
        with self.assertRaises(ValueError):
            switch(self.root,"restore",key)
        path.unlink()
        self.assertFalse(sync(self.root)["变更"])
        switch(self.root, "rollback", first["版本"])
        with closing(Collection(self.root)) as lib:
            self.assertEqual([d["id"] for d in lib.documents()], [key])
            self.assertEqual(lib.show(key+"-0001")["记录"]["paper"],key)
            with self.assertRaises(KeyError):
                lib.show(new+"-0001")
            self.assertEqual(lib.verify()["分组"]["study"],1)
            self.assertTrue(all(h["paper"]==key for h in lib.search("编码", kind="全部")))
        with self.assertRaises(ValueError):
            switch(self.root, "rollback", 100000)

    def test_rule_versions(self):
        self.paper("研究.pdf")
        start = sync(self.root)
        pid = start["新增"][0]
        file = self.root/"note.json"
        payload = dict(原文编号=pid+"-0001",主题="结论边界",读者问题="怎样概括分组结果",
                       样本观察="指出了组间差异",写作建议="写清比较方")
        file.write_text(json.dumps(payload), encoding="utf8")
        added = edit_rule(self.root,"add-rule",file)
        uid = added["规则编号"]
        self.assertFalse(edit_rule(self.root,"add-rule",file)["变更"])
        edit_rule(self.root,"remove-rule",uid)
        with closing(Collection(self.root)) as lib:
            self.assertFalse(lib.search("怎样概括",kind="规则"))
        switch(self.root,"rollback",added["版本"])
        with closing(Collection(self.root)) as lib:
            self.assertEqual(lib.show(uid)["记录"]["source_uid"],payload["原文编号"])
        switch(self.root,"remove",pid)
        switch(self.root,"restore",pid)
        with closing(Collection(self.root)) as lib:
            self.assertEqual(lib.search("怎样概括",kind="规则")[0]["uid"],uid)
        switch(self.root,"rollback",start["版本"])
        with closing(Collection(self.root)) as lib:
            with self.assertRaises(KeyError):
                lib.show(uid)
            self.assertFalse(lib.search("分组",kind="规则",mode="bm25"))

    def test_archive_corruption_detected(self):
        self.paper("输入.pdf")
        sync(self.root)
        with closing(Collection(self.root)) as lib:
            doc = next(lib.documents())
            (self.root/doc["path"]).write_bytes(b"corrupted")
            with self.assertRaises(ValueError):
                lib.verify()

    def test_strict_relevance_decrease(self):
        self.paper("输入.pdf")
        score = {"开发":{"题数":1,"首条":1,"前三":1,"未命中":[]}}
        with patch("releases.evaluate",return_value=score):
            # Install a small fixed reference metric in the isolated database.
            import sqlite3
            with closing(sqlite3.connect(filename(self.root))) as db:
                db.execute("UPDATE releases SET checks=?", (json.dumps(score),))
                db.commit()
            score["开发"]["首条"] = 0
            with self.assertRaises(ValueError):
                sync(self.root,strict=True)
        with closing(Collection(self.root)) as lib:
            self.assertEqual(lib.version,1)
            self.assertEqual(lib.verify()["分组"]["study"],0)

    def test_backend_blocks(self):
        rng = np.random.default_rng(42)
        mat = rng.normal(size=(2300, DIMS)).astype("float32")
        mat /= np.linalg.norm(mat, axis=1, keepdims=True)
        q = mat[1459:1460]
        chunks = ((range(i,min(i+1024,len(mat))), mat[i:i+1024]) for i in range(0,len(mat),1024))
        got = ExactSearch().nearest(chunks,q,50)
        self.assertEqual(got, list(np.argsort(-(mat @ q.T).ravel())[:50]))


class Scale(IsolatedLibrary):
    """Optional record-count trial; simulated pages and embeddings, real DB and FAISS."""

    def test_batch(self):
        for i in range(1000):
            self.paper(f"期刊{i%5}/研究型/{i}.pdf",f"S{i:04}".encode())
        self.assertEqual(sync(self.root)["论文数"],1000)
        self.reader.reset_mock()
        self.assertFalse(sync(self.root)["变更"])
        self.assertFalse(self.reader.called)
        self.paper("期刊0/研究型/新.pdf", b"S1000")
        self.assertEqual(sync(self.root)["论文数"],1001)
        self.assertEqual(self.reader.call_count,1)
        with closing(Collection(self.root)) as lib:
            self.assertEqual(lib.verify()["期刊与类型"]["期刊0/研究型"],201)
            for journal in ("全部","期刊0"):
                hits=lib.search("与基线对比怎样说明实验结果",journal=journal, kind="原文")
                self.assertEqual(len(hits),3)
                self.assertEqual(len({h["paper"] for h in hits}),3)
                if journal != "全部":
                    self.assertTrue(all(h["journal"]==journal for h in hits))
        self.assertEqual(switch(self.root,"rollback",1)["论文数"],0)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Expansion)
    if "--scale" in sys.argv:
        suite.addTest(Scale("test_batch"))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)
