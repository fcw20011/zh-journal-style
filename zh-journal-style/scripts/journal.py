"""Local command line entry point for the zh-journal-style skill."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import sys

from corpus import CONTEXT, where
from retrieval import Library, KINDS, build, changes, measurement_changes


def default_root():
    if os.environ.get("ZH_JOURNAL_HOME"):
        return Path(os.environ["ZH_JOURNAL_HOME"])
    base = Path(__file__).resolve().parents[2]
    if (base / "信息安全学报").is_dir():
        return base
    return Path.home() / "Desktop" / "Shop" / "期刊写作库"


def emit(value):
    print(json.dumps(value, ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(description="中文研究型论文的本地写作检索与校对")
    parser.add_argument("--root", type=Path, default=default_root(), help="期刊写作库目录")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build", help="核对分组并从学习集重建本地索引")
    sub.add_parser("status", help="核对原件哈希、分组、数据库及两组向量")
    find = sub.add_parser("search", help="检索写法或原文片段")
    find.add_argument("query")
    find.add_argument("--kind", choices=KINDS, default="笔记", help="笔记包含结构、精读、证据和规则")
    find.add_argument("--section", choices=tuple(CONTEXT))
    find.add_argument("--paper", help="如 R17")
    find.add_argument("--move", help="写作功能，如 比较基准")
    find.add_argument("--mode", choices=("hybrid", "vector", "bm25"), default="hybrid",
                      help="三路混合，或单独查看两路向量、关键词匹配")
    find.add_argument("--top", type=int, default=3, choices=range(1,21), metavar="1..20")
    find.add_argument("--json", action="store_true")
    show = sub.add_parser("show", help="展开单条记录及相邻的已入库片段")
    show.add_argument("uid")
    check = sub.add_parser("check", help="检查 UTF-8 稿件的数字、单位、阈值、引用变化与局部复用")
    check.add_argument("before", type=Path)
    check.add_argument("after", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    if not where(root)[1].is_dir():
        raise ValueError("未找到期刊写作库，请在子命令前指定 --root。")
    if args.cmd == "build":
        meta = build(root)
        emit({"完成": meta["size"], "类型": meta["kinds"], "向量维数":meta["dims"]})
        return
    with closing(Library(root)) as lib:
        if args.cmd == "status":
            emit(lib.verify())
        elif args.cmd == "show":
            emit(lib.show(args.uid))
        elif args.cmd == "search":
            found = lib.search(args.query, args.section, args.paper, args.kind, args.move, args.top, args.mode)
            if args.json:
                emit(found)
            elif not found:
                print("本次筛选没有命中。可先取消章节限制，再核对写作意图。")
            else:
                for r in found:
                    print(r["source"])
                    print(r["logic"])
                    print(r["text"], "\n")
        elif args.cmd == "check":
            a, b = [f.read_text(encoding="utf-8-sig") for f in (args.before, args.after)]
            matches = lib.overlap(b)
            emit({"数字及引用变化": changes(a,b), "单位及阈值待复核": measurement_changes(a,b),
                  "连续16字符匹配数": len(matches), "前10条": matches[:10],
                  "范围": "只提示常见单位或阈值写法的变化。需人工复核数值归属、条件和推断强度。重合仅查已入库片段和笔记。"})

if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, ValueError, sqlite3.Error) as exc:
        print("未能完成操作。", exc, file=sys.stderr)
        raise SystemExit(2)
