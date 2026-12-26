"""Rank validated figures by their observable content and by the writing problem.

Vector similarities never count as evidence that the source shows a feature.
Do not mix scores from a text model and another vector space.
"""

import math
import re
from collections import Counter

from figures import normalized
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
    """Unknown explicitly named figures cannot be inferred from generic styling words."""
    available = None
    for prefix in re.findall(r"([\u3400-\u9fff]{2,})图", q):
        name = prefix[-2:]
        if name[
            -1
        ] in "的样张种类个幅示例小作画框绘找此这该哪些把一做用排到为插配分套原刊放查像在看" or name in {
            "这种",
            "一张",
            "示意",
            "过程",
            "工作",
            "统计",
            "整体",
            "结构",
            "流程",
            "热力",
            "直方",
            "条形",
            "折线",
            "趋势",
            "波形",
            "柱形",
            "柱状",
            "曲线",
            "散点",
            "关系",
            "架构",
            "框架",
            "分布",
            "装置",
            "现场",
            "实物",
            "信号",
            "语谱",
            "箱线",
            "频谱",
            "原理",
            "模块",
            "实验",
            "对照",
            "结果",
            "对比",
            "效果",
            "网络",
            "位置",
            "局部",
            "矩阵",
            "路径",
            "比较",
            "系统",
            "示例",
            "参考",
            "实刊",
            "论文",
            "布局",
            "直观",
            "折叠",
            "检索",
            "分组",
            "子图",
            "放大",
            "全景",
            "配色",
            "两个",
            "节点",
            "画法",
            "组合",
            "面板",
        }:
            continue
        if available is None:
            available = " ".join(h.get(k, "") for h in rows for k in (*VISIBLE, *CONTEXT))
        if name not in available and not any(ch in "是要找画张的格类种能需要用" for ch in name):
            return name + "图"
    return None


def rank_plots(lib, rows, query, shape, terms, paper=None, number=None, mode="hybrid"):
    """Keep exact targets independent of the availability of the embedding model."""
    q = normalized(query)
    features, expanded = terms_for(q, shape, terms)
    if not rows:
        return [], expanded, "未找到可用原件或图号"
    direct = [h for h in rows if normalized(h["图题"]) == q]
    if (paper and number is not None) or direct or not q:
        result = rows if not q or (paper and number is not None) else direct
        for h in result:
            h.update(
                {
                    "匹配依据": ["编号定位" if paper and number else "完整图题" if q else "目录"],
                    "特征出处": {},
                }
            )
        return result, expanded, "精确定位" if q or number else "目录"
    # Page span is a catalogue fact. Shared bigrams such as 图横 / 两图横轴
    # cannot establish that one figure actually spans more than one page.
    if "跨页" in features and re.search("跨页|跨.{0,2}页|分.{0,3}两页|排到两页|后半幅|上下页", q):
        want_many = not re.search("不跨页|限定同页|只看同页", q)
        spans = [h for h in rows if (len(h["PDF页"]) > 1) == want_many]
        if want_many:
            for h in spans:
                h["匹配依据"] = ["同一图号覆盖多个 PDF 页"]
                h["特征出处"] = {"跨页": ["PDF起页", "PDF图题页"]}
                h["适用范围"] = "按页码和子图顺序复核，不把各页计作不同图。"
            return spans, expanded, "按已登记页码定位跨页图，其他描述仍须核对原图"
        rows = spans
    missing = missing_form(q, rows)
    if missing:
        return [], expanded, "没有核实到指定图形（" + missing + "），无法仅凭相同排版细节推定匹配"
    query_words = components(q)
    fields = {}
    df = Counter()
    for h in rows:
        words = [
            components(" ".join(h.get(k, "") for k in group)) & query_words
            for group in (("图题",), VISIBLE[1:], CONTEXT, ("论文", "第一作者"))
        ]
        fields[key(h)] = words
        df.update(set.union(*words))
    weight = {w: math.log(1 + (len(rows) + 1) / (count + 0.5)) for w, count in df.items()}
    # A matching global title cannot substitute for a particular plot.
    scored = []
    for h in rows:
        title, other, context, article = fields[key(h)]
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
        if named:
            value += 5.5
        if "跨栏" in features:
            value += 4 if h["版位"] == "跨栏" else -4
        if "单栏" in q:
            value += 3 if h["版位"] != "跨栏" else -3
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
            notes = lib.search(query, mode=mode, **params)
        except (OSError, RuntimeError, ImportError, ValueError) as exc:
            if mode == "bm25":
                raise
            notes = lib.search(query, mode="bm25", **params)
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
