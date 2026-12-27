"""Task routing and lazy dispatch. No corpus, model or outbound call is needed for routing."""

from pathlib import Path
import re

BASE = Path(__file__).resolve().parents[1]
V6 = ("guide", "figcheck", "stats", "argument", "refcheck", "review-pack", "response", "submit")


def manifest():
    try:
        from yaml import safe_load, YAMLError
    except ImportError as exc:
        raise ValueError("模块清单需 PyYAML，请使用写作库的 Python 环境") from exc
    try:
        cfg = safe_load((BASE / "manifest.yaml").read_text("utf-8-sig"))
        if not isinstance(cfg, dict) or not isinstance(cfg.get("modules"), dict) or not cfg["modules"]:
            raise ValueError("缺少模块列表")
        if not isinstance(cfg.get("journals"), dict) or not isinstance(cfg.get("common"), list):
            raise ValueError("期刊或共用规则配置有误")
        for name, role in cfg["modules"].items():
            if (
                not isinstance(role, dict)
                or not isinstance(role.get("refs"), list)
                or not isinstance(role.get("commands"), list)
                or not role.get("title")
                or not isinstance(role.get("match"), str)
                or not role["match"]
            ):
                raise ValueError("模块缺少必要字段 " + str(name))
            try:
                re.compile(role["match"], re.I)
            except re.error as exc:
                raise ValueError("匹配表达式错误 " + str(name)) from exc
        return cfg
    except YAMLError as exc:
        raise ValueError("无法解析 manifest.yaml") from exc


def resource(name):
    path = (BASE / name).resolve()
    if not path.is_relative_to(BASE) or not path.is_file():
        raise ValueError("模块资源不存在或超出技能目录 " + name)
    return path


def module_path(name):
    return "modules/" + name + "/guide.md"


def guide(query="", *, modules=(), journal="信息安全学报", expand=False, check=False, commands=None):
    cfg = manifest()
    items = cfg["modules"]
    files = list(cfg["common"])
    spec = cfg["journals"].get(journal)
    if spec:
        files.append(spec["file"])
    # Split negative clauses before matching. A negative span is never a write permission.
    positive = re.sub(
        r"(?<!是不是)(?<!是否)(?:不用|不要|无需|不需要|不必|(?<![识分区级类特个判性差告辨鉴送甄])别|不做|跳过|暂不|不改|先不)"
        r"[^，,。；;！？\n]*?(?=只(?:要|需|看|查|核|改|审|给|做|写|分析)|仅(?:需|查|看|核|改|给)|但|请|[，,。；;！？\n]|$)",
        "",
        query,
    )
    if modules:
        invalid = set(modules) - set(items)
        if invalid:
            raise ValueError("未识别模块 " + "、".join(sorted(invalid)))
        selected = list(dict.fromkeys(modules))
    else:
        selected = [k for k, v in items.items() if re.search(v["match"], positive, re.I)]
    if check:
        if not items or not cfg.get("version"):
            raise ValueError("缺少技能版本或模块")
        for f in cfg["common"] + [j["file"] for j in cfg["journals"].values()]:
            resource(f)
        for k, entry in items.items():
            for f in [module_path(k)] + entry["refs"]:
                resource(f)
            if commands is not None and set(entry["commands"]) - set(commands):
                raise ValueError("未注册的命令 " + k)
    routes = []
    for key in selected:
        role = items[key]
        primary = module_path(key)
        files.append(primary)
        routes.append(
            {
                "模块": key,
                "用途": role["title"],
                "入口": primary,
                "按需参考": role["refs"],
                "相关命令": role["commands"],
            }
        )
    result = {
        "技能版本": cfg["version"],
        "可选模块": {k: v["title"] for k, v in items.items()},
        "任务": routes,
        "先读": list(dict.fromkeys(files)),
        "期刊": journal,
        "试排栏宽mm": spec["columns_mm"] if spec else [],
        "说明": "仅列出适用规则。当前请求限定操作范围，投稿模板优先。"
        + ("" if selected else "未选择细分模块，可用 --module 明确选择。"),
    }
    if check:
        result["检查"] = "通过"
    if expand:
        result["内容"] = {f: resource(f).read_text("utf-8-sig") for f in result["先读"]}
    return result


def command(sub, name, doc):
    p = sub.add_parser(name, help=doc, description=doc, allow_abbrev=False)
    p.add_argument("--out", type=Path, help="写入新的 UTF-8 JSON 文件，不覆盖已有文件")
    return p


