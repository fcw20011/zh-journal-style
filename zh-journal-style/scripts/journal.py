"""Local command line entry point for the zh-journal-style skill."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import sys

from corpus import CONTEXT, where
from collection import Collection, filename
from figures import figures
from ingest import JOURNAL, RESEARCH, TYPES
from lint import lint_draft
from releases import initialize, history, sync, switch, evaluate, edit_rule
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
    parser.add_argument("--baseline", action="store_true", help="仅读旧版基准库")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build", help="核对分组并从学习集重建本地索引")
    state = sub.add_parser("status", help="核对原件哈希、分组、数据库及两组向量")
    state.add_argument("--quick", action="store_true", help="增量库仅查询版本目录和上次发布指标")
    sub.add_parser("init", help="首用时迁移基准库，或建立空库")
    add = sub.add_parser("sync", help="从待导入目录和旧 PDF 目录增量导入")
    add.add_argument("--dry-run", action="store_true", help="只预览，不写库或归档")
    add.add_argument("--journal", help="覆盖待导入目录中的期刊名")
    add.add_argument("--paper-type", choices=("自动", *TYPES), help="覆盖待导入目录中的类型")
    add.add_argument("--rehash", action="store_true", help="强制重算扫描文件的 SHA-256")
    add.add_argument("--strict", action="store_true", help="有待复核文件或检索回归命中数下降时取消发布")
    sub.add_parser("history", help="版本及其发布时的检索验证结果")
    sub.add_parser("audit", help="复核完整性并重新执行库中的写作问题")
    for cmd, tip in (("rollback", "恢复某一历史版本的成员，保留历史"), ("remove", "从检索中撤回一篇增量论文"),
                     ("restore", "按编号重新启用已导入的论文")):
        action = sub.add_parser(cmd, help=tip)
        action.add_argument("key", type=int if cmd == "rollback" else str)
        action.add_argument("--strict", action="store_true")
    for cmd, tip in (("add-rule", "从 JSON 导入一条经核对的规则"),
                     ("remove-rule", "按编号停用追加的规则")):
        rule = sub.add_parser(cmd, help=tip)
        rule.add_argument("value", type=Path if cmd == "add-rule" else str)
        rule.add_argument("--strict", action="store_true")
    listing = sub.add_parser("list", help="列出当前版本的论文编号与位置")
    stats = sub.add_parser("features", help="按论文统计片段中的写作特征")
    find = sub.add_parser("search", help="检索写法或原文片段")
    for subcmd in (find, listing, stats):
        subcmd.add_argument("--journal", default="全部" if subcmd is listing else JOURNAL,
                            help="精确期刊名或全部，检索默认信息安全学报")
        subcmd.add_argument("--paper-type", choices=(*TYPES, "全部"),
                            default="全部" if subcmd is listing else RESEARCH)
    find.add_argument("query")
    find.add_argument("--kind", choices=(*KINDS, "观察"), default="笔记", help="笔记包括结构、精读、证据、规则和自动观察")
    find.add_argument("--section", choices=(*CONTEXT, "其他正文"))
    find.add_argument("--paper", help="如 R17")
    find.add_argument("--move", help="写作功能，如 比较基准")
    find.add_argument("--mode", choices=("hybrid", "vector", "bm25"), default="hybrid",
                      help="三路混合，或单独查看两路向量、关键词匹配")
    find.add_argument("--top", type=int, default=3, choices=range(1,21), metavar="1..20")
    find.add_argument("--json", action="store_true")
    fig = sub.add_parser("figures", help="按图题、图形、内容或精读笔记查询第 2 版研究型配图")
    fig.add_argument("query", nargs="?", default="", help="空格分隔多个关键词，须全部命中")
    fig.add_argument("--paper", help="论文编号，如 R23")
    fig.add_argument("--number", type=int, help="图号，如 8")
    fig.add_argument("--cases", action="store_true", help="只看带原图解读和迁移建议的例图")
    fig.add_argument("--top", type=int, default=3, choices=range(1, 21), metavar="1..20")
    fig.add_argument("--offset", type=int, default=0, help="跳过前 N 幅匹配图")
    show = sub.add_parser("show", help="展开单条记录及相邻的已入库片段")
    show.add_argument("uid")
    check = sub.add_parser("check", help="检查 UTF-8 稿件的数字、单位、阈值、引用变化与局部复用")
    check.add_argument("before", type=Path)
    check.add_argument("after", type=Path)
    lint = sub.add_parser("lint", help="对单篇 UTF-8 稿件做中文期刊体例快检（标题、公式称谓、结论篇幅、引用与术语）")
    lint.add_argument("draft", type=Path)
    args = parser.parse_args()
    if args.cmd == "lint":
        emit(lint_draft(args.draft))
        return
    root = args.root.resolve()
    if not root.is_dir():
        raise ValueError("未找到写作库目录，请在子命令之前指定 --root")
    if args.cmd == "figures":
        if args.baseline or not filename(root).is_file():
            raise ValueError("查图需要增量写作库，请指定 --root 并去掉 --baseline。离线选图可读 references/figures.md")
        if args.offset < 0 or (args.number is not None and args.number < 1):
            fig.error("图号须为正数，跳过的数量须为非负数")
    if args.baseline and args.cmd not in ("status", "search", "show", "check"):
        raise ValueError("--baseline 仅支持只读命令")
    if args.cmd == "init":
        emit(initialize(root))
        return
    if args.cmd == "sync":
        emit(sync(root, args.journal, args.paper_type, args.dry_run, args.strict, args.rehash))
        return
    if args.cmd in ("add-rule", "remove-rule"):
        emit(edit_rule(root, args.cmd, args.value, args.strict))
        return
    if args.cmd in ("rollback", "remove", "restore"):
        emit(switch(root, args.cmd, args.key, args.strict))
        return
    use_collection = filename(root).is_file() and not args.baseline
    if args.cmd == "build":
        if use_collection:
            raise ValueError("增量库已启用，请用 sync。旧版 build 会重写基准资料，不能用于日常导入。")
        meta = build(root)
        emit({"完成": meta["size"], "类型": meta["kinds"], "向量维数":meta["dims"]})
        return
    if not use_collection and (args.cmd not in ("status","search","show","check") or
                               not where(root)[1].is_dir()):
        raise ValueError("文献索引尚未创建，请先执行 init")
    with closing(Collection(root) if use_collection else Library(root)) as lib:
        if args.cmd == "status":
            emit(lib.summary() if use_collection and args.quick else lib.verify())
        elif args.cmd == "history":
            emit(history(lib))
        elif args.cmd == "audit":
            emit({"状态": lib.verify(), "本次检索回归": evaluate(lib)})
        elif args.cmd == "list":
            fields = ("id","journal","type","file","path","pages","records","source")
            emit([{key:d[key] for key in fields} for d in lib.documents(args.journal, args.paper_type)])
        elif args.cmd == "figures":
            emit(figures(lib, args.query, paper=args.paper, number=args.number, cases=args.cases,
                         top=args.top, offset=args.offset))
        elif args.cmd == "features":
            emit(lib.features(args.journal, args.paper_type))
        elif args.cmd == "show":
            emit(lib.show(args.uid))
        elif args.cmd == "search":
            filters = {}
            if use_collection:
                filters = {"journal": args.journal, "paper_type": args.paper_type}
            elif args.journal not in ("全部", JOURNAL) or args.paper_type not in ("全部", RESEARCH):
                raise ValueError("基准库仅含信息安全学报的研究型论文")
            found = lib.search(args.query, args.section, args.paper, args.kind, args.move,
                               args.top, args.mode, **filters)
            if args.json:
                emit(found)
            elif not found:
                print("本次筛选没有命中。可先取消章节限制，再核对写作意图。")
            else:
                for r in found:
                    print(r["source"])
                    if "pdf" in r:
                        print("原件", root / r["pdf"])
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
