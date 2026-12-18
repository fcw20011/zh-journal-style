"""Read-only parity check against the frozen V1 database on the local machine."""
from contextlib import closing
import json
from pathlib import Path
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"zh-journal-style/scripts"))
from collection import Collection, ACTIVE
from corpus import where
from retrieval import Library
from vectors import DIMS


def check(root):
    with closing(Library(root)) as original, closing(Collection(root)) as live:
        status = live.verify()
        arrays = {name: np.frombuffer(blob, np.float32).reshape(-1, DIMS)
                  for name, blob in original.db.execute("SELECT name,value FROM vectors")}
        count = 0
        sql = """SELECT u.n,u.data,a.value,b.value """ + ACTIVE + """
                 JOIN embeddings a ON u.content_id=a.id JOIN embeddings b ON u.intent_id=b.id
                 WHERE d.baseline=1 AND u.manual=0 ORDER BY u.n"""
        for n, data, content, intent in live.db.execute(sql):
            if json.loads(data) != original.units[n]:
                raise ValueError(f"基准记录 {n} 不一致")
            if content != arrays["text"][n-1].tobytes() or intent != arrays["logic"][n-1].tobytes():
                raise ValueError(f"基准向量 {n} 不一致")
            count += 1
        if count != len(original.units):
            raise ValueError("基准记录数量不一致")
        report = {"版本": live.version, "逐条一致": count, "向量逐字节一致": 2*count,
                  "当前论文数": status["分组"]["study"]}
        if live.version == 1:
            cases = json.loads((where(root)[1]/"检索验证.json").read_text("utf-8-sig"))["results"]
            for probe in cases:
                hits = live.search(probe["query"], mode=probe["mode"])
                if [r["uid"] for r in hits] != [r["uid"] for r in probe["results"]]:
                    raise ValueError("初始版前三结果不同 " + probe["query"])
            report["三种检索模式的结果一致"] = len(cases)
        return report


if __name__ == "__main__":
    print(json.dumps(check(ROOT), ensure_ascii=False, indent=2))
