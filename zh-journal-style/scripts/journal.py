"""Local command line entry point for the zh-journal-style skill."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import sys

import qwen_cli
from corpus import CONTEXT, where
from figures import figures
from ingest import JOURNAL, RESEARCH, TYPES, KINDS
from lint import lint_draft
from evidence import outline, evidence, review
from revision_check import read_text, recheck, style, bibliography, bind_data, draft_diff


def default_root():
    if os.environ.get("ZH_JOURNAL_HOME"):
        return Path(os.environ["ZH_JOURNAL_HOME"])
    base = Path(__file__).resolve().parents[2]
    if (base / "信息安全学报").is_dir():
        return base
    return Path.home() / "Desktop" / "Shop" / "期刊写作库"


def emit(value, output=None):
    content = json.dumps(value, ensure_ascii=False, indent=2)
    if output is None:
        print(content)
    else:
        with output.open("x", encoding="utf-8", newline="\n") as f:
            f.write(content + "\n")
        print("已保存", output)


def add_draft_commands(sub):
    for command, tip in (("outline","列出章节与引用位置"), ("evidence","定位主张、图表、引用及条件"),
                         ("review","生成含底稿指纹的复核清单"), ("style","从指定的作者样稿统计写作习惯"),
                         ("recheck","逐项比对改前、改后及原审稿意见")):
        action = sub.add_parser(command, help=tip)
        action.add_argument("--out", type=Path, help="另存 UTF-8 JSON，拒绝覆盖已有文件")
        if command == "style":
            action.add_argument("samples", type=Path, nargs="+")
        elif command == "recheck":
            action.add_argument("before", type=Path)
            action.add_argument("after", type=Path)
            action.add_argument("--issues", type=Path, help="与底稿对应的 review JSON")
        else:
            action.add_argument("draft", type=Path)
        if command in ("outline", "evidence"):
            action.add_argument("--parts", type=Path, nargs="+", default=[],
                                help="另行指定需要联查的子文件，按论文顺序列出")
        if command == "evidence":
            action.add_argument("--bib", type=Path, help="核对明确指定的 BibTeX 文件中的引用键")
            action.add_argument("--data", type=Path, help="用于核对主文件的 CSV，与 --links 一起使用")
            action.add_argument("--links", type=Path, help="稿件原句和 CSV 记录的显式绑定 JSON")


def draft_command(args):
    if args.cmd == "style":
        return style(args.samples)
    if args.cmd == "recheck":
        return recheck(args.before, args.after, args.issues)
    if args.cmd == "evidence":
        if bool(args.data) != bool(args.links):
            raise ValueError("--data 与 --links 需同时提供")
        data = evidence(args.draft, args.parts)
        if args.bib:
            bibliography(data, args.bib)
        if args.data:
            data["原始数据核对"] = bind_data(args.draft, args.data, args.links)
        return data
    if args.cmd == "review":
        result = review(args.draft)
        result["体例线索"] = lint_draft(args.draft)
        return result
    return outline(args.draft, args.parts)


def main():
    parser = argparse.ArgumentParser(description="中文研究型论文的本地写作检索与校对")
    parser.add_argument("--root", type=Path, default=default_root(), help="期刊写作库目录")
    parser.add_argument("--baseline", action="store_true", help="仅读旧版基准库")
    sub = parser.add_subparsers(dest="cmd", required=True)
    add_draft_commands(sub)
    import workflows
    workflows.register(sub)
    learn = sub.add_parser("learn", help="列出研究型论文的阅读线索，不改动库")
    learn.add_argument("--paper", help="展开一篇的章节、语言和实验线索")
    learn.add_argument("--out", type=Path)
    learn.add_argument("--pending", action="store_true", help="列出尚缺结构笔记的在库研究论文及待核候选")
    enrich = sub.add_parser("enrich",help="将已核实的实刊章节、图表和实验对读增量写入当前版本")
    enrich.add_argument("--dry-run",action="store_true",help="核对文献指纹、来源与待加数量，不写入")
    sub.add_parser("coverage",help="分开统计结构笔记覆盖和图表选例")
    chain = sub.add_parser("chain",help="按同篇问题、方法、证据与结论对读")
    chain.add_argument("paper")
    chain.add_argument("--claim", help="仅核对指定主张，如 C03")
    chain.add_argument("--target", help="按图表号筛选主张，如 表12")
    chain.add_argument("--question",default="",help="在同篇已核主张中检索")
    idx = sub.add_parser("links", help="构建、核验或回退第 5 版图表与原文关联索引")
    commands = idx.add_mutually_exclusive_group()
    commands.add_argument("--build", action="store_true", help="构建新批次，默认复用未变论文")
    commands.add_argument("--use", metavar="批次号", help="核验后原子切换，亦可回退")
    commands.add_argument("--verify", action="store_true", help="核验所有原件、依赖和关联")
    commands.add_argument("--list", action="store_true", help="列出本地关联批次")
    commands.add_argument("--disable", action="store_true", help="只停用关联索引，保留旧批次")
    idx.add_argument("--fresh", action="store_true", help="与 --build 合用，重新解析全部原件")
    idx.add_argument("--out", type=Path)
    trace = sub.add_parser("trace", help="由图表、原文片段或主张回读同篇原页与完整段落")
    trace.add_argument("paper", help="在库研究论文编号")
    start = trace.add_mutually_exclusive_group()
    start.add_argument("--target", help="如 图7 或 表12")
    start.add_argument("--claim", help="如 C03")
    start.add_argument("--uid", help="原文片段编号")
    trace.add_argument("--out", type=Path)
    extra=sub.add_parser("enhance",help="独立构建、核验、切换或停用第 4 版增强批次")
    ops=extra.add_mutually_exclusive_group()
    ops.add_argument("--build",action="store_true",help="仅构建，验收后再切换")
    ops.add_argument("--use",metavar="批次",help="复核后切换，相同资料可回退至旧批次")
    ops.add_argument("--verify",action="store_true",help="完整核验当前批次")
    ops.add_argument("--disable",action="store_true",help="停用增强材料，保留历史")
    ops.add_argument("--list",action="store_true",help="列出本地增强批次")
    extra.add_argument("--text-only",action="store_true",help="只构建已核关系与目录")
    extra.add_argument("--approved",type=Path,help="显式提供已核增量图表全量 JSON")
    extra.add_argument("--out",type=Path)
    table = sub.add_parser("tables",help="检索已核对原页的三线表与对应正文")
    table.add_argument("query",nargs="?",default="")
    table.add_argument("--paper")
    table.add_argument("--number",type=int)
    table.add_argument("--top",type=int,choices=range(1,21),default=3,metavar="1..20")
    table.add_argument("--mode",choices=("hybrid","bm25"),default="hybrid")
    pref = sub.add_parser("profile",help="查看作者偏好或按明确要求登记与停用一条本地偏好")
    pg=pref.add_mutually_exclusive_group()
    pg.add_argument("--preview",type=Path,help="查看偏好候选，不保存")
    pg.add_argument("--query",help="查看本次问题会采用的规则及原因")
    pref.add_argument("--project",help="显式指定稿件代号")
    pref.add_argument("--skip-pref",action="append",default=[],help="本次排除的规则编号，可重复")
    pg.add_argument("--accept",type=Path,help="录入作者明确确认的单条 JSON")
    pg.add_argument("--retire",metavar="ID",help="停用本地偏好编号")
    example = sub.add_parser("examples", help="分栏检索写作笔记、实验对读、原文和配图")
    example.add_argument("query")
    example.add_argument("--brief", action="store_true", help="精简展示，保留原文定位、主张条件、风险和待核提示")
    example.add_argument("--purpose", choices=("edit", "answer", "survey"), default="edit",
                         help="改稿、单点答疑、跨论文归纳")
    example.add_argument("--section", choices=(*CONTEXT, "其他正文"))
    example.add_argument("--paper")
    example.add_argument("--project",help="稿件代号，仅匹配已确认的本稿要求")
    example.add_argument("--skip-pref",action="append",default=[],help="只在本次排除某项偏好，可重复")
    example.add_argument("--mode", choices=("hybrid","bm25"), default="hybrid")
    example.add_argument("--top",type=int,choices=range(1,11),default=3,metavar="1..10")
    sub.add_parser("evaluate", help="对照排名策略、案例定位、图文检索和改稿保真样例")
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
    find.add_argument("--kind", choices=(*KINDS, "观察"), default="笔记", help="笔记检索通用指导。全部笔记联查章节、实验案例及图表。结构包括所有结构笔记")
    find.add_argument("--section", choices=(*CONTEXT, "其他正文"))
    find.add_argument("--paper", help="如 R17")
    find.add_argument("--move", help="写作功能，如 比较基准")
    find.add_argument("--mode", choices=("hybrid", "vector", "bm25"), default="hybrid",
                      help="三路混合，或单独查看两路向量、关键词匹配")
    find.add_argument("--top", type=int, default=3, choices=range(1,21), metavar="1..20")
    find.add_argument("--rank", choices=("diverse","relevance"), default="diverse",
                      help="跨论文优先或相关性优先，默认保持旧版顺序")
    find.add_argument("--json", action="store_true")
    fig = sub.add_parser("figures", help="按图题、图形、内容或精读笔记查询在库研究型配图")
    fig.add_argument("query", nargs="?", default="", help="空格分隔多个关键词，须全部命中")
    fig.add_argument("--paper", help="论文编号，如 R23")
    fig.add_argument("--number", type=int, help="图号，如 8")
    fig.add_argument("--intent", action="store_true", help="将绘图问题展开为图形和特征词，联查同篇提图段落")
    fig.add_argument("--locate",action="store_true",help="指定论文与图号后，另算图界候选，已核预览自动随结果返回")
    fig.add_argument("--mode", choices=("hybrid", "bm25"), default="hybrid", help="意图检索使用混合或纯关键词")
    fig.add_argument("--cases", action="store_true", help="只看带原图解读和迁移建议的例图")
    fig.add_argument("--top", type=int, default=3, choices=range(1, 21), metavar="1..20")
    fig.add_argument("--offset", type=int, default=0, help="跳过前 N 幅匹配图")
    show = sub.add_parser("show", help="展开单条记录及相邻的已入库片段")
    show.add_argument("uid")
    check = sub.add_parser("check", help="检查 UTF-8 稿件的数字、单位、阈值、引用变化与局部复用")
    check.add_argument("before", type=Path)
    check.add_argument("after", type=Path)
    check.add_argument("--offline",action="store_true",help="仅用标准库比较两稿，不查语料重合")
    lint = sub.add_parser("lint", help="对单篇 UTF-8 稿件做中文期刊体例快检（标题、公式称谓、结论篇幅、引用与术语）")
    lint.add_argument("draft", type=Path)
    lint.add_argument("--out", type=Path, help="另存 UTF-8 JSON，拒绝覆盖已有文件")
    qwen_cli.register(sub, (find, example, table, fig))
    args = parser.parse_args()
    if args.cmd == "cloud":
        emit(qwen_cli.run(args))
        return
    qwen_cli.validate_args(args)
    if args.cmd in workflows.V6:
        if args.baseline:
            parser.error("第 6 版工具不读取旧基准，不支持 --baseline")
        if args.out and args.out.exists():
            raise ValueError("输出文件已存在，请使用新文件名")
        emit(workflows.run(args, sub.choices), args.out)
        return
    if args.cmd in ("outline","evidence","review","style","recheck"):
        emit(draft_command(args), args.out)
        return
    if args.cmd == "check" and args.offline:
        emit({**draft_diff(read_text(args.before), read_text(args.after)),
              "范围":"未查语料重合。仅比较数字、引用和局部显式上下文，需回查证据。"})
        return
    if args.cmd == "profile":
        from preferences import update_profile,profile,propose
        if args.preview:
            emit(propose(args.preview))
        elif args.query is not None:
            from writing_query import route,scopes_for
            from casebook import plot_query
            t,_=route(args.query)
            emit(profile(args.root.resolve(),scopes_for(args.query,t,any(plot_query(args.query))),
                         query=args.query,project=args.project,disabled=args.skip_pref))
        elif args.project or args.skip_pref:
            pref.error("查询筛选请指定 --query")
        else:
            emit(update_profile(args.root.resolve(),args.accept,args.retire))
        return
    if args.cmd == "lint":
        emit(lint_draft(args.draft), args.out)
        return
    from collection import Collection, filename
    from releases import initialize, history, sync, switch, evaluate, edit_rule
    from retrieval import Library, build
    root = args.root.resolve()
    if not root.is_dir():
        raise ValueError("未找到写作库目录，请在子命令之前指定 --root")
    if args.cmd == "figures":
        if args.baseline or not filename(root).is_file():
            raise ValueError("查图需要增量写作库，请指定 --root 并去掉 --baseline。离线选图可读 references/figures.md")
        if args.locate and (not args.paper or not args.number or args.intent or args.offset):
            fig.error("--locate 需要 --paper 和 --number，不能同时按意图查询或分页")
        if args.intent and args.offset:
            fig.error("--intent 不支持分页，精确关键词分页请去掉 --intent")
        if args.offset < 0 or (args.number is not None and args.number < 1):
            fig.error("图号须为正数，跳过的数量须为非负数")
    if args.baseline and args.cmd not in ("status", "search", "show", "check"):
        raise ValueError("--baseline 仅支持只读命令")
    if args.cmd == "enrich":
        from readings import enrich as apply_readings
        if not filename(root).is_file():
            raise ValueError("需已有增量库，未创建索引")
        emit(apply_readings(root,dry_run=args.dry_run))
        return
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
    if qwen_cli.online(args) and not use_collection:
        raise ValueError("千问查询需要增量库，不能使用旧基准。")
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
            info=lib.summary() if use_collection and args.quick else lib.verify()
            if use_collection:
                from supplement import describe,active,verify
                pack,key=active(lib)
                info["增强"]=describe(lib,pack,key) if args.quick or not pack else verify(lib,key)
                import link_index
                info["关联索引"] = link_index.status(lib, full=not args.quick)
            emit(info)
        elif args.cmd == "links":
            import link_index as idx5
            if args.fresh and not args.build:
                idx.error("--fresh 仅用于 --build")
            if args.build:
                report = idx5.build(lib, fresh=args.fresh)
            elif args.use is not None or args.disable:
                report = idx5.switch(lib, args.use)
            elif args.list:
                folder = idx5.home(lib)
                report = {"本地批次": [x.name for x in sorted(folder.iterdir())
                                  if x.is_dir() and idx5.v4.HEX.fullmatch(x.name)] if folder.exists() else []}
            elif args.verify:
                index, key = idx5.active(lib)
                if not index:
                    raise ValueError(key)
                report = idx5.verify(lib, key)
            else:
                report = idx5.status(lib)
            emit(report, args.out)
        elif args.cmd == "trace":
            from reading_graph import trace as inspect_trace
            emit(inspect_trace(lib, args.paper, target=args.target, claim=args.claim, uid=args.uid), args.out)
        elif args.cmd == "history":
            emit(history(lib))
        elif args.cmd == "audit":
            emit({"状态": lib.verify(), "本次检索回归": evaluate(lib)})
        elif args.cmd == "list":
            fields = ("id","journal","type","file","path","pages","records","source")
            emit([{key:d[key] for key in fields} for d in lib.documents(args.journal, args.paper_type)])
        elif args.cmd == "learn":
            from casebook import learn
            if args.pending:
                from readings import pending_notes
                emit(pending_notes(lib,{args.paper} if args.paper else None),args.out)
            else:
                emit(learn(lib, args.paper), args.out)
        elif args.cmd == "tables":
            from writing_query import table_search
            from casebook import writing_hints
            if args.number is not None and args.number < 1:
                table.error("表号须为正数")
            emit(qwen_cli.query(args, lib, lambda: table_search(
                lib, args.query, args.paper, args.top, args.mode, args.number, writing_hints(args.query))))
        elif args.cmd == "chain":
            from readings import trail
            emit(trail(lib,args.paper,claim=args.claim,question=args.question,target=args.target))
        elif args.cmd == "enhance":
            import supplement as v4
            if (args.text_only or args.approved) and not args.build:
                extra.error("--text-only 和 --approved 仅用于构建")
            if args.build:
                report=v4.build(lib,text_only=args.text_only,approved=args.approved)
            elif args.use or args.disable:
                report=v4.switch(lib,args.use)
            elif args.list:
                folder=v4.home(lib)
                report={"本地批次":[x.name for x in sorted(folder.iterdir()) if x.is_dir() and v4.HEX.fullmatch(x.name)] if folder.exists() else []}
            else:
                pack,key=v4.active(lib)
                if args.verify and not pack:
                    raise ValueError(key)
                report=v4.verify(lib,key) if args.verify else v4.describe(lib,pack,key)
            emit(report,args.out)
        elif args.cmd == "coverage":
            from readings import coverage
            from supplement import describe, active
            import link_index
            emit({**coverage(lib),"增强":describe(lib,*active(lib)), "关联索引":link_index.status(lib)})
        elif args.cmd == "examples":
            from casebook import examples, concise
            result = qwen_cli.query(args, lib, lambda: examples(
                lib, args.query, args.section, args.paper, args.purpose, args.top, args.mode, args.project, args.skip_pref))
            emit(concise(result) if args.brief else result)
        elif args.cmd == "evaluate":
            from evaluation import evaluate_all
            emit(evaluate_all(lib))
        elif args.cmd == "figures" and args.intent:
            from casebook import related_plots
            emit(qwen_cli.query(args, lib, lambda: related_plots(
                lib, args.query, args.paper, args.top, args.number, args.cases, args.mode)))
        elif args.cmd == "figures":
            result=figures(lib, args.query, paper=args.paper, number=args.number, cases=args.cases,
                         top=args.top, offset=args.offset)
            if args.locate:
                from plate_layout import proposed_slices
                for row in result["结果"]:
                    row["自动图界候选"] = proposed_slices(row)
            emit(result)
        elif args.cmd == "features":
            emit(lib.features(args.journal, args.paper_type))
        elif args.cmd == "show":
            result = lib.show(args.uid)
            if use_collection:
                from reading_graph import source_context
                result = source_context(lib, result)
            emit(result)
        elif args.cmd == "search":
            filters = {}
            if use_collection:
                filters = {"journal": args.journal, "paper_type": args.paper_type}
            elif args.journal not in ("全部", JOURNAL) or args.paper_type not in ("全部", RESEARCH):
                raise ValueError("基准库仅含信息安全学报的研究型论文")
            found = qwen_cli.query(args, lib, lambda: lib.search(
                args.query, args.section, args.paper, args.kind, args.move,
                args.top, args.mode, rank_by=args.rank, **filters))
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
            emit({**draft_diff(a,b),
                  "连续16字符匹配数": len(matches), "前10条": matches[:10],
                  "范围": "局部语义提示仅限可配对的显式读数，需人工复核数值归属、条件和推断强度。重合仅查已入库片段和笔记。"})

if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, ValueError, sqlite3.Error) as exc:
        print("未能完成操作。", exc, file=sys.stderr)
        raise SystemExit(2)
