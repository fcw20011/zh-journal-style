"""Route spoken requests to evidence-backed labels without treating prompts as figure facts."""
from dataclasses import dataclass
import re
from edit_intent import keep_icons, question

# The two columns are deliberately independent. Query phrases are for discovery.
# A match in a recommendation, paper title, or another figure cannot verify a mark.
OBSERVED = ("图题", "观察", "图面复核", "主要内容", "主图形", "版位", "面板", "用色")
# Longest form wins, e.g. 时频谱图 before 谱图. Match specific visual evidence
# for forms that share a coarse catalogue type (e.g. a heatmap vs. a matrix).
FORMS = (
    (("热力图", "热度图", "热图"), r"热力图|热图(?!与矩阵)|热度图|交叉格同时显示颜色"),
    (("混淆矩阵图", "混淆矩阵"), r"混淆矩阵|非对角线"),
    (("箱线图", "箱形图", "箱型图", "盒须图", "箱式图", "箱须图"), r"箱[线形型须]图|四分位|箱体"),
    (("散点图", "点状图"), r"散点|点云图"),
    (("语谱图", "声谱图"), r"语谱|声谱"),
    (("时频谱图", "频谱图", "时频图", "谱图"), r"语谱|声谱|时频|频谱|CQT 谱"),
    (("波形图",), r"波形图|两类波形|时域波形|波形信号"),
    (("时序图", "顺序图", "序列图", "交互图", "消息图"), r"时序图|顺序图|生命线|消息序列"),
    (("俯视图", "俯瞰图", "平面图", "平面布置图"), r"平面几何|平面示意|平面布置|俯视图|俯瞰图|尺寸线"),
    (("误差棒图", "误差条图", "误差线图"), r"误差线|误差条|误差棒"),
    (("饼图", "饼状图", "扇形图", "饼形图"), r"饼图|饼状图|扇形图|饼形图|扇区"),
    (("弦图", "和弦图"), r"弦图|和弦图"),
    (("步骤图", "流程图"), r"流程图|流程示意|步骤图|流程框图"),
    (("折线图", "曲线图", "趋势图"), r"折线与波形|折线图|变化曲线|损失曲线"),
    (("柱状图", "条形图", "柱形图", "柱图"), r"柱条与直方图|柱状图|条形图|并列柱|柱内"),
    (("直方图",), r"(?<!柱条与)直方图|分箱频数"),
)
FORM = {alias: (group[0], pat) for group, pat in FORMS for alias in group}
NAMES = sorted(FORM, key=len, reverse=True)
GENERIC = tuple(x + "图" for x in """
总 全景 总体 概览 局部 细节 框 结构 架构 框架 流程 过程 工作 统计 整体 关系 示意
装置 现场 实物 信号 原理 模块 实验 对照 结果 对比 效果 网络 位置 矩阵 路径 比较 系统 样 例
跨页 同页 单页 双页 两页 跨栏 单栏 双栏 通栏 示例 参考 实刊 论文 布局 直观 分布 分组 子 放大 配色 节点 画法 组合 面板 格式 样例 可视化
原 配 小 大 插 视 该 内 本 来 这 那 两 成 寻找 模型 续 竖 排版
""".split())
# Only require an unfamiliar name when it is used as a noun. This prevents a
# verb immediately before 图 (e.g. 看图) from becoming an invented chart type.
NOUN = re.compile(r"[A-Za-z0-9\u3400-\u9fff]{1,32}图(?![标形像例题注案谱表层编号文示片集库解册纸])")
BOUNDARY = re.compile(
    r"有没有|能不能|可不可以|需要|给出|类似|改成|画成|绘制|属于|做成|换成|排成|"
    r"单栏|双栏|跨栏|通栏|张|幅|种|个|的|用|找|画|做|是|有|看|要|成|放|配|再|和|及|或"
)
NEGATIVE = re.compile(
    r"不要|别(?:用|给|画|拿|推荐|找|再|加|放|来|选|出现|堆)|不用|无需|不想(?:要|看|用)?|"
    r"不需要|不是|排除|不考虑|不画|不找|不含|不加|不放|不接受|不要出现|去掉|避开|除.+?以外|不允许|不带"
)
BACKGROUND = re.compile(r"已(?:经)?有|现有|我有|手头有|已经画|已经做|画好了|做完了|已经放")
# Negative descriptions may omit 图. Positive hints never stand in for a
# requested named type. In particular, a heading may mention a paper's method
# without establishing that the picture is a flowchart.
OMITTED = (
    (r"柱子|柱条|柱状|条形|柱形", FORM["柱状图"]),
    (r"曲线|折线", FORM["折线图"]),
    (r"波形", ("波形", r"(?<!折线与)波形")),
    (r"照片|实拍|实物照|实景", ("照片", r"实物图|照片|实拍|实景")),
    (r"箱线|箱型|箱形|箱须", FORM["箱线图"]),
    (r"(?:饼状|饼形|扇形)", FORM["饼图"]),
    (r"堆叠|叠加|堆起来|堆在一起", ("堆叠", r"堆叠|叠加柱|堆积柱")),
    (r"流程|步骤", FORM["流程图"]),
    (r"架构|框架|总图", ("框架图", r"总体框架|整体框架|总图|架构图|框架图")),
    (r"图标", ("图标", r"图标|图符|图示符号")),
)


