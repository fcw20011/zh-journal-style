# zh-journal-style

用于中文研究型论文写作与审读的 Codex 技能。以《信息安全学报》为首个研究对象，从已发表论文中提炼写法，帮助作者理清研究问题、方法、实验与结论之间的关系。

## 第 5 版同篇回读

给出图表号、原文编号或核对编号，就能回到同一篇论文的图表页和解释段落。输入 `links --verify` 可查本机离线回读目录的路径。目录按图题、论文编号与写作问题检索，可直接打开原件。默认只查研究型论文。

| 使用场景 | 在 `journal.py --root <工作库>` 后追加 |
|---|---|
| 查实刊如何用图标替代框内长句 | `figures '框里写了一大段，想用图标和箭头减字' --intent` |
| 已知图表，找正文如何解释 | `trace R23 --target 表8` |
| 看准确率提高、推理变慢时该保留哪些数字 | `trace R23 --claim C25` |
| 从短片段展开同篇上下文 | `trace R23 --uid R23-089` |
| 看小数点冲突如何处理 | `trace R20 --claim C24` |

本次验收使用 49 篇研究论文、396 幅图和 26 张已登记表。27 条核对记录中 23 条支持特定比较，2 条说明限制，2 条标明冲突。图号、邻近文字和相似画法都不能单独证明结论。

