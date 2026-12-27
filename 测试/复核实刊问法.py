"""Replay the two fixed language probes. Do not grade unseen figures by similarity."""
from argparse import ArgumentParser
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sys


def main():
    parser = ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("请另指定一个尚未使用的输出文件名")
    sys.path.insert(0, str(args.root.resolve() / "zh-journal-style/scripts"))
    from casebook import examples, related_plots
    from collection import Collection
    import link_index

    here = Path(__file__).resolve().parent / "第5版验收"
    groups = [
        ("第一组中途复测.json", "第一组预先判据.md",
         "ddaaea6c3679d4a2fb38250b237dde594e41fe86f50d78a6e560a78f7884274d"),
        ("第二组首次.json", "第二组预先判据.md",
         "b00fa014c25cc4f0b6a24acee2e822c44bedf69fb2b5d1e8ea0b824c41c8d9d2"),
    ]
    report = {}
    with closing(Collection(args.root.resolve())) as lib:
        active, key = link_index.active(lib)
        if not active:
            parser.error(key)
        for source, original, digest in groups:
            document = (here / original).read_bytes()
            if hashlib.sha256(document).hexdigest() != digest:
                raise ValueError("原题文件已变化 " + original)
            text = document.decode("utf-8-sig")
            for item in json.loads((here / source).read_text("utf-8-sig"))["questions"]:
                idx, q = item["id"], item["question"]
                if f"|{idx}|{q}|" not in text or idx in report:
                    raise ValueError("原题文字不符或重复 " + idx)
                if "results" in item:
                    answer = related_plots(lib, q, top=3)
                    report[idx] = {"图": [[h["编号"], h["图号"]] for h in answer["结果"]]}
                else:
                    answer = examples(lib, q, top=3, section="实验")
                    report[idx] = {key: [r["编号"] for r in answer[key]]
                                   for key in ("写作笔记", "同章节原文")}
                    report[idx]["主张回查"] = [r["编号"] for r in answer["主张回查"]["结果"]]
        if len(report) != 30 or link_index.active(lib)[1] != key:
            raise ValueError("题目数量或批次在复核中发生变化")
    with args.out.open("x", encoding="utf-8", newline="\n") as out:
        json.dump({"批次": key, "逐题": report}, out, indent=2, ensure_ascii=False)
        out.write("\n")
    print("已复查", len(report), "题。需按预先判据看图、条件和原文，未见过的例证不自动评分。")


if __name__ == "__main__":
    main()
