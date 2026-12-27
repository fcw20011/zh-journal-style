"""Paired warm and optional fresh-process runs. Compare the entire answer, including order."""
from argparse import ArgumentParser
from contextlib import closing
from pathlib import Path
import hashlib
import json
import os
import subprocess
import statistics
import sys
from time import perf_counter
from unittest.mock import patch

QUESTIONS = [
    ("架构图", "架构图文字太多，怎么用图标减字？"),
    ("消融", "消融表里每组结果都要写吗？"),
    ("结论", "语音论文的结论怎么写才不照抄摘要里的结果？"),
    ("证据", "参数量和计算量更少，能说运行更快吗？"),
    ("分母", "统计对象从语句变成帧，怎样交代分母和成功条件？"),
    ("复合", "先修改方法框架图，再检查消融实验中每组读数是否都要写。"),
]


def measure(lib, query, reuse):
    from casebook import examples
    import collection
    from query_scope import query_vector

    encoder = lib.vectors.encoder
    original = encoder.query
    calls = []
    def observe(text):
        calls.append(text)
        return original(text)

    with patch.object(encoder, "query", observe), patch.object(
        collection, "query_vector", query_vector if reuse else lambda model, text: model.query(text)
    ):
        start = perf_counter()
        answer = examples(lib, query)
        cost = round((perf_counter() - start) * 1000, 3)
    return answer, len(calls), cost


def fresh(root, index, reuse):
    # A new process loads every module and opens the collection again. The OS
    # file cache is left intact. Use a common hash seed for both processes.
    cmd = [sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve()), str(root),
           "--child", str(index), str(int(reuse))]
    start = perf_counter()
    p = subprocess.run(cmd, check=True, capture_output=True, encoding="utf8",
                       env={**os.environ, "PYTHONHASHSEED": "0"})
    ms = round(1000 * (perf_counter() - start), 3)
    digest, calls = json.loads(p.stdout)
    return digest, calls, ms


def cold_runs(root):
    pairs = []
    for i, (name, _) in enumerate(QUESTIONS):
        first = bool(i % 2)
        pair = {on: fresh(root, i, on) for on in [first, not first]}
        a, b = pair[False], pair[True]
        pairs.append({"问题": name, "先复用": first, "原计算": a[1], "复用计算": b[1],
                      "原毫秒": a[2], "复用毫秒": b[2], "完整返回相同": a[0] == b[0]})
    return pairs


def main():
    p = ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("--rounds", type=int, default=6)
    p.add_argument("--out", type=Path)
    p.add_argument("--cold", action="store_true", help="另在独立进程中逐对测量，含启动和打开库")
    p.add_argument("--child", type=int, nargs=2, help="内部测量子进程")
    args = p.parse_args()
    if args.child is None and (args.rounds < 1 or args.out is None or args.out.exists()):
        p.error("轮次须为正数，输出文件须为新文件")
    sys.path.insert(0, str(args.root.resolve() / "zh-journal-style/scripts"))
    from collection import Collection
    if args.child is not None:
        idx, use = args.child
        with closing(Collection(args.root.resolve())) as lib:
            result, calls, _ = measure(lib, QUESTIONS[idx][1], bool(use))
        digest = hashlib.sha256(json.dumps(result, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        print(json.dumps([digest, calls]))
        return
    cold = cold_runs(args.root.resolve()) if args.cold else []
    rows = []
    with closing(Collection(args.root.resolve())) as lib:
        for name, q in QUESTIONS:
            for enabled in [False, True]:
                measure(lib, q, enabled)
        for cycle in range(args.rounds):
            for j in range(len(QUESTIONS)):
                i = (cycle + j) % len(QUESTIONS)
                name, q = QUESTIONS[i]
                first = bool((cycle + i) % 2)
                pair = {reuse: measure(lib, q, reuse) for reuse in [first, not first]}
                a, b = pair[False], pair[True]
                rows.append({"轮": cycle+1, "问题": name, "先复用": first,
                             "原计算": a[1], "复用计算": b[1], "原毫秒": a[2], "复用毫秒": b[2],
                             "完整返回相同": a[0] == b[0]})
    summary = {"配对": len(rows), "相同": sum(r["完整返回相同"] for r in rows),
               "更快": sum(r["原毫秒"] > r["复用毫秒"] for r in rows),
               "单轮原计算": sum(r["原计算"] for r in rows[:len(QUESTIONS)]),
               "单轮复用计算": sum(r["复用计算"] for r in rows[:len(QUESTIONS)]),
               "配对节省毫秒中位": round(statistics.median(r["原毫秒"] - r["复用毫秒"] for r in rows),3)}
    if cold:
        summary["新进程配对"] = len(cold)
        summary["新进程相同"] = sum(x["完整返回相同"] for x in cold)
    print(summary)
    with args.out.open("x", encoding="utf8") as f:
        json.dump({"范围": "同一代码与主库，热态 examples，不含启动和生成。只切换请求内查询向量复用。",
                   "题目": dict(QUESTIONS), "汇总": summary, "逐对": rows,
                   "新进程口径": "每次启动独立 Python，含启动和开库，不清系统文件缓存。", "新进程": cold}, f, ensure_ascii=False, indent=2)
    if any(x["复用计算"] != 1 or not x["完整返回相同"] for x in rows + cold):
        raise SystemExit("复核失败，请检查详细记录")


if __name__ == "__main__":
    main()
