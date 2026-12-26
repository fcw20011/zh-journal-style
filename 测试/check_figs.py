"""Pre-specified retrieval evaluation. Each query scores at most once."""

import argparse
import csv
import json
import sys
import hashlib
import collections
from contextlib import closing
from pathlib import Path


def validate(testset, ids, cases):
    number = collections.Counter(x["group"] for x in testset)
    assert number == {"图解": 12, "目录": 12, "无匹配": 6}, number
    assert len({x["q"] for x in testset}) == len({x["id"] for x in testset}) == 30
    banned = {
        "R36",
        "R23",
        "R31",
        "R16",
        "R07",
        "Pf43060ff63f54783",
        "P6036e8d045e9b9f3",
        "Pce881e6b1980a3ce",
    }
    for x in testset:
        ok = {tuple(k) for k in x["accept"]}
        assert ok <= ids and not {p for p, n in ok} & banned
        assert bool(ok) == (x["group"] != "无匹配")
        if x["group"] == "图解":
            assert ok & cases
        if x["group"] == "目录":
            assert ok - cases


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root", type=Path)
    ap.add_argument("--skill", type=Path)
    ap.add_argument("--questions", type=Path, default=Path(__file__).with_name("查图留出题.json"))
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--only", choices=["all", "exact", "spoken", "validate"], default="all")
    ap.add_argument("--gate", action="store_true", help="按冻结的第 3 版同题基线执行完整验收")
    args = ap.parse_args()
    if not __debug__:
        ap.error("评测时请勿使用 -O")
    if args.gate and args.only != "all":
        ap.error("正式验收必须执行全部分组")
    sys.path.insert(0, str((args.skill or args.root / "zh-journal-style") / "scripts"))
    from collection import Collection
    from figures import figures, INDEX, CAPTION
    from readings import published
    from casebook import related_plots

    normalize = lambda s: " ".join(s.casefold().split())

    def score(result, keys):
        items = [(h["编号"], h["图号"]) for h in result["结果"]]
        return {"命中名次": next((i for i, v in enumerate(items, 1) if v in keys), None), "候选": items}

    report, details = {}, {}

    def add(k, id, a):
        z = report.setdefault(k, dict(total=0, top1=0, top3=0, empty=0))
        z["total"] += 1
        z["top1"] += a["命中名次"] == 1
        z["top3"] += bool(a["命中名次"] and a["命中名次"] <= 3)
        z["empty"] += not a["候选"]
        details.setdefault(k, {})[id] = a

    with closing(Collection(args.root)) as lib:
        cases = {(r["paper"], r["visual"]["number"]) for r in published(lib, "图解")}
        with INDEX.open(encoding="utf-8-sig") as f:
            rows = {(r["库内编号"], int(r["图号"])): r[CAPTION] for r in csv.DictReader(f)}
        assert len(rows) == 396 and len(cases) == 52
        questions = json.loads(args.questions.read_text("utf-8-sig"))
        validate(questions, set(rows), cases)
        trial = hashlib.sha256(args.questions.read_bytes()).hexdigest()
        if args.questions.name == "查图留出题.json":
            devfile = Path(__file__).with_name("查图开发题.json")
            assert trial == "5f58e63a8bc4792d3a53e846b4d5ba407dea696fb181bd55d1e31a2c057dcf46"
            assert (
                hashlib.sha256(devfile.read_bytes()).hexdigest()
                == "6774a9697dfe52f8639de6484bb84206810b379da0ce2cb54cc988fc07755605"
            )
            dev = json.loads(devfile.read_text("utf-8-sig"))
            used = {p for x in dev for p, _ in x["accept"]}
            assert not used & {p for x in questions for p, _ in x["accept"]}
        if args.only in ("spoken", "all"):
            for x in questions:
                add(
                    x["group"],
                    x["id"],
                    score(related_plots(lib, x["q"], top=3), set(map(tuple, x["accept"]))),
                )
        if args.only in ("exact", "all"):
            counts = collections.Counter(map(normalize, rows.values()))
            for k, q in rows.items():
                key = f"{k[0]}/{k[1]}"
                add("图号", key, score(figures(lib, paper=k[0], number=k[1], top=3), {k}))
                if k in cases or not normalize(q) or counts[normalize(q)] != 1:
                    continue
                add("唯一图题", key, score(figures(lib, q, top=3), {k}))
        print(trial, report, flush=True)
        with args.out.open("x", encoding="utf-8") as f:
            json.dump(
                {"题集指纹": trial, "主库版本": lib.version, "分组": report, "逐题": details},
                f,
                ensure_ascii=False,
                indent=2,
            )

        if args.gate:
            f = Path(__file__).with_name("第4版验收") / "查图-第3版.json"
            old = json.loads(f.read_text("utf8"))
            if old["题集指纹"] != trial:
                ap.error("两次评测的题集不同")
            gain = [report[k]["top3"] - old["分组"][k]["top3"] for k in ("图解", "目录")]
            ok = (
                report["图号"]["top1"] == report["图号"]["total"] == 396
                and report["唯一图题"]["top1"] == report["唯一图题"]["total"] == 342
                and min(gain) >= 0
                and sum(gain) >= 3
                and report["无匹配"]["empty"] == 6
            )
            if not ok:
                raise SystemExit("查图验收未通过，保留逐题报告复核。")
            print("查图验收通过，口语问题前三命中净增", sum(gain))


if __name__ == "__main__":
    main()
