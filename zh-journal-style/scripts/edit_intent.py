"""Interpret a few explicit editing constraints without changing the user's saved rules."""

import re


# Mask protected tasks with spaces so chapter spans still refer to the original
# request. Keep questions and constraints on the *contents* of a chapter intact.
_END = r"(?=只(?:要|需|看|查|核|改|审|给|做|写|分析|精简|压缩|润色)|仅(?:需|查|看|核|改|给|写|润色)|但|请|[，,。；;！？!?\n]|$)"
_OBJECT = (
    r"(?:摘要|引言|结论|结语|方法(?:章|段|部分)?|实验(?:结果|部分|段)?|附录|相关工作|"
    r"图表|插图|参考文献|引文|标题|题目|正文|原文|讨论|综述)(?:部分|章节|段落)?"
)
_HOLD = re.compile(
    _OBJECT + r"(?:\s*(?:、|和|与|以及|及)\s*" + _OBJECT + r")*"
    r"\s*(?:都|均)?(?:暂时|本次|这次|先|暂)?(?:都|均)?"
    r"(?:(?:不要|不用|不必|无需|不需要|别|不)(?:再)?(?:动|碰|管|修改|改写|改|润色|重写|调整|处理|变动)|保持原样|保留原样)"
    r"(?:了|它)?\s*" + _END
)
_NEGATIVE = re.compile(
    r"(?<!是不是)(?<!是否)(?<!要)(?<!需)(?<!用)"
    r"(?:不用|不要|无需|不需要|不必|(?<![识分区级类特个判性差告辨鉴送甄])别|不做|不动|不管|跳过|暂不|不改|先不)"
    r"(?!漏掉|漏写|遗漏|删去|删掉|忘记|忘了|逐[一项个条]|重复|复述|照[抄搬])[^，,。；;！？!?\n]*?" + _END
)


def active_text(query):
    def blank(m):
        return " " * len(m[0])

    return _NEGATIVE.sub(blank, _HOLD.sub(blank, query))


def question(part):
    return bool(re.search(r"要不要|用不用|需不需要|是不是|是否|能否|可否|能不能|可不可以|有必要|[吗呢?？]\s*$", part))


def keep_icons(part):
    return bool(re.search(r"(?:别|不要|不必|不用|无需)(?:去掉|移除|删掉|删除)图标", part))


def overrides(query):
    """Only definite directions override a preference. A question is not consent."""
    skip = set()
    for part in re.split(r"[，,。；;！!\n]|(?<=[？?])|但是|不过", query):
        if question(part):
            continue
        if re.search(
            r"(?:不要|不用|不必|不许|禁止|不允许|不需要|无需|别|不)(?:再|额外)?"
            r"(?:添?加|放置?|用|使用|插入|放入|出现|画|带)?(?:任何)?图标|"
            r"图标(?:先|也|就)?(?:不用|不必|不要|别|无需|不)(?:加|放|用|画)|"
            r"(?:去掉|移除|删掉|删除)图标|只(?:帮我)?(?:修改|改|缩短?|精简)(?:图[中内里]的?)?(?:文字|标签)|"
            r"保[留持]原布局|布局(?:别动|不变)", part
        ) and not keep_icons(part):
            skip.add("D-3")
        if not re.search(r"不要|不必|无需|不用|不需要|不要求|禁止|避免|别再|(?<![识分区个])别逐|不能|拒绝", part) and re.search(
            r"逐(?:项|条|个|一)(?:列出(?:所有|全部)?(?:实验)?(?:结果|读数|数字)|报数)|"
            r"正文(?:必须|要|请)?(?:写出|保留|列出)(?:所有|全部)(?:实验)?(?:结果|读数|数字)",
            active_text(part),
        ):
            skip.add("D-5")
    return skip