主库版本仍为 3。第 4 版预览和第 5 版关联索引分别校验、独立切换。新机器先恢复主库和增强批次，再按[构建与回退](zh-journal-style/references/links.md#更新与停用)启用本地关联索引。详见[第 5 版验收记录](第5版升级验收.md)。

## 第 4 版查图与主张回查

用 `figures '架构图文字太多，怎么用图标减字？' --intent` 按画法找原图。用 `chain Pf6656308bc1dd843 --target 表12` 看取舍依据和回落的配置。用 `profile --query '这次框架图只改标签'` 查本次偏好。现有主库版本保持 3，已核增强材料单独启用。

[升级验收和试用命令](第4版升级验收.md)　·　[构建、核验与回退](zh-journal-style/references/enhancement.md#更新与回退)　·　[登记新增图表](zh-journal-style/references/enhancement.md#登记新增图表)

在工作库运行 `enhance --verify` 可查本机 64 幅图的图册路径和 8 篇论文的 16 条主张。新环境先恢复主库与原件，再构建增强批次。默认排除综述。图文矛盾不能作为结果依据。以图搜图的配对增益未达标，日常查图使用文字和已核预览。

## 第 3 版实刊对读

从[实刊对读目录](第3版实刊对读.md)按写作问题找例子。49 篇研究论文各有一条从问题到结论的阅读指引。新增 16 篇逐篇整理了摘要、引言、方法、实验和结论。图解覆盖 396 幅已标注图中的 52 幅，另有 23 个表例。正文提及页、图表页和入库片段分别定位，综述不参加。

| 想解决的问题 | 在 Codex 中可以这样问 |
|---|---|
| 图内文字太多 | 用 `$zh-journal-style` 查总图与局部图，指出哪些框可用图标代替，哪些条件必须留在图中。 |
| 实验正文像逐行念表 | 对照分组趋势和消融表，把影响配置选择的转折、退化与代价留下，标明需要核实的数据。 |
| 结论重复摘要 | 对读同一篇语音论文的摘要和结论，再看我的稿件哪些判断超出了结果。 |

新工作库请按[第 3 版恢复步骤](写作库快照/v3/README.md#恢复工作库)组合已有原件与新索引。已有第 2 版工作库可按[扩建指南](扩建指南.md#发布实刊对读)运行 `enrich`，保留本地增量。

## 增量扩建论文库

[第 2 版写作库](写作库快照/v2/README.md)收录 49 篇研究论文和 1 篇综述。另有 7 篇验证样本和 19 篇排除样本，仅用于核对。可在快照上只读检索，升级和导入请使用工作副本。

扩建时，将新论文放入工作库的 `待导入/期刊名/论文类型/` 目录。新建空库请先按[扩建指南](扩建指南.md)安装模型并执行 `init`。已有索引时，在工作库根目录运行以下命令。

```powershell
.\更新论文库.ps1 -Preview
.\更新论文库.ps1
```

也可以告诉 Codex “用 $zh-journal-style 预览并导入新论文，报告新增、重复和待复核的文件”。脚本会复用已有向量、隔离验证样本，并保留可回滚的版本。默认检索《信息安全学报》研究型论文。查阅[扩建指南](扩建指南.md)了解其他期刊、综述、规则追加和版本恢复的用法。

## 安装方法

只用 Codex 审稿或改写段落，安装 Skill 即可，无需 Python、模型或论文库。已能调用 `$zh-journal-style` 的用户可直接跳到[使用方法](#使用方法)。

### 1. 获取仓库

使用有仓库访问权限的 GitHub 账号。已安装 Git 时，在 Windows PowerShell 中运行以下命令。

```powershell
git clone https://github.com/fcw20011/zh-journal-style.git
Set-Location -LiteralPath .\zh-journal-style
```

也可以在 GitHub 选择 **Code → Download ZIP**，解压后在包含 `requirements.txt` 的目录打开 PowerShell。已有仓库的用户直接在该目录操作。

### 2. 安装到 Codex

仓库和技能目录同名。安装时只需复制**内层**的 `zh-journal-style` 文件夹。该目录应包含 `SKILL.md`、`references`、`scripts` 和 `agents`。运行下面的命令即可完成复制。若检测到同名目录，命令会停止，保留已有文件。

```powershell
$source = Join-Path (Get-Location).Path 'zh-journal-style'
$skills = Join-Path $HOME '.agents/skills'
$target = Join-Path $skills 'zh-journal-style'
$legacy = Join-Path $HOME '.codex/skills/zh-journal-style'
if (-not (Test-Path -LiteralPath (Join-Path $source 'SKILL.md') -PathType Leaf)) {
    throw '请在包含 requirements.txt 的仓库根目录运行。'
} elseif ((Test-Path -LiteralPath $target) -or (Test-Path -LiteralPath $legacy)) {
    throw '已有同名目录，请先核对已安装的版本。'
} else {
    New-Item -ItemType Directory -Path $skills -Force | Out-Null
    Copy-Item -LiteralPath $source -Destination $target -Recurse -ErrorAction Stop
    Test-Path -LiteralPath (Join-Path $target 'SKILL.md') -PathType Leaf
}
```

输出 `True` 表示已找到安装后的入口文件。在 Codex 中输入 `$zh-journal-style` 试用。如果没有出现该技能，确认路径为 `$HOME/.agents/skills/zh-journal-style/SKILL.md`，然后重启 Codex。详见 [Codex 技能官方说明](https://learn.chatgpt.com/docs/build-skills)。

## 使用方法

将以下示例发给 Codex。可以直接粘贴一段文字，也可以在打开稿件目录后给出文件名、处理范围和期望的输出。

### 个人版常用请求

| 要做什么 | 可直接发送的请求 |
|---|---|
| [精简实验](zh-journal-style/references/experiments.md) | 用 `$zh-journal-style` 对照表格改写实验段。正文只保留能说明选择的读数，写清分组例外。只给改后正文。 |
| [减少图中文字](zh-journal-style/references/figures.md) | 用 `$zh-journal-style` 找本地研究论文的同类架构图。说明哪些框可以换成图标和箭头，哪些条件必须保留。先分析，不改文件。 |
| [核对证据](zh-journal-style/references/evidence.md) | 用 `$zh-journal-style` 对照原始记录，查清哪些指标按帧统计，哪些按语句统计。标出结果、分母和例外对应的行号。 |
| [逐项复审](zh-journal-style/references/revision.md) | 用 `$zh-journal-style` 对读底稿、新稿和上轮意见。逐项说明证据和未解决的问题，再核对摘要、图注与结论。 |

[本地检索指南](zh-journal-style/references/retrieval.md)介绍如何查写作笔记、原文与图表。第 3 版将实验案例、章节与图表对读写入同一版本的全文和向量索引。案例只用于学习写法。执行 `journal.py --root 写作库路径 evaluate` 可分别查看检索命中情况和改稿检查结果。

### 试改一段实验结果

用下面的虚构数据试用，无需准备文件。

```text
用 $zh-journal-style 精简下面的实验结果。保留比较对象、数值和单位，
删去证据不足的评价。只返回改写后的段落，不检索论文库。

与基线方法相比，我们的方法使准确率从 88% 提升到 91%，
但平均推理时间也从 12 ms 增至 18 ms。由此可见，我们的方法全面优于基线方法。
```

**参考改写**

> 与基线方法相比，所提方法的准确率由 88% 提高至 91%，平均推理时间由 12 ms 增至 18 ms。

准确率提高的同时，推理耗时也增加了。保留这两项变化，读者就能判断取舍。

### 只读审查整篇论文

将 `论文初稿.md` 换成实际文件名。

```text
用 $zh-journal-style 只读审查《论文初稿.md》，不要修改文件。
先用一段话说明研究问题、方法和主要发现，再从结论倒查实验依据。
按影响大小列出需要回读或证据不足的地方，注明章节、原因和修改建议。
```

### 检查章节安排

```text
用 $zh-journal-style 检查《论文初稿.md》第 3 节。哪些三级标题可以合并为自然段，
哪些并列步骤适合用（1）（2）（3）？指出哪些术语首次出现时需要解释。
只给调整后的提纲及理由，保留原有图表引用。
```

## 接入本地 RAG（可选）

私有仓库提供[第 3 版索引与恢复说明](写作库快照/v3/README.md)，复用[第 2 版原件](写作库快照/v2/README.md)。安装命令行依赖后即可查阅目录和使用关键词检索。混合检索及完整核对还需要本地模型。未检索期刊样本时，应在审稿说明中注明。

### 准备命令行环境

在仓库根目录打开 PowerShell。首次使用时，先[安装 uv](https://docs.astral.sh/uv/getting-started/installation/)，再用以下命令创建 Python 3.12 环境并安装依赖。已有可用环境时，跳过这一步。

```powershell
if (-not (Test-Path -LiteralPath .\.runtime)) {
    uv venv --python 3.12 .runtime
}
uv pip install --python .\.runtime\Scripts\python.exe -r requirements.txt
```

运行以下命令检查安装。如果使用其他环境，把 `$py` 改为该环境中的 Python 路径。能看到 `status`、`search`、`show` 等子命令即可继续。

```powershell
$repo = (Get-Location).Path
$cli = Join-Path $repo 'zh-journal-style/scripts/journal.py'
$py = Join-Path $repo '.runtime/Scripts/python.exe'
& $py -B -X utf8 $cli --help
```

### 检查资料并检索

在同一个 PowerShell 窗口中，将 `$root` 改为实际工作库目录。可按[快照恢复步骤](写作库快照/v3/README.md#恢复工作库)复制原件与第 3 版索引，再准备 `模型/bge-base-zh-v1.5/`。

```powershell
$root = Join-Path $HOME 'Desktop/Shop/期刊写作库'
$env:ZH_JOURNAL_HOME = $root
& $py -B -X utf8 $cli --root $root status
```

确认输出中“学习集核对”为“通过”，且检索单元和向量库均有记录，再检索与写作问题最相关的三条笔记。

```powershell
& $py -B -X utf8 $cli --root $root coverage
& $py -B -X utf8 $cli --root $root examples '分组结果与总体趋势相反，应该如何报告？' --section 实验 --top 3
```

从写作笔记或同章节原文取得相应的记录编号。用 `show` 查看笔记和出处，下面以 `R01-W02` 为例。若结果不同，换成实际返回的编号。

```powershell
& $py -B -X utf8 $cli --root $root show R01-W02
```

`$env:ZH_JOURNAL_HOME` 只在当前窗口及其子进程中生效。若 Codex 已独立启动，可在对话中给出写作库和 Python 解释器的实际路径。按实际安装位置选择脚本，本页示例默认使用 `.agents/skills`。

```text
用 $zh-journal-style 查找总体趋势与分组结果不一致的写法。
先检查本地库状态，再给出样本编号、页码和适用条件。
如果找不到直接例证，请明确说明。不要改动稿件。
```

路径或索引检查失败时，先按[本地运行说明](本地运行说明.md)核对资料和依赖。已启用增量版时使用 `sync`。旧基准的 `build` 仅用于单独恢复旧库。

## 延伸阅读

| 目的 | 入口 |
|---|---|
| 让 Codex 审读或改写中文论文 | [写作技能](zh-journal-style/SKILL.md) |
| 判断如何安排章节、术语、图表和附录 | [写作判断与示例](zh-journal-style/references/clarity.md) |
| 从全文结构逐步核对段落和语句 | [研究型论文写作指南](信息安全学报/写作规则/研究型论文写作指南.md) |
| 按统一格式精读一篇论文 | [单篇精读模板](信息安全学报/写作规则/研究型论文单篇精读模板.md) |
| 接入本地资料、建立索引和运行测试 | [本地运行说明](本地运行说明.md) |

## 仓库与本地资料

此私有仓库以未加密形式保存 76 份 PDF 及[第 2 版](写作库快照/v2/README.md)和[第 3 版](写作库快照/v3/README.md)两份索引。具备仓库读取权限的人员均可下载。模型权重、运行环境、旧基准的独立建库资料和工作备份仍保留在本机。

论文样本只提供写法参考。稿件中的事实、数据、方法与结论应回到作者提供的证据核对。