def register(sub):
    p = command(sub, "guide", "按任务查阅第 6 版工作流程")
    p.add_argument("query", nargs="?", default="")
    p.add_argument("--module", action="append", default=[], help="显式选择模块，可重复")
    p.add_argument("--journal", default="信息安全学报")
    p.add_argument("--read", action="store_true", help="展开选中的短指南，不预载延伸阅读")
    p.add_argument("--check", action="store_true", help="核对清单、入口、引用和命令")

    p = command(sub, "figcheck", "按成稿尺寸检查 SVG 或 PDF，附图内减字建议")
    p.add_argument("figure", type=Path)
    p.add_argument("--width-mm", type=float, help="实际排版宽度，不填时读取文件固有宽度")
    p.add_argument("--min-pt", type=float, help="作者或模板要求的最小字号")
    p.add_argument("--label-length", type=int, default=12, help="提示长标签的字数，默认 12，仅作提醒")
    p.add_argument("--kind", choices=("示意图", "数据图"), default="示意图")
    p.add_argument("--like", help="按描述联查实刊画法，需要本地库")
    p.add_argument("--journal", default="信息安全学报", help="用于选择试排参考，与 --like 互不替代")

    p = command(sub, "stats", "按显式统计单位复算 CSV，并可核对稿件读数")
    p.add_argument("data", type=Path)
    p.add_argument("--plan", type=Path, required=True, help="统计口径 JSON")
    p.add_argument("--draft", type=Path, help="核对计划指定行的读数与单位")

    p = command(sub, "argument", "从主张回查同稿方法、结果、例外和证据")
    p.add_argument("draft", type=Path)
    p.add_argument("--map", type=Path, help="作者论证表 JSON，未指定时列出候选")
    p.add_argument("--parts", nargs="+", type=Path, default=[], help="指定其他章节文件")
    p.add_argument("--stats", type=Path, help="统计报告，须与当前稿版本相符")

    p = command(sub, "refcheck", "逐字段核对 BibTeX 和外部书目记录，默认离线")
    p.add_argument("bib", type=Path)
    p.add_argument("--source", type=Path, action="append", default=[], help="独立来源 JSON，可重复")
    p.add_argument("--draft", type=Path, help="附文内引用位置")
    p.add_argument(
        "--online",
        choices=("crossref", "openalex"),
        action="append",
        default=[],
        help="仅按 DOI 查询指定公开服务，可重复。默认不联网",
    )
    p.add_argument("--key", action="append", default=[], help="只查指定 BibTeX 键，可重复")

    p = command(sub, "review-pack", "冻结只读审稿材料或汇总分别生成的报告")
    p.add_argument("draft", type=Path)
    p.add_argument("--parts", nargs="+", type=Path, default=[])
    p.add_argument(
        "--report", action="append", default=[], type=Path, help="同一材料的审读意见，可重复"
    )
    p = command(sub, "response", "联查原意见、修订行与给审稿人的回复")
    p.add_argument("before", type=Path)
    p.add_argument("after", type=Path)
    p.add_argument("--issues", required=True, type=Path, help="review 或汇总的意见 JSON")
    p.add_argument("--replies", type=Path, help="按编号填写的回复 JSON")
    p.add_argument("--reviewed", type=Path, help="同版修订稿经复核登记后的后续 recheck 结果")
    p = command(sub, "submit", "按清单检查投稿文件、修订版本与待核项目")
    p.add_argument("draft", type=Path)
    p.add_argument("--file", type=Path, action="append", default=[], help="指定交付件，可重复")
    p.add_argument("--report", type=Path, action="append", default=[], help="本轮核查报告，可重复")
    p.add_argument(
        "--input",
        type=Path,
        action="append",
        default=[],
        help="仅供报告核对的原始输入，可重复，不算交付件",
    )
    p.add_argument("--reply", type=Path, help="准备交付的回复信")
    p.add_argument(
        "--figure", type=Path, action="append", default=[], help="指定独立的 PDF、SVG 或位图，可重复"
    )
    p.add_argument(
        "--require",
        choices=("图", "数据", "参考文献", "回复", "正文PDF", "正文Word"),
        action="append",
        default=[],
        help="本次投稿要求的材料类别，可重复",
    )


def run(args, choices):
    if args.cmd == "guide":
        return guide(
            args.query,
            modules=args.module,
            journal=args.journal,
            expand=args.read,
            check=args.check,
            commands=choices,
        )
    if args.cmd == "figcheck":
        from figure_audit import inspect_figure

        return inspect_figure(args)
    if args.cmd == "stats":
        from results_audit import audit

        return audit(args.data, args.plan, args.draft)
    if args.cmd == "argument":
        from argument_map import analyze

        return analyze(args.draft, args.parts, args.map, args.stats)
    if args.cmd == "refcheck":
        from reference_audit import verify

        return verify(args.bib, args.source, args.draft, args.online, args.key)
    if args.cmd == "review-pack":
        from author_review import collect_reviews

        return collect_reviews(args.draft, args.parts, args.report)
    if args.cmd == "response":
        from author_review import response

        return response(args.before, args.after, args.issues, args.replies, args.reviewed)
    if args.cmd == "submit":
        from delivery import preflight

        return preflight(
            args.draft, args.file, args.report, args.require, args.input, args.reply, args.figure
        )
    raise ValueError("未识别的工作流")
