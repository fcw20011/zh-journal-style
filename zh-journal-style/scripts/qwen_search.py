"""Opt-in retrieval and a paired evaluation on the library's existing writing questions."""
from collections import Counter
from contextlib import contextmanager

from query_scope import request
from qwen_client import CloudError, check_input
from qwen_index import FILTER, PUBLIC, QwenVectors

POOL = 12


class Search:
    def __init__(self, vectors, client, rerank=False):
        self.vectors = vectors
        self.client = client
        self.rerank = rerank
        self._scores = {}

    @staticmethod
    def scope(journal, paper_type):
        if (journal, paper_type) != FILTER:
            raise CloudError("千问仅支持当前《信息安全学报》研究型学习集。")
        return PUBLIC, FILTER

    def reorder(self, query, hits):
        # Send no file paths, record IDs, user preferences or PDF bytes.
        head = hits[:POOL]
        key = (query, tuple(r["uid"] for r in head))
        if key not in self._scores:
            documents = [r["logic"] + "\n" + r["text"] for r in head]
            self._scores[key] = self.client.rank(query, documents)
        scores = self._scores[key]
        order = sorted(range(len(head)), key=lambda i: -scores[i])
        # Keep RRF scores intact. Section-specific boosts consume the weight of
        # the new rank, never a raw model probability mixed with an RRF score.
        return [dict(head[i], rerank_score=scores[i], rrf_rank=i + 1,
                     rank_weight=head[j]["score"]) for j, i in enumerate(order)] + hits[POOL:]


@contextmanager
def using(lib, backend):
    original = lib.cloud
    lib.cloud = backend
    try:
        yield
    finally:
        lib.cloud = original


def compare(lib, client, rerank=False):
    """Re-use each question vector and candidate response while comparing both ranking policies."""
    cloud = QwenVectors(lib, client)
    cases = lib.db.execute("SELECT name,suite,question,targets FROM cases ORDER BY suite,name").fetchall()
    if not cases:
        raise CloudError("当前库没有可复核的写作题。")
    for _, _, q, _ in cases:
        check_input(q)
    totals = {}
    changes = []
    for name, suite, q, targets in cases:
        qwen = Search(cloud, client, rerank)
        # Apply the same eligibility rules even if private local notes are added later.
        variants = [("BGE", Search(lib.vectors, client)), ("Qwen", Search(cloud, client))]
        if rerank:
            variants.extend([("BGE+重排", Search(lib.vectors, client, True)), ("Qwen+重排", qwen)])
        field = "uid" if suite == "开发" else "paper"
        with request():
            for strategy in ("diverse", "relevance"):
                ranks = {}
                for label, backend in variants:
                    with using(lib, backend):
                        hits = lib.search(q, top=3, rank_by=strategy)
                    pos = next((i for i, hit in enumerate(hits, 1) if hit[field] in targets.split()), 0)
                    ranks[label] = pos or None
                    dest = totals.setdefault(strategy, {}).setdefault(label, {})
                    row = dest.setdefault(suite, {"题数": 0, "首条": 0, "前三": 0, "未命中": []})
                    row["题数"] += 1
                    row["首条"] += int(pos == 1)
                    row["前三"] += int(bool(pos))
                    if not pos:
                        row["未命中"].append(name)
                if len(set(ranks.values())) > 1:
                    changes.append({"题号": name, "分组": suite, "排序": strategy, "目标名次": ranks})
    return {"主库版本": lib.version, "分组": dict(Counter(row[1] for row in cases)),
            "重排候选上限": POOL if rerank else 0, "策略": totals, "变化": changes,
            "用量": dict(client.usage), "说明": "开发题按条目，验证题按论文。未命中记为 null。各策略使用同一批问题，不改变默认设置。"}
