"""Rank validated figures by their observable content and by the writing problem.

Vector similarities never count as evidence that the source shows a feature.
Do not mix scores from a text model and another vector space.
"""

import math
import re
from collections import Counter

from figures import normalized
from plot_intent import parse, eligible, entrances, routes
from edit_intent import overrides
from retrieval import tokens

# Group by source quality. General writing words are weak evidence of a topic.
VISIBLE = ("图题", "主要内容", "主图形", "观察", "版位", "面板", "用色")
CONTEXT = ("精读主题", "读图问题", "迁移建议")
NOISE = set(
    """
图中 图里 画图 图上 配图 图片 图表 图示 图像 图题 图形 作图 绘图 画一 一张 一幅 几个 需要 例子 示例
如何 怎么 么画 哪种 什么 怎样 样画 能否 能不 不能 一个 可以 是否 希望 这种 适合 哪些 给我 有没有 找到 参考
比较 对比 分析 结果 情况 实验 显示 展示 变化 效果 关系 问题 方案 模型 数据 方法 不同 影响 结构 流程 示意
使用 之间 时候 进行 下的 论文 表达 画出 表示 对照 同一 同时 过程 框架 分别 两个 放在 样的 图来 有没 没有
图的 的图 里面 一起 看出 看懂 清楚 图例 做一 想用 我想 画成 说明 多个 一下 设计 系统 用户 测试 方法
编号 对应 借鉴 建议 操作 部分 颜色 用来 样例 案例 是否 哪张 一个 怎么 清晰 过程 排版 标记 位置 一眼 眼看 看到 这样 对应 常见 一眼 人一 想在 参考 一起 例图 一个 让人 变成 做成 希望 分类 文字 太多 读者 那种 一个 避免 那个 怎么 么用 哪个 一组 张图 希望 能说 让读 想把 提供 参考 具体 怎样 方式
曲线 折线 柱状 条形 热图 散点 架构 拓扑 统计 分布 训练 给出 图标 画法 可视 视化 细节 直方 方图
""".split()
)
ACCENTS = {
    "照片": r"实拍|照片|拍了|现场照",
    "跨栏": r"两栏|跨栏|通栏|横跨两列",
    "滑动窗口": r"滑窗|滑动窗口",
    "收发": r"接收端|发射端|收发|谁在发|谁在收",
    "对话": r"对话|多轮|连续问答|多轮问答",
    "局部放大": r"放大|局部细节|挤在|看不出差别",
    "跨页": r"跨页|分页|两页|下一页|翻页|后半幅",
    "非对角线": r"误分|错分|分错|误判为|混淆矩阵",
    "多面板": r"子图|多面板|多幅|分面|几幅",
    "分支": r"支路|分支|多路|汇合|合并.*线",
    "线型": r"线型|虚实线|虚线|实线|黑白",
    "流程": r"流程|步骤|先后顺序",
    "时延": r"延迟|耗时|时延",
    "开销": r"开销|耗时|运行时间|计算时间",
    "收敛": r"收敛|损失曲线",
    "列序": r"列序|顺序|同一列",
    "训练": r"训练阶段|训练和|训练与",
    "推理": r"推理阶段|推理|预测路径",
    "图文冲突": r"冲突|图文.{0,5}相反|柱高.{0,6}相反",
}


def components(text):
    return {
        t
        for t in tokens(text)
        if len(t) > 1
        and not t.isdigit()
        and t not in NOISE
        and not (t[0] in "的了是把请和与在有" or t[-1] in "的是和了把与")
    }


def terms_for(query, shape, terms):
    words = list(dict.fromkeys(terms + [name for name, pat in ACCENTS.items() if re.search(pat, query)]))
    return words, ([shape] if shape else []) + words


def key(h):
    return h["编号"], h["图号"]


def missing_form(q, rows):
    """Compatibility probe for workflows that inspect unverified requests."""
    intent = parse(q)
    if intent.requested and not eligible([dict(h) for h in rows], intent):
        return "、".join(name for name, _ in intent.requested)
    return None


