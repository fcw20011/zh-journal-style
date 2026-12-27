"""Command policy. Importing the journal CLI must not initialize vector models or credentials."""
from contextlib import closing
import json
import sys


def register(sub, commands):
    cloud = sub.add_parser("cloud", allow_abbrev=False, help="可选千问索引与模型对比，默认仅查看本地状态")
    actions = cloud.add_subparsers(dest="operation")
    actions.add_parser("status", help="离线查看千问索引的范围与就绪状态")
    actions.add_parser("plan", help="离线统计需编码的去重文本、字符、批次与计划码")
    actions.add_parser("verify", help="离线核验当前研究论文原件和全部千问向量")
    actions.add_parser("build", allow_abbrev=False, help="发送已确认的研究型原文、随库笔记和意图，支持断点续建").add_argument(
        "--confirm", required=True, metavar="计划码", help="cloud plan 给出的本次计划码")
    for action, help_text in (("probe", "联网测试两条虚构文本和一个问题，不读取文献库"),
                              ("evaluate", "向千问发送库内通用测试题，对比本地和云端前三命中")):
        actions.add_parser(action, allow_abbrev=False, help=help_text).add_argument(
            "--rerank", action="store_true", help="同时向千问发送候选文本做重排序")
    for command in commands:
        command.allow_abbrev = False
        command.add_argument("--provider", choices=("local", "qwen"), default="local",
                             help="默认本地 BGE。qwen 把问题送到千问并只查独立千问索引")
        command.add_argument("--rerank", action="store_true",
                             help="联网重排。发送问题和每路最多 12 条研究型候选正文及意图")
        command.add_argument("--fallback-local", action="store_true",
                             help="千问不可用时整次改用本地检索，原因输出至标准错误")


def online(args):
    return getattr(args, "provider", "local") == "qwen" or getattr(args, "rerank", False)


def validate_args(args):
    if getattr(args, "fallback_local", False) and not online(args):
        raise ValueError("--fallback-local 仅用于显式千问查询。")
    if not online(args):
        return
    if args.baseline:
        raise ValueError("旧基准库不支持千问查询。")
    if args.cmd == "figures" and not args.intent:
        raise ValueError("查图只在 --intent 意图检索时可选千问。")
    if args.cmd == "tables" and (not args.query.strip() or (args.paper and args.number is not None)):
        raise ValueError("表格直查不需要千问。请去掉联网参数或改为按问题查表。")
    if args.provider == "qwen" and args.mode == "bm25":
        raise ValueError("纯关键词检索不使用云端向量。可单独选择 --rerank。")


def run(args):
    if args.baseline:
        raise ValueError("千问索引仅用于增量工作库。")
    from qwen_client import Client, CloudError, probe
    from qwen_index import build, status
    from collection import Collection, filename

    try:
        with closing(Client()) as client:
            if args.operation == "probe":
                return probe(client, args.rerank)
            root = args.root.resolve()
            if not filename(root).is_file():
                raise ValueError("缺少主库，请指定 --root。")
            if args.operation == "build":
                def progress(n, total, usage):
                    if n == total or n % 400 == 0:
                        print(f"已保存 {n}/{total} 条新向量。", file=sys.stderr, flush=True)
                return build(root, client, args.confirm, progress)
            with closing(Collection(root)) as lib:
                if args.operation == "evaluate":
                    from qwen_search import compare
                    return compare(lib, client, args.rerank)
                return status(lib, full=args.operation == "verify")
    except CloudError as exc:
        raise ValueError(str(exc)) from None


def query(args, lib, lookup):
    if not online(args):
        return lookup()
    from qwen_client import Client, CloudError, check_input, RERANK, MODEL
    from qwen_search import Search, using
    from qwen_index import QwenVectors, FILTER

    if args.cmd == "search" and (args.journal, args.paper_type) != FILTER:
        raise ValueError("千问只查《信息安全学报》研究型学习集。")
    try:
        check_input(args.query)
        with closing(Client()) as client:
            vectors = QwenVectors(lib, client) if args.provider == "qwen" else lib.vectors
            with using(lib, Search(vectors, client, args.rerank)):
                result = lookup()
            # Preserve stdout contracts, including the JSON array returned by search.
            print(json.dumps({"检索": MODEL if args.provider == "qwen" else args.mode,
                              "重排": RERANK if args.rerank else None,
                              "用量": client.usage}, ensure_ascii=False), file=sys.stderr)
            return result
    except CloudError as exc:
        if not args.fallback_local:
            raise ValueError(str(exc)) from None
        print(f"本次查询已完全改用本地检索。原因为 {exc}", file=sys.stderr)
        return lookup()
