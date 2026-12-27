---
name: zh-journal-style
description: 个人中文研究型论文写作与审读。默认参考《信息安全学报》研究型实刊和作者偏好。用于从本地论文库学习写法，梳理论证、起草和精简章节、减少图中文字、绘制与审校插图、取舍实验结果、从 CSV 复算统计口径与误差、核对术语和书目、通读审稿、逐条核查返修答复与投稿文件。也用于维护本地论文库和学习作者指定样稿。
---

# 中文研究型论文写作与复审

先读[共同原则](core/原则.md)和[作者偏好](references/author.md)。本次范围、原始证据和投稿要求优先。只要求分析时保留原件。只要求正文时交付可直接使用的文字。读者应能看懂问题、选择理由、支持结论的证据和适用条件。同样准确清楚时，选更简洁的写法。

## 按任务选用

以 `$zh-journal-style` 作为统一入口。只读当前任务需要的短指南，遇到具体难点再查其中的参考文件。多任务可以组合。按当前期刊选择体例，默认用[信息安全学报](journals/信息安全学报.md)。换刊时按用户提供的模板核实，不沿用这里的篇幅和栏宽。

| 任务 | 先看什么 | 可用命令 |
|---|---|---|
| [组织论证](modules/writing/guide.md) | 问题、方法、证据、结论及边界能否互相回查 | `outline`、`argument` |
| [中文改写](modules/polishing/guide.md) | 标题和段落是否清楚，压缩后条件是否还在 | `lint`、`style`、`check` |
| [设计与审校图表](modules/figure/guide.md) | 能否用图标、波形和箭头替代长句，按栏宽检查字和线 | `figures`、`tables`、`figcheck` |
| [实验叙述](modules/experiment/guide.md) | 正文需保留的关键比较、代价与例外，其余交给图表 | `examples`、`trace`、`chain` |
| [统计与数据复核](modules/statistics/guide.md) | 观测行、独立单位、分母、误差和差值 | `stats`、`evidence` |
| [引文核查](modules/citation/guide.md) | 文内位置、来源元数据、被引原文分开查 | `refcheck`、`evidence` |
| [审读](modules/reviewer/guide.md) | 证据冲突、替代解释及各项验收条件 | `review`、`review-pack` |
| [返修与投稿](modules/revision/guide.md) | 意见、修改、答复与交付件是否对应同一版本 | `recheck`、`response`、`submit` |

[模块清单](manifest.yaml)供 `guide` 按需选用。命令只给阅读建议，不改变任务授权。整稿通读先还原正文，再倒查摘要、结论和图表。改一段只处理相关事实和前后衔接。核对用词看[术语约定](core/术语.md)，核对报告看[核查范围](core/核查.md)。

## 用本地库核实写法

使用当前安装目录内的 `scripts/journal.py`，工作库由 `--root` 或 `ZH_JOURNAL_HOME` 指定。下例从写作库副本调用。单稿检查默认离线。使用实刊时先检查当前库，默认只取研究型论文，排除综述、验证集和排除集。

```powershell
$root = if ($env:ZH_JOURNAL_HOME) { $env:ZH_JOURNAL_HOME } else { Join-Path $HOME 'Desktop/Shop/期刊写作库' }
$python = Join-Path $root '.runtime/Scripts/python.exe'
$entry = Join-Path $root 'zh-journal-style/scripts/journal.py'
& $python -B -X utf8 $entry guide '架构图字太多，核对误差线和样本量' --read
& $python -B -X utf8 $entry --root $root status --quick
& $python -B -X utf8 $entry --root $root examples '消融有回落，哪些读数留在正文？' --section 实验
& $python -B -X utf8 $entry --root $root figures '架构图字太多，怎么用图标减字' --intent
& $python -B -X utf8 $entry --root $root trace R23 --target 图7
```