@dataclass(frozen=True)
class Intent:
    focus: str
    requested: tuple
    excluded: tuple
    alternatives: bool = False


def _form(token):
    known = next((name for name in NAMES if token.endswith(name)), None)
    if known:
        return FORM[known]
    if token.endswith(GENERIC):
        return None
    name = BOUNDARY.split(token)[-1]
    if name == "线图":
        return FORM["折线图"]
    if len(name) < 3 or name.endswith(("样图", "例图", "看图", "实刊图", "绘图")):
        return None
    return name, re.escape(name)


def parse(query):
    # Keep background and negation out of the requested form. Exact figure
    # numbers and full titles are resolved earlier by the catalogue.
    positive, negative, context = [], [], []
    pieces = re.split(
        r"[，,。；;！？!?\n]|(?<=图)(?:或者|或|和|与|以及|加上|、)|"
        r"(?<=图)(?:里面|里|中|内|上)?(?=不要|不需要|不是|不用|不想要|别|换成|改成|不加|不放|无需)|"
        r"(?:而是|换成|改成|只想|(?<!不)想找|(?<!不)想要|改用|请找|另找|只要)", query
    )
    pieces = [p.strip() for p in pieces if p.strip()]
    # A negative list continues over conjunctions, never over a new sentence.
    cursor, previous_negative = 0, False
    for part in pieces:
        start = query.find(part, cursor)
        join = query[cursor:start]
        cursor = start + len(part)
        forms = [_form(m[0]) for m in NOUN.finditer(part)]
        forms = [f for f in forms if f]
        if "混淆矩阵" in part and "混淆矩阵图" not in part:
            forms.append(FORM["混淆矩阵"])
        reject = (NEGATIVE.search(part) and not question(part) and not keep_icons(part)) or (
            previous_negative and join in {"或", "或者", "与", "以及", "和", "、"}
        )
        previous_negative = False
        if reject:
            forms.extend(f for pattern, f in OMITTED if re.search(pattern, part))
            if forms:
                negative.extend(forms)
                previous_negative = True
                continue
        if BACKGROUND.search(part) and "图" in part and len(pieces) > 1 and not re.search("有没有|有无|想看", part):
            continue
        if re.search("误差[棒条线杆]", part):
            forms.append(FORM["误差棒图"])
        if re.search("盒子.{0,4}须|箱体.{0,5}须", part):
            forms.append(FORM["箱线图"])
        context.append(part)
        positive.extend(forms)
    focus = "，".join(context) if negative or BACKGROUND.search(query) else query
    if not focus and not negative:
        focus = query
    return Intent(focus, tuple(dict.fromkeys(positive)), tuple(dict.fromkeys(negative)),
                  bool(re.search("或(?:者)?|任选|二选一", query)))


def evidence(h, pattern):
    return [k for k in OBSERVED if re.search(pattern, h.get(k, ""), re.I)]


def eligible(rows, intent):
    """Validate chart kinds against each individual row. Never borrow another figure's label."""
    required = intent.requested
    accepted = []
    for h in rows:
        support = {name: evidence(h, pattern) for name, pattern in required}
        support = {k: v for k, v in support.items() if v}
        if required and (not support or (len(support) != len(required) and not intent.alternatives)):
            continue
        if any(evidence(h, pat) for _, pat in intent.excluded):
            continue
        if support:
            h["图种依据"] = support
        accepted.append(h)
    return accepted


