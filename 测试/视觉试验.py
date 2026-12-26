"""Paired CPU benchmark for local synthetic sketches. Never use live user drawings here."""

import argparse
import json
import os
import sys
import time
from contextlib import closing
from pathlib import Path
from collections import Counter

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "zh-journal-style/scripts"))
from collection import Collection
from corpus import sha
from supplement import active
from visual_trial import arms, load_model, build_vectors, SPEC, MODEL_SHA


def peak_mib():
    if os.name == "nt":
        import ctypes as c

        class Counters(c.Structure):
            _fields_ = [("cb", c.c_uint32), ("faults", c.c_uint32)] + [
                (f"counter{i}", c.c_size_t) for i in range(8)
            ]

        stat = Counters()
        stat.cb = c.sizeof(stat)
        if not c.windll.psapi.GetProcessMemoryInfo(c.c_void_p(-1), c.byref(stat), stat.cb):
            return None
        return round(stat.counter0 / (1024**2), 2)
    import resource

    return round(
        resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        / (1024**2 if sys.platform == "darwin" else 1024),
        2,
    )


def evaluate(lib, model, index, folder):
    pack, batch = active(lib)
    valid = {(p["paper"], p["number"]) for p in pack["plates"]}
    if len(valid) != 64:
        raise ValueError("评测固定使用 64 幅原页核对样本")
    file = folder / "tasks.json"
    tasks = json.loads(file.read_text("utf-8-sig"))
    assert len(tasks) == len({x["id"] for x in tasks}) == 20
    stamps = {}
    for t in tasks:
        f = (folder / t["file"]).resolve()
        if not f.is_relative_to(folder.resolve()) or not t["q"].strip() or not t["why"].strip():
            raise ValueError("非法夹具路径或缺少适用理由")
        assert t["accept"] and set(map(tuple, t["accept"])) <= valid
        stamps[t["id"]] = sha(f)
    assert len(set(stamps.values())) == 20
    started = time.perf_counter()
    session = load_model(model)
    cold_model = time.perf_counter() - started
    first = tasks[0]
    arms(lib, session, index, first["q"], folder / first["file"])
    cold = time.perf_counter() - started
    times = []
    results = {}
    bygroup = {}
    totals = Counter({"文字": 0, "草图": 0, "联合": 0})
    for repeat in range(3):
        for t in tasks:
            start = time.perf_counter()
            ranked, _ = arms(lib, session, index, t["q"], folder / t["file"])
            times.append(time.perf_counter() - start)
            ranks = {
                a: next((i for i, v in enumerate(cand, 1) if list(v) in t["accept"]), None)
                for a, cand in ranked.items()
            }
            if repeat:
                if results[t["id"]]["前三"] != ranked:
                    raise ValueError("重复排名发生变化")
                continue
            results[t["id"]] = {"名次": ranks, "前三": ranked}
            group = bygroup.setdefault(t["group"], Counter({"分母": 0, "文字": 0, "草图": 0, "联合": 0}))
            group["分母"] += 1
            for arm, rank in ranks.items():
                group[arm] += int(rank is not None)
                totals[arm] += int(rank is not None)
    p95 = sorted(times)[56]
    passed = totals["联合"] >= 14 and totals["联合"] - totals["文字"] >= 3 and p95 <= 3
    return {
        "通过": passed,
        "样本": len(tasks),
        "批次": batch,
        "试题SHA256": sha(file),
        "模型": MODEL_SHA,
        "预处理": SPEC,
        "草图指纹": stamps,
        "前三命中": dict(totals),
        "分组": bygroup,
        "冷启动含首题秒": round(cold, 4),
        "其中模型加载秒": round(cold_model, 4),
        "进程峰值MiB": peak_mib(),
        "权重字节": model.stat().st_size,
        "索引字节": sum(x.stat().st_size for x in index.iterdir() if x.is_file()),
        "热查询次数": len(times),
        "P95秒": round(p95, 4),
        "热查询秒": [round(n, 4) for n in times],
        "逐题": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument("--cases", type=Path, default=BASE / "测试" / "草图夹具")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    with closing(Collection(args.root)) as lib:
        if not args.index.exists():
            build_vectors(lib, load_model(args.model), args.index)
        summary = evaluate(lib, args.model, args.index, args.cases)
    with args.out.open("x", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    print(
        json.dumps(
            {k: v for k, v in summary.items() if k not in ("逐题", "草图指纹", "热查询秒")},
            ensure_ascii=False,
        )
    )