- 参照期刊、研究样本或遇到具体写作难点时，按[本地检索](references/retrieval.md)用读者的问题查例，核对来源章节和适用章节。用 `profile --query 问题` 查看本次适用的个人偏好。明确稿件时可加 `--project 稿件代号`。本次意见不自动保存。
- 默认在本机检索。只有外发范围获得授权时才用[千问检索](references/qwen.md)。`--rerank` 会发送通用问题和候选片段，`--provider qwen` 单用只发送问题。私稿与个人偏好留在本机。导入后用 `cloud plan` 离线检查增量，建库另行核对授权。
- 先读相关原文，必要时回到 PDF 原页。比较章节、归纳规律要说明篇数、分母和例外。频次用完整的可比材料统计，不由索引片段推算。明显冲突或定位不足的例子不得作为结论依据。库不可用时说明未检索，继续核对已给稿件。
- 已知图表号时按[同篇回读](references/links.md)查引出段落、实测条件和例外。核实图形细节看[预览和原件](references/enhancement.md)。实刊只供学习写法，稿件事实与读数必须回到作者材料。

## 管理新增论文

用户要求导入或更新论文库时，从 `待导入/期刊名/研究型/` 等目录读取 PDF。先运行 `sync --dry-run` 检查计划。用户只要求预览时在此停止，已要求导入时继续执行 `sync`。报告新增、替换、跳过、隔离、待复核和检索回归情况。不要把待复核文件计为成功。验证和排除材料分别放入 `待导入/验证集/` 与 `待导入/排除/`，不得用作写作例证。

导入、撤回或回滚后依次复查 `enhance` 和 `links`。增强批次变更后，按[关联索引更新步骤](references/links.md#更新与停用)重新核验并显式启用相容批次。若批次失效，按[增强批次说明](references/enhancement.md#更新与回退)核验后另行切换。先看 `learn --pending` 中的待核候选，再用 `learn --paper 编号` 复核章节和图表。核对结构笔记覆盖和图表选例用 `coverage`。用户要求升级已有索引时，先用 `enrich --dry-run` 核对来源，再用 `enrich` 发布随技能提供的[实刊对读](references/retrieval.md#升级和检查)。新增写法须回查原件，未经确认不写入作者偏好。运行 `evaluate` 分开报告排序、案例定位和改稿测试。首次建库使用 `init`，保留已有基准库。新版本可用 `history` 查看，`audit` 复查原件、向量和检索效果。按用户指定的版本号执行 `rollback`。日常查询或写作不触发导入、回滚或重建。若写作库根目录有 `扩建指南.md`，涉及增量维护时按需查阅。

## 核对与交付

单独读摘要，再将结果段与所引图表对读，确认读者能辨明基线、所提方法和共同测试条件。统计对象或分母改变时，交代新的计入范围和成功判据。再对照原稿核实数字、单位、百分比与百分点、均值与中位数、样本量、分组、符号、图表编号、公式、引文和限定条件。整体比较只支持方案间差异，缺少控制其他条件的对照时，不把变化归因于某个部件。若有改前和改后两个 UTF-8 文本文件，可运行 `check`。对单篇 `.tex` / `.md` / `.txt` 草稿做体例快检（并列标题、公式称谓、定位词、结论字数、引用位次与常见口语简称），可运行 `lint`。

```powershell
& $python -B -X utf8 $entry --root $root check '改前.txt' '改后.txt'
& $python -B -X utf8 $entry --root $root lint 'main.tex'
```

`check` 比较数字、引用、单位、阈值、局部显式统计量与组别等信息。连接论文库时还查与已索引片段和笔记连续 16 字符的重合。提示需结合上下文判断。另行核对比较方向、数字归属、统计含义、结论强度和引用来源。不要把零匹配当作原创性证明。

单稿的核查报告仅供项目内复核。没有明确授权时不联网查询私有材料，也不发送或提交稿件。需要解释时，优先指出最影响理解的具体问题，说明改动如何解决它。无需附上内部检查清单、检索日志或重复总结。
