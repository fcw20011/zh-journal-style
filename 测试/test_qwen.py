"""Offline integration checks for opt-in Qwen retrieval. No API key, PDFs or model files needed."""
from contextlib import closing, redirect_stderr
from io import StringIO
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "zh-journal-style/scripts"))
from collection import Collection, filename
from corpus import sha
import qwen_cli
import qwen_client as api
import qwen_index as index
import qwen_search as search
import releases
from retrieval import fuse


def matrix(n, column=0):
    mat = np.zeros((n, api.DIMS), dtype="float32")
    mat[:, column] = 1
    return mat


class Transport(unittest.TestCase):
    def setUp(self):
        self.api = api.Client()
        self.addCleanup(self.api.close)
        self.api._post = Mock(side_effect=AssertionError("unexpected network access"))

    def respond(self, output):
        self.api._post = Mock(return_value=(200, json.dumps(
            {"output": output, "usage": {"total_tokens": 4}}).encode()))

    def test_alignment_normalization_and_modes(self):
        vec = lambda i: (matrix(1, i)[0] * 3).tolist()
        self.respond({"embeddings": [{"text_index": i, "embedding": vec(i)} for i in [1, 0]]})
        result = self.api.embed(["研究", "问题"])
        self.assertEqual(result[:, :2].tolist(), [[1, 0], [0, 1]])
        path, body = self.api._post.call_args.args
        self.assertEqual(path, api.EMBED_PATH)
        params = json.loads(body)["parameters"]
        self.assertEqual(params["text_type"], "document")
        self.assertNotIn("instruct", params)
        self.respond({"embeddings": [{"text_index": 0, "embedding": vec(1)}]})
        self.api.embed(["实验怎样组织"], query=True)
        params = json.loads(self.api._post.call_args.args[1])["parameters"]
        self.assertEqual(params["text_type"], "query")
        self.assertEqual(params["instruct"], api.INSTRUCTION)
        self.assertEqual(self.api.usage["向量Token"], 8)
        self.respond({"results": [{"index": 1, "relevance_score": .75}, {"index": 0, "relevance_score": .2}]})
        self.assertEqual(self.api.rank("问", ["甲", "乙"]), [.2, .75])
        self.assertFalse(json.loads(self.api._post.call_args.args[1])["parameters"]["return_documents"])

    def test_bad_batches_do_not_pass(self):
        for body in ([], [0] * api.DIMS, [float("nan")] * api.DIMS, [True] * api.DIMS):
            self.respond({"embeddings": [{"text_index": 0, "embedding": body}]})
            with self.assertRaises(api.CloudError):
                self.api.embed(["问"])
        for indices in ([0, 0], [0, 2], [0], [True, 0]):
            self.respond({"results": [{"index": i, "relevance_score": .7} for i in indices]})
            with self.assertRaises(api.CloudError):
                self.api.rank("问", ["甲", "乙"])
        for bad in (-.1, float("nan"), True, 1.01):
            self.respond({"results": [{"index": 0, "relevance_score": bad}]})
            with self.assertRaises(api.CloudError):
                self.api.rank("问", ["甲"])

    def test_preflight_precedes_external_calls(self):
        for batch in ([], [" "], ["例"] * 21, ["字" * 8001], ["令牌sk-" + "x" * 20],
                      [r"C:\Users\example\paper.pdf"], ["Authorization: Bearer sample"]):
            with self.assertRaises(api.CloudError):
                self.api.embed(batch)
        self.api._post.assert_not_called()

    def test_http_failure_is_sanitized_and_redirects_are_refused(self):
        for status in (301, 307, 401, 403, 500):
            self.api._post = Mock(return_value=(status, b"PRIVATE_RESPONSE"))
            with self.assertRaises(api.CloudError) as result:
                self.api.embed(["TEST_QUERY"])
            self.assertEqual(self.api._post.call_count, 1)
            self.assertNotIn("PRIVATE", str(result.exception))
            self.assertNotIn("TEST_QUERY", str(result.exception))
        with patch.object(api.time, "sleep"):
            self.api._post = Mock(return_value=(429, b""))
            with self.assertRaises(api.CloudError):
                self.api.embed(["问"])
            self.assertEqual(self.api._post.call_count, 3)