def rank_plots(lib, rows, query, shape, terms, paper=None, number=None, mode="hybrid"):
    """Keep exact targets independent of the availability of the embedding model."""
    q = normalized(query)
    if not rows:
        _, expanded = terms_for(q, shape, terms)
        return [], expanded, "未找到可用原件或图号"
    direct = [h for h in rows if normalized(h["图题"]) == q]
    if (paper and number is not None) or direct or not q:
        _, expanded = terms_for(q, shape, terms)
        result = rows if not q or (paper and number is not None) else direct
        for h in result:
            h.update(
                {
                    "匹配依据": ["编号定位" if paper and number else "完整图题" if q else "目录"],
                    "特征出处": {},
                }
            )
        return result, expanded, "精确定位" if q or number else "目录"
    intent = parse(q)
    q = intent.focus
    options = routes(q)
    if "图标" in dict(intent.excluded) or "D-3" in overrides(query):
        options = [(name, pat) for name, pat in options if name != "图标减字"]
    if not q and intent.excluded:
        return [], [], "仅指定了排除条件，请补充需要的对象或画法"
    features, expanded = terms_for(q, shape, terms)
    # Compute corpus frequencies before form filtering. Two permitted plots
    # must not make a rare, exact title look like a corpus-wide stop word.
    vocabulary = rows
    if intent.requested or intent.excluded:
        rows = eligible(rows, intent)
        if not rows:
            names = "、".join(name for name, _ in intent.requested) or "排除后无候选"
            return [], expanded, "没有核实到指定图形（" + names + "），不能仅凭排版相似推定匹配"
    expanded = list(dict.fromkeys([*expanded, *(n for n, _ in options)]))
    # Page span is a catalogue fact. Shared bigrams such as 图横 / 两图横轴
    # cannot establish that one figure actually spans more than one page.
    if re.search("跨页|跨.{0,2}页|分.{0,3}两页|排到两页|后半幅|上下页|只看同页|限定同页|到下一页|两页接着排|续图", q):
        want_many = not re.search("不(?:要|能|用|可)?跨页|别跨页|限定同页|只看同页", q)
        spans = [h for h in rows if (len(h["PDF页"]) > 1) == want_many]
        if want_many or (not intent.requested and len(components(q)) <= 4):
            for h in spans:
                h["匹配依据"] = ["同一图号覆盖多个 PDF 页" if want_many else "同一图号位于单页"]
                h["特征出处"] = {"跨页" if want_many else "同页": ["PDF起页", "PDF图题页"]}
                h["适用范围"] = "按页码和子图顺序复核，不把各页计作不同图。"
            return spans, expanded, ("按已登记页码定位跨页图，其他描述仍须核对原图" if want_many else "仅同页图")
        rows = spans
    if not rows:
        return [], expanded, "没有满足指定页数的图"
    # Do not treat a method point or an embedding axis as a measured sample.
    if (re.search("每个.{0,4}点.{0,8}样本|每个样本.{0,6}点|逐样本", q)
            and re.search("两项指标|两个指标|实测指标|实测量|两个测量", q)):
        rows = [h for h in rows if re.search("逐样本实测|样本的两项指标", h.get("图面复核", ""))]
        if not rows:
            return [], expanded, "没有核实到逐样本的两项实测指标散点图。方案比较或降维坐标不能替代。"
    if (re.search("相关性|相关系数|相关矩阵", q) and "矩阵着色" in dict(options)):
        rows = [h for h in rows if re.search("相关性矩阵|相关系数|相关矩阵", h["图题"] + h.get("图面复核", ""))]
        if not rows:
            return [], expanded, "尚无已核的相关性矩阵。若只借鉴格子着色，可单查热力图。"
    if "训练与推理" in dict(options) and re.search("路|支|图|流程|架构|回线|模块", q):
        rows = [h for h in rows if h["主图形"] in ("框架与流程", "结构与关系示意")
                and "训练与推理" in entrances(h, options)]
        if not rows:
            return [], expanded, "没有可核对训练和推理路径的结构图。"
    if re.search("每(?:个|一)?点.{0,8}(?:算法|方案|方法)|每(?:种|个)算法.{0,6}点", q):
        rows = [h for h in rows if h["主图形"] == "散点与点图"
                and re.search("点.{0,8}(?:方案|算法|方法)", h.get("图面复核", "") + h.get("观察", ""))]
        if not rows:
            return [], expanded, "没有核到每个点对应一种方法的图。"
    if (re.search("中位|中间值|箱体中间", q) and re.search("离群|异常点|偏的点|尾部异常", q)
            and "箱体分布" in dict(options)):
        rows = [h for h in rows if re.search("中位线.{0,18}离群|离群.{0,18}可见中位线", h.get("图面复核", ""))]
        if not rows:
            return [], expanded, "没有同时核实到可见中位线和须外标记的图。均值连线不能替代中位数。"
    if "分阶段耗时" in dict(options) and re.search("并排|并列|独立柱", q):
        rows = [h for h in rows if re.search("阶段.{0,9}并[列排]|并[列排].{0,9}阶段",
                                            h.get("图面复核", "") + h.get("观察", ""))]
        if not rows:
            return [], expanded, "未核实到按阶段独立并排的计时柱。堆叠柱和按方案分组的图不能替代。"
    query_words = components(q)
    fields = {}
    df = Counter()
    for h in vocabulary:
        words = [
            components(" ".join(h.get(k, "") for k in group)) & query_words
            for group in (("图题",), VISIBLE[1:], CONTEXT, ("论文", "第一作者"))
        ]
        fields[key(h)] = words
        df.update(set.union(*words))
    weight = {w: math.log(1 + (len(vocabulary) + 1) / (count + 0.5)) for w, count in df.items()}
    # A matching global title cannot substitute for a particular plot.
    scored = []
    for h in rows:
        title, other, context, article = fields[key(h)]
        hints = entrances(h, options)
        strong = title | other
        hits = {t: [k for k in (*VISIBLE, *CONTEXT) if t in h.get(k, "")] for t in features}
        hits = {k: v for k, v in hits.items() if v}
        shown = {k for k, v in hits.items() if set(v).intersection(VISIBLE)}
        typ = bool(shape) and shape == h["主图形"]
        text_hits = strong | context
        precise = any(w.isascii() and len(w) > 2 for w in title)
        icon = "图标" in shown and "图标" in features and typ
        warning = "图文冲突" in features and h.get("核对提醒")
        # Require content or a recognizable design question, even if the
        # semantic channel can always return 10 nearest neighbours.
        generic = not query_words or (len(q) <= 9 and len(query_words) <= 4)
        layout = bool(
            shown
            & {
                "照片",
                "滑动窗口",
                "对话",
                "局部放大",
                "跨页",
                "非对角线",
                "列序",
                "推理",
                "训练",
                "分支",
                "线型",
            }
        )
        freestanding = bool(
            shown & {"图标", "语谱图", "波形", "箱线图", "图例", "热图", "散点", "热力图"}
        )
        focused = {w for w in text_hits if weight[w] > 2.5 or w in title}
        useful = bool(focused) and (
            len(focused) >= 2
            or len(query_words) <= 6
            or any(w in strong and df[w] <= 3 for w in focused)
            or bool(shown)
        )
        covered = (len(text_hits) + len(shown) + int(typ)) / max(1, len(query_words))
        named = any(t in h["图题"] and t not in ("跨栏", "流程") for t in features)
        if not (
            icon
            or warning
            or h.get("图种依据")
            or (hints and (typ or any(k != "灰度区分" for k in hints)))
            or precise
            or named
            or (len(title) >= 2 and sum(weight[t] for t in title) > 6)
            or (useful and (covered >= 0.072 or len(strong) >= 2))
            or (paper and text_hits)
            or (typ and generic)
            or (layout and (covered >= 0.05 or len(shown) > 1))
            or (freestanding and (generic or len(shown) > 1 or strong))
        ):
            continue

        def mass(ts):
            return sum(weight[w] for w in sorted(ts))

        value = (
            mass(title) * 1.45
            + mass(other - title)
            + 0.56 * mass(context - strong)
            + min(4, 0.33 * mass(article - text_hits))
            + 3.8 * typ
            + 4.4 * len(shown)
            + 1.1 * len(hits.keys() - shown)
            + float(bool(h.get("观察"))) * 0.55
        )
        if hints:
            h["检索入口"] = hints
            # A paraphrase can admit a missing example, but is not an
            # independent vote when the same source term already matched.
            if not (shown or title):
                value += 2.5
            # Prefer cues from actual marks and axis descriptions over generic
            # wording in a document title or a writing suggestion.
            for cue in ("时间曲线", "步骤流程", "分组柱", "矩阵着色", "箱体分布", "系统架构",
                        "并列子图", "样本散点", "训练与推理", "模型变体", "平面布置"):
                if cue in hints:
                    value += 7 + 2 * ("观察" in hints[cue])
            if "分组柱" in hints and re.search("数据|子集", q) and re.search("数据|子集", h.get("观察", "")):
                value += 5
            if "样本散点" in hints and "样本" in q and "一种方案" in h.get("观察", ""):
                value *= .6
            if "并列子图" in hints and re.search(r"[（(]a[）)]", h.get("观察", "")):
                value += 6
        if named:
            value += 5.5
        if "跨栏" in features:
            value += 4 if h["版位"] == "跨栏" else -4
        if "单栏" in q:
            value += 3 if h["版位"] != "跨栏" else -3
        if any(side in q for side in ("右栏", "左栏")):
            value += 4 if h["版位"] in q else -2
        if shape and not typ:
            value *= 0.78
        # An observed mark or a matching reading question outweighs a suggestion.
        value += sum(3.6 for w in hits if "读图问题" in hits[w])
        if "线型" in features and re.search("虚线|实线|点划线", h.get("观察", "")):
            value += 9
        if icon and re.search(r"图\s*\d+", h.get("观察", "")):
            value += 24
        if warning:
            value += 25
        if h.get("核对提醒") and not warning:
            value *= 0.66
        for w in sorted(text_hits, key=lambda w: (-weight[w], w))[:5]:
            hits[w] = [k for k in (*VISIBLE, *CONTEXT) if w in h.get(k, "").casefold()]
        h["特征出处"] = {w: v for w, v in hits.items() if v}
        h["匹配依据"] = ([shape] if typ else []) + list(h["特征出处"])
        h["匹配依据"].extend(v for v in ("检索入口", "图种依据") if h.get(v))
        if warning:
            h["匹配依据"].append("图文冲突")
        scored.append((value, h))
    if not scored:
        return [], expanded, "没有足够的图题或图解依据，可改用具体对象、图形或版位查找"
    ranked = sorted(scored, key=lambda pair: (-pair[0], key(pair[1])))
    channels = {}
    status = "图题、特征与图解"
    if any(h.get("对读编号") for _, h in ranked):
        params = dict(kind="图解", paper=rows[0]["编号"] if paper else None, top=10, rank_by="relevance")
        try:
            notes = lib.search(q if intent.excluded else query, mode=mode, **params)
        except (OSError, RuntimeError, ImportError, ValueError) as exc:
            if mode == "bm25":
                raise
            notes = lib.search(q if intent.excluded else query, mode="bm25", **params)
            status = "向量不可用，已改用关键词检索（" + type(exc).__name__ + "）"
            mode = "bm25"
        channels = {r["uid"]: i for i, r in enumerate(notes, 1)}
    pool = []
    peak = ranked[0][0]
    for i, (value, h) in enumerate(ranked, 1):
        j = channels.get(h.get("对读编号"))
        if i > 10 and not j:
            continue
        if value < peak * 0.22 and not j:
            continue
        rrf = (1 / (6 + i) if i <= 10 else 0) + (1 / (6 + j) if j else 0)
        # Keep specific terms competitive for the 344 catalogue-only figures.
        score = rrf + 0.235 * value / max(peak, 0.01)
        # An explicit method name or several uncommon title terms have
        # priority over a generic semantic neighbour with a curated note.
        title = fields[key(h)][0]
        exact_name = any(t.isascii() and len(t) >= 3 and not t.isdigit() for t in title)
        if ("时间曲线" in h.get("检索入口", {}) and "横轴" in h.get("图面复核", "")):
            score += .20
        if {"模型变体", "训练与推理", "平面布置"} & h.get("检索入口", {}).keys():
            score += .15
        if ("线型" in features and re.search("线型|虚线|实线|点划线", q)
                and re.search("虚线|实线|点划线", h.get("观察", "") + h.get("图面复核", ""))):
            score += .19
        if "误差棒" in h.get("检索入口", {}):
            h["证据边界"] = "已核图面有误差线。先查图注与统计口径，不能据线形认定标准差、置信区间或重复次数。"
        if "纵向流程" in h.get("检索入口", {}):
            score += .18
        if ("分组柱" in h.get("检索入口", {}) and "数据" in q
                and "横轴分数据集" in h.get("图面复核", "")):
            score += .19
        if ("系统架构" in h.get("检索入口", {}) and "系统架构" in h.get("图面复核", "")):
            score += .14
        if exact_name or sum(df[t] <= 4 for t in title) >= 3:
            score += 0.12
            h["匹配依据"].append("图题中的具体对象")
        if "图标" in features and "观察" in h["特征出处"].get("图标", []):
            score += 0.15
        h["分路名次"] = {"目录与观察": i if i <= 10 else None, "图解": j}
        if j:
            h["匹配依据"].append("图解混合检索" if mode == "hybrid" else "图解关键词")
        h["适用范围"] = (
            "图文方向冲突，仅供版式核对"
            if h.get("核对提醒")
            else "按原页核对可见内容，迁移建议不代表图中已有该元素"
            if h.get("观察")
            else "仅有图题和版位，需回看原图"
        )
        pool.append((score, h))
    return [h for _, h in sorted(pool, key=lambda x: (-x[0], key(x[1])))], expanded, status