# Alternate retrieval routes. Each rule has a question trigger and a separate
# observable source marker. Multiple triggers for the same rule contribute once.
ROUTES = (
    ("图标减字", r"图标|遮字|减字|少字|(?:框|图|方块|模块).{0,12}(?:字.{0,3}[多密挤]|大段|长句|段落|塞满|小作文)|文字.{0,4}太多",
     r"图标|文件夹|人物轮廓|人形|人物表示|服务器形状|节点连线"),
    ("步骤流程", r"先后顺序|步骤图|处理步骤|逐步处理|步骤先后", r"流程图|工作流程|框图.*步骤|编号引导"),
    ("系统架构", r"系统架构|系统组成|分层架构|层次结构|系统结构", r"架构|系统组成|系统结构|参与对象"),
    ("纵向流程", r"一路往下|从上往下|从上到下|竖着画|竖向流程", r"纵向流程图|上下顺序"),
    ("误差棒", r"误差棒|误差线|误差条|误差杆", r"误差线|误差条|误差棒"),
    ("平面布置", r"俯视|平面布置|设备.{0,8}摆|标.{0,6}(?:距离|尺寸)", r"平面几何|尺寸线|俯视"),
    ("模型变体", r"变体|换.{0,5}接法|改.{0,6}连接|原版和改版|结构.{0,6}改前|串联.{0,6}并联", r"模型变体|调换串行|串并联|并联.{0,8}串行"),
    ("分阶段耗时", r"阶段.{0,9}(?:耗时|开销|延迟)|每一步.{0,10}时间|分步计时", r"各阶段.{0,6}(?:耗时|开销|延迟)|阶段时间|阶段延迟"),
    ("时间曲线", r"随时间|时间为横轴|横轴.{0,4}时间|每隔.{1,5}秒|时间推移|连续时间", r"时间维度|横轴.{0,4}时间|随时间|逐时|训练轮数"),
    ("箱体分布", r"离群|异常点|中间值|分位数|中位数|箱体|盒子.{0,4}须", r"箱体|四分位|箱[线形型须]图|离群"),
    ("样本散点", r"点云|每个.{0,3}点.{0,7}样本|每个样本.{0,6}点|横纵轴是两", r"散点与点图|散点图|特征可视化|降维"),
    ("矩阵着色", r"一格格|色块.{0,6}深浅|深浅.{0,6}(?:两两|关系|矩阵)|相关性.{0,6}颜色", r"热图与矩阵|交叉格|热力图|混淆矩阵"),
    ("并列子图", r"子实验|多幅子图|[（(]a[）)].{0,3}[（(]b[）)]|分图编号|总图题|共用图题", r"分图|多面板|[（(]a[）)]|[2-9]×\d|\d×[2-9]"),
    ("局部结构", r"局部图|单独.{0,10}(?:画|展开|补|架构)|拆开.{0,8}画|内部(?:结构|架构)|只讲局部|展开.{0,6}细节",
     r"局部步骤与结构|内部结构|结构细节|模型结构图"),
    ("局部放大", r"放大|曲线.{0,8}(?:挤|看不清)|尾部.{0,6}(?:细节|重叠)|小窗|放大镜", r"放大|嵌入尾段"),
    ("误分类", r"预测错|误分|错分|分错|混淆矩阵|非对角线|错到哪一类", r"混淆矩阵|非对角线"),
    ("语音时频", r"声谱|频带|语谱|时频|频谱|谱图", r"语谱|声谱|时频|频谱|CQT 谱"),
    ("密度热图", r"热图|热力图|热度图|格子.{0,8}(?:颜色|深浅)|颜色.{0,8}密度", r"热力图|热图(?!与矩阵)|密度热|交叉格同时显示颜色"),
    ("时间顺序", r"时序图|生命线|收发消息|交互图|发请求|回消息|来回.{0,4}消息|谁先发|交互顺序", r"时序图|生命线|消息序列"),
    ("灰度区分", r"黑白|灰度|斜纹|填充纹理|去掉颜色|不靠颜色", r"纹理|灰度|黑白|虚实|斜线填充"),
    ("训练与推理", r"训练.{0,12}(?:推理|预测|测试|实际使用|使用时|部署)|推理.{0,10}训练", r"训练.{0,16}(?:推理|测试)|推理.{0,12}训练|梯度下降回路|学习.{0,8}使用"),
    ("分组柱", r"分组柱|并排.{0,6}柱|柱顶|柱子|竖条|一簇|一根柱|排成一组|成组.{0,6}柱", r"并列柱|组柱|柱内|柱顶|柱高|柱序"),
    ("跨页图", r"跨页|分两页|分到两页|后半幅|上下页|分在两页|到下一页|接着排|续图", None),
)


def routes(text):
    return [(name, pattern) for name, trigger, pattern in ROUTES if re.search(trigger, text, re.I)]


def entrances(h, options):
    hints = {}
    for name, pattern in options:
        fields = (["PDF页"] if len(h["PDF页"]) > 1 else []) if pattern is None else evidence(h, pattern)
        if fields:
            hints[name] = fields
    return hints