class Stub:
    def __init__(self):
        self.sent, self.questions, self.ranked, self.usage = [], [], [], {}

    def embed(self, texts, *, query=False):
        (self.questions if query else self.sent).extend(texts)
        return matrix(len(texts), 1)

    def rank(self, query, documents):
        self.ranked.append((query, documents))
        return [i / len(documents) for i in range(len(documents))]


class LocalIndex(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.client = Stub()
        self.guard = patch.object(api.Client, "_post", side_effect=AssertionError("unexpected network access"))
        self.guard.start()
        self.addCleanup(self.guard.stop)
        with releases.writer(self.root, create=True) as lib:
            for paper, n, category in (("A", 19, index.RESEARCH), ("B", 3, index.RESEARCH), ("综述", 1, "综述")):
                path = self.root / (paper + ".pdf")
                path.write_bytes(("FILE_ONLY_" + paper).encode())
                doc = dict(id=paper, file=path.name, journal=index.JOURNAL, type=category,
                           source="test", path=path.name, sha256=sha(path), pages=1)
                rows = [dict(uid=f"{paper}{i}", paper=paper, kind="规则", file=path.name, section="实验",
                             first=1, last=1, loc="节", text=f"实验{paper}{i}", logic="共同意图") for i in range(n)]
                if paper == "A":
                    rows += [dict(rows[0], uid="pkg", text="随库实验", package="实刊对读-3"),
                             dict(rows[0], uid="local", text="私人实验")]
                saved = {r[k]: matrix(1)[0] for r in rows for k in ("text", "logic")}
                releases.insert(lib, doc, rows, saved)
            lib.db.execute("UPDATE units SET manual=1 WHERE uid IN ('local','pkg')")
            lib.db.execute("UPDATE documents SET meta=json_set(meta,'$.records',19) WHERE id='A'")
            releases.publish(lib, {"A", "B", "综述"}, set(), "fixture", rules={"pkg", "local"})
        self.path = index.file_for(self.root)
        self.original = sha(filename(self.root))
        self.plan = self.info()["计划码"]

    def info(self, full=False):
        with closing(Collection(self.root)) as lib:
            return index.status(lib, full=full)

    def build(self, **kwargs):
        return index.build(self.root, self.client, self.plan, **kwargs)

    def test_confirmation_scope_and_idempotence(self):
        self.assertEqual(self.info()["论文"], 2)
        self.assertEqual(self.info()["去重文本"], 24)
        with self.assertRaises(api.CloudError):
            index.build(self.root, self.client, "stale")
        self.assertEqual(self.client.sent, [])
        self.assertFalse(self.path.exists())
        self.assertEqual(self.build()["新增向量"], 24)
        expected = {f"实验{p}{i}" for p, n in (("A", 19), ("B", 3)) for i in range(n)}
        self.assertCountEqual(self.client.sent, expected | {"共同意图", "随库实验"})
        self.assertTrue(self.info(full=True)["就绪"])
        self.assertEqual(self.build()["新增向量"], 0)
        self.assertEqual(len(self.client.sent), 24)
        self.assertEqual(sha(filename(self.root)), self.original)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual([r[1] for r in db.execute("PRAGMA table_info(vectors)")], ["digest", "value", "checksum"])

    def test_partial_batch_recovery_and_damage(self):
        def interrupt(*args):
            raise InterruptedError
        with self.assertRaises(InterruptedError):
            self.build(progress=interrupt)
        self.assertEqual(self.info()["复用文本"], api.BATCH)
        with closing(Collection(self.root)) as lib, self.assertRaises(api.CloudError):
            index.QwenVectors(lib, self.client)
        self.assertEqual(self.build()["新增向量"], 24 - api.BATCH)
        self.assertEqual(len(set(self.client.sent)), 24)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE vectors SET checksum=x'01' WHERE digest=(SELECT digest FROM vectors LIMIT 1)")
        self.assertFalse(self.info()["就绪"])
        self.assertEqual(self.build()["新增向量"], 1)
        self.assertTrue(self.info(True)["就绪"])

    def test_change_during_build_prevents_publication(self):
        def edit(*args):
            (self.root / "A.pdf").write_bytes(b"changed")
        with self.assertRaises(api.CloudError):
            self.build(progress=edit)
        self.assertFalse(self.info()["就绪"])
        with self.assertRaises(api.CloudError):
            self.build()

    def test_stale_index_fails_before_query(self):
        self.build()
        with closing(sqlite3.connect(filename(self.root))) as db, db:
            db.execute("UPDATE documents SET category='综述' WHERE id='B'")
        self.assertNotEqual(self.plan, self.info()["计划码"])
        with closing(Collection(self.root)) as lib, self.assertRaises(api.CloudError):
            index.QwenVectors(lib, self.client)
        self.assertFalse(self.client.questions)

    def test_real_search_branch_and_scope(self):
        self.build()
        with closing(Collection(self.root)) as lib:
            vec = index.QwenVectors(lib, self.client)
            with search.using(lib, search.Search(vec, self.client, True)):
                hits = lib.search("实验", top=3)
                self.assertEqual({h["paper"] for h in hits[:2]}, {"A", "B"})
                self.assertIn("rerank_score", hits[0])
                self.assertIsNone(lib.vectors._encoder)
                with self.assertRaises(api.CloudError):
                    lib.search("实验", paper_type="综述")
                lib.search("实验", kind="全部笔记", paper="A", top=12)
            self.assertIsNone(lib.cloud)
        for query, docs in self.client.ranked:
            self.assertEqual(query, "实验")
            self.assertLessEqual(len(docs), 12)
            for d in docs:
                self.assertTrue(d.startswith("共同意图\n"))
                self.assertNotRegex(d, r"私人|综述|FILE_ONLY|\.pdf")

    def test_compare_reuses_question_and_never_sends_private_notes(self):
        self.build()
        with closing(sqlite3.connect(filename(self.root))) as db, db:
            db.executemany("INSERT INTO cases VALUES(?,?,?,?)",
                           [("D", "开发", "实验", "A0"), ("R", "验证", "实验报告", "B")])
        with closing(Collection(self.root)) as lib:
            lib.vectors._encoder = Mock()
            lib.vectors._encoder.query.return_value = matrix(1)
            report = search.compare(lib, self.client, rerank=True)
            self.assertIsNone(lib.cloud)
        self.assertEqual(len(self.client.questions), 2)
        self.assertEqual(len(self.client.ranked), 4)
        self.assertNotIn("私人", str(self.client.ranked))
        self.assertEqual(set(report["策略"]), {"diverse", "relevance"})
        self.assertEqual(len(report["策略"]["diverse"]), 4)

    def test_fallback_is_explicit_and_restores_whole_request(self):
        args = SimpleNamespace(cmd="search", query="实验", journal=index.JOURNAL, paper_type=index.RESEARCH,
                               mode="hybrid", provider="local", rerank=False, fallback_local=False)
        with closing(Collection(self.root)) as lib, redirect_stderr(StringIO()) as log:
            def lookup():
                if lib.cloud is not None:
                    raise api.CloudError("模拟断开")
                return "local"
            self.assertEqual(qwen_cli.query(args, lib, lookup), "local")
            args.rerank = True
            with self.assertRaisesRegex(ValueError, "模拟断开"):
                qwen_cli.query(args, lib, lookup)
            self.assertIsNone(lib.cloud)
            args.fallback_local = True
            self.assertEqual(qwen_cli.query(args, lib, lookup), "local")
            self.assertIn("模拟断开", log.getvalue())
            args.provider = "qwen"
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_bytes(b"invalid" * 256)
            self.assertEqual(qwen_cli.query(args, lib, lookup), "local")
            self.assertIn("无法读取", log.getvalue())


class Ranking(unittest.TestCase):
    def test_reordering_precedes_diversity_and_retains_rrf(self):
        rows = [dict(uid=str(i), paper=p, kind="规则", first=1, last=1, file="test", loc="节",
                     logic="逻辑", text=str(i)) for i, p in enumerate(["A", "B", "A"])]
        ranks = {i: {"BM25": i + 1} for i in range(3)}
        adapter = search.Search(None, Stub(), True)
        out = fuse(ranks, rows.__getitem__, None, "规则", 3, "hybrid",
                   reorder=lambda hits: adapter.reorder("问", hits))
        self.assertEqual([r["uid"] for r in out], ["2", "1", "0"])
        self.assertEqual(out[0]["rrf_rank"], 3)
        self.assertGreater(out[0]["rank_weight"], out[0]["score"])


if __name__ == "__main__":
    unittest.main()
