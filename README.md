# ![zh-journal-style · 中文论文写作与审读](docs/assets/journal.svg)

<div align="center">

[试用](#使用方法) · [核稿](#稿件核查) · [实刊示例](#实刊示例) · [安装](#安装方法) · [检索](#本地检索) · [工作台](#本地论文工作台) · [开发指南](CONTRIBUTING.md) · [索引](#资料索引)

</div>

**zh-journal-style** 是一款中文论文写作技能。用 Codex 改稿时，可以对照《信息安全学报》的原文和图表。

**49** 篇研究论文 · **396** 幅图 · **26** 张表

**开发本地 RAG**　[恢复数据、运行测试和启动工作台](CONTRIBUTING.md)。首次使用可直接恢复实刊库、图文关联、3D 图谱、空个人文库和千问向量索引。离线检索和原页回读无需密钥。

## 使用方法

将这段虚构示例发给 Codex 即可试用，无需论文库。首次使用请先[安装技能](#安装方法)。

```text
用 $zh-journal-style 修改下文。
保留对照数据，删去过度概括。
只给改后正文。

所提方法在各组中均优于基线。
总体准确率从 88% 升至 91%，
噪声组准确率从 82% 降至 80%。
```

**参考改写**　与基线相比，所提方法的总体准确率由 88% 提高至 91%，但噪声组的准确率由 82% 降至 80%。

<details>
<summary><strong>更多用法</strong>　改图、写实验、复审全文</summary>

把文件名换成自己的稿件。在 Codex 中输入 `$zh-journal-style`，接上下面任一请求。

| 任务 | 可直接使用的请求 |
| --- | --- |
| [精简图中文字](zh-journal-style/references/figures.md) | 对照实刊的总图与局部图，指出哪些长句可以换成图标，哪些分支条件必须保留。先分析，不改文件。 |
| [写实验结果](zh-journal-style/references/experiments.md) | 对照消融表改写第 4 节。解释为什么选这组配置，保留重要的回落和代价，其余读数留在表里。 |
| [调整章节](zh-journal-style/references/argument.md) | 看第 3 节哪些三级标题可以合并，哪些步骤适合句内分项。保留图表引用，只给新提纲和理由。 |
| [核对数据](zh-journal-style/references/evidence.md) | 对照原始记录，逐项核实按帧和按语句统计的指标，标出分母、例外与原始行号。 |
| [只读审稿](zh-journal-style/references/reviewer.md) | 从《论文初稿.md》的结论倒查实验依据，按影响大小列出问题、章节和建议。不要修改文件。 |
| [逐项复审](zh-journal-style/references/revision.md) | 对读底稿、新稿和上轮意见，逐项列出修改依据与未解决的问题，再查摘要、图注和结论是否一致。 |

</details>

## 稿件核查

一个 `$zh-journal-style` 入口，按请求选用八个模块。实刊用来对照写法，稿件的主张、数值和引文回到作者材料核实。

| 工作阶段 | 常用任务 |
| --- | --- |
| 写作 | [组织论证](zh-journal-style/modules/writing/guide.md) · [中文改写](zh-journal-style/modules/polishing/guide.md) |
| 图表和正文 | [图内减字与成稿检查](zh-journal-style/modules/figure/guide.md) · [选择实验结果](zh-journal-style/modules/experiment/guide.md) |
| 核实证据 | [复算数据](zh-journal-style/modules/statistics/guide.md) · [核对引文](zh-journal-style/modules/citation/guide.md) |
| 送审 | [审读与汇总意见](zh-journal-style/modules/reviewer/guide.md) · [返修答复与投稿预检](zh-journal-style/modules/revision/guide.md) |

<details>
<summary><strong>看一次改图</strong>　把长句换成读者看得懂的对象和箭头</summary>

| 原图 | 改图 |
| --- | --- |
| ![原图的输出说明已经越框](测试/第6版样例/示意.svg) | ![带帧界的波形和水印比特从两路进入嵌入步骤](测试/第6版样例/改图.svg) |

按 83 mm 试排，原图的文字约 7.09 pt，右侧长句估计左右各越框 2.50 mm。改图将语音分帧和水印比特画成两路输入，保留“逐帧嵌入”这个动作，最小字号约 8.79 pt。数字是本例中的排版条件，需按实际模板复看。

[运行合成示例](测试/第6版样例/README.md) · [查看第 6 版验收](第6版升级验收.md)

</details>

## 实刊示例

**一张消融表，正文要写多少数字？** 以徐成龙等的[语音命令识别论文](写作库快照/v2/信息安全学报/论文PDF/基于扩散净化的语音命令识别对抗防御方法_徐成龙.pdf)为例，作者在 PDF 第 13 页引出实验，第 14 页给出表 8。若关注准确率和耗时，可以只写决定判断的一组对照。

> 在 GSC 数据集上，采用 WideResNet28_10，带宽固定为 1024。配置由 M6 改为 M8 后，FGSM 下的鲁棒准确率由 90.11% 提高至 91.21%，单条命令的平均推理时间由 174 ms 增至 179 ms。

准确率提高了 **1.10 个百分点**，推理时间增加了 **5 ms**。其余配置可以留在表里。要进一步推荐 M8，还需核对 179 ms 是否满足实际时延要求。

[看这条核对记录的用法](zh-journal-style/references/links.md#按写作任务回查) · [看更多实验取舍](第3版实刊对读.md#按问题选例)

## 安装方法

**只改稿或审稿**，安装技能即可，无需 Python 和论文库。运行核查脚本时先[准备命令行环境](#准备命令行环境)。**要查实刊原文和图表**，再[接入本地检索](#本地检索)。

<details>
<summary><strong>在 Windows 上安装技能</strong>　已有同名目录时停止，保留原文件</summary>

仓库已公开，无需登录即可克隆，也可以选择 **Code → Download ZIP** 下载并解压。已有仓库可跳过下载。

```powershell
git clone https://github.com/fcw20011/zh-journal-style.git
Set-Location -LiteralPath .\zh-journal-style
```

在包含 `requirements.txt` 的目录打开 PowerShell。只复制内层 `zh-journal-style` 文件夹，保留 `SKILL.md`、`manifest.yaml`、`core`、`journals`、`modules`、`references`、`templates`、`scripts` 和 `agents`。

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

看到 `True` 后，在 Codex 输入 `$zh-journal-style`。如果未出现，检查 `$HOME/.agents/skills/zh-journal-style/SKILL.md`，再重启 Codex。另见 [Codex 技能说明](https://learn.chatgpt.com/docs/build-skills)。

</details>

## 本地检索

默认检索研究型论文，排除综述。第 5 版可以从图表跳到同篇正文，分别查看实验条件、观察结果和结论的适用范围。

**可选千问检索**　日常仍用本地 BGE 和 BM25。只想改善首条结果时，可用 `--rerank` 让千问重排候选，无需另建索引。已有千问索引时，单用 `--provider qwen` 只发送问题。使用前请核对[外发范围、建库与离线回退](zh-journal-style/references/qwen.md)。

**新设备**　完整克隆后可按[开发指南](CONTRIBUTING.md#首次运行)在仓库内恢复全部索引，跳过下面三步。

**分开存放代码与数据**　若要在仓库外重建工作库，先[准备命令行环境](#准备命令行环境)，再按顺序完成以下三步。

1. [恢复第 3 版工作库](写作库快照/v3/README.md#恢复工作库)。复用第 2 版原件和第 3 版索引，核对 77 个文件。保留该窗口中的 `$root`、`$py` 和 `$cli`。
2. [构建并启用第 4 版增强](zh-journal-style/references/enhancement.md#更新与回退)。指南中的 `$python` 和 `$entry` 分别对应 `$py` 和 `$cli`。
3. [构建并启用第 5 版关联](zh-journal-style/references/links.md#更新与停用)。核验后打开返回的离线目录。复现本次解析需有 Poppler 和 pdfplumber。

**已有工作库**　已启用第 5 版可[直接查询](#查一张表和它的正文)。仍在使用第 2 版且需要保留增量时，请按[扩建指南](扩建指南.md#发布实刊对读)运行 `enrich`。

### 准备命令行环境

已有可用的 Python 环境可跳过此步。代码目录和论文工作库可以分开存放。

<details>
<summary><strong>首次配置</strong>　创建 Python 3.12 环境并安装依赖</summary>

先[安装 uv](https://docs.astral.sh/uv/getting-started/installation/)，在包含 `requirements.txt` 的目录打开 PowerShell。

```powershell
if (-not (Test-Path -LiteralPath .\.runtime)) {
    uv venv --python 3.12 .runtime
}
uv pip install --python .\.runtime\Scripts\python.exe -r requirements.txt
& .\.runtime\Scripts\python.exe -B -X utf8 .\zh-journal-style\scripts\journal.py --help
```

能看到 `status`、`search` 和 `show` 等命令即可继续。目录和关键词检索可以在没有模型时使用。混合检索与完整核验需要[准备本地模型](本地运行说明.md#第-2-版快照与本地资料)。已从快照恢复主库时，只需补齐模型，跳过旧基准的 `build`。

</details>

### 查一张表和它的正文

在仓库根目录打开 PowerShell。下面沿用[快照恢复步骤](写作库快照/v3/README.md#恢复工作库)中的路径。已有工作库时，把 `$root` 改为实际目录。

```powershell
$repo = (Get-Location).Path
$py = Join-Path $repo '.runtime/Scripts/python.exe'
$cli = Join-Path $repo 'zh-journal-style/scripts/journal.py'
$root = Join-Path $HOME 'Documents/zh-journal-v3'
& $py -B -X utf8 $cli --root $root status --quick
& $py -B -X utf8 $cli --root $root trace R23 --claim C25
```

`C25` 是上面表 8 的核对记录。用 `links --verify` 查看当前批次的离线目录，搜索 `R23 表8` 可分别打开图表页和正文页。

<details>
<summary><strong>更多查询</strong>　找同类画法、写作笔记、原文段落与冲突记录</summary>

沿用上面的 PowerShell 变量。若 Codex 已单独启动，在对话中告诉它工作库和解释器的路径。

```powershell
# 查图和实验写法
& $py -B -X utf8 $cli --root $root figures '架构图字太多，想用图标和箭头减字' --intent
& $py -B -X utf8 $cli --root $root examples '总体改善，个别组变差，应该怎么写？' --section 实验 --top 3

# 回看 R23 的表与原文，再按编号查一条写作笔记
& $py -B -X utf8 $cli --root $root trace R23 --target 表8
& $py -B -X utf8 $cli --root $root trace R23 --uid R23-089
& $py -B -X utf8 $cli --root $root show R01-W02

# 查图文冲突、配置回落与本次适用的作者偏好
& $py -B -X utf8 $cli --root $root trace R20 --claim C24
& $py -B -X utf8 $cli --root $root chain Pf6656308bc1dd843 --target 表12
& $py -B -X utf8 $cli --root $root profile --query '这次框架图只改标签'
```

只想按关键词检索，可在 `examples` 后加 `--mode bm25`。`$env:ZH_JOURNAL_HOME = $root` 可为当前窗口和子进程指定工作库。更多用法见[本地检索指南](zh-journal-style/references/retrieval.md)和[同篇回读](zh-journal-style/references/links.md)。

</details>

<details>
<summary><strong>导入新论文</strong>　预览变更、核对重复项与回退版本</summary>

在工作库的 `待导入/信息安全学报/研究型/` 放入新 PDF。新建空库先按[首次安装与迁移](扩建指南.md#首次安装与迁移)执行 `init`。在脚本与数据同目录的工作库根目录，先运行第一行预览，核对后再执行第二行。

```powershell
.\更新论文库.ps1 -Preview
.\更新论文库.ps1
```

若代码与资料分开存放，请在代码目录使用上文的变量，在 `--root $root` 后运行 `sync --dry-run`，确认后运行 `sync`。保留快照原样。

原件或标注变化后，依次核验主库、预览和关联索引。详见[扩建指南](扩建指南.md)、[新增图表登记](zh-journal-style/references/enhancement.md#登记新增图表)和[版本回滚](扩建指南.md#版本与回滚)。

</details>

## 本地论文工作台

在浏览器里导入 PDF、管理阅读笔记、回查图表，或在 3D 图谱中查看同主题论文。试着输入 `R23 表8`，分别回读正文第 13 页和图表第 14 页。答案摘取自原文或核对记录，附 PDF 页码。

已按[开发指南](CONTRIBUTING.md#启动工作台)恢复协作快照的读者可在仓库根目录准备 BGE 并直接启动。若使用独立工作库，配好[本地检索](#本地检索)和第 4、5 版批次后，将 [学术工作台](学术工作台/使用说明.md) 和 [写作库数据/知识图谱](写作库数据/知识图谱/README.md) 按相同的相对路径放到工作库。该目录下还需有 `zh-journal-style/`、`.runtime/` 和本地 BGE 模型。使用分离目录时只需补齐缺少的源码，保留已有数据目录。

1. 双击 [rebuild.cmd](写作库数据/知识图谱/rebuild.cmd)，在本机生成图谱页面。已有相符的 3D 快照可跳过。
2. 双击 [启动工作台.cmd](学术工作台/启动工作台.cmd)，浏览器会打开 `http://127.0.0.1:8765/`。
3. 新导入的 PDF 自动在本机提取文字并建立向量。个人论文、笔记和任务保存在 `写作库数据/个人文库/`，不会加入实刊学习集。共享快照中的个人文库为空。新导入的资料和本机生成的图谱页面由 Git 忽略。

[使用说明](学术工作台/使用说明.md) · [图谱操作](写作库数据/知识图谱/README.md) · [升级方案](学术工作台/升级方案.md) · [验收记录](学术工作台/验收记录.md)

## 资料索引

| 想做什么 | 从这里开始 |
| --- | --- |
| 通读一篇论文 | [研究型论文写作指南](信息安全学报/写作规则/研究型论文写作指南.md) · [单篇精读模板](信息安全学报/写作规则/研究型论文单篇精读模板.md) |
| 按写作问题找范例 | [实刊对读](第3版实刊对读.md#按问题选例) · [插图选例](第3版实刊对读.md#插图选例) · [表格选例](第3版实刊对读.md#表格选例) |
| 调整行文与体例 | [写作技能](zh-journal-style/SKILL.md) · [表述与示例](zh-journal-style/references/clarity.md) · [期刊体例](zh-journal-style/references/conventions.md) |
| 体验核查流程 | [合成稿演练](测试/第6版样例/README.md) · [第 6 版验收](第6版升级验收.md) |
| 复现或维护工作库 | [本地运行](本地运行说明.md) · [导入与回退](扩建指南.md) · [第 5 版验收](第5版升级验收.md) |

<details>
<summary><strong>版本与核验</strong>　原件、主库与图表目录</summary>

| 资料 | 内容 | 查看与核验 |
| --- | --- | --- |
| 第 2 版原件 | 49 篇研究论文、1 篇综述，另有 7 篇验证和 19 篇排除样本 | [原件与分组](写作库快照/v2/README.md) |
| 第 3 版主库 | 49 篇论文均有结构笔记。新增 204 条对读记录，含 52 条图解和 23 条表解 | [实刊对读](第3版实刊对读.md) · `coverage` |
| 第 4 版增强 | 64 幅图的预览和 16 条核对记录。按文字找图，未启用以图搜图 | [查图验收](第4版升级验收.md) · `enhance --verify` |
| 第 5 版关联 | 422 个图表条目中，414 个有正文候选，8 个仅能回查图表页 | [关联验收](第5版升级验收.md#范围) · `links --verify` |
| 第 6 版技能 | 单入口、八个模块和八条核查命令，继续使用第 5 版关联索引 | [核查示例](测试/第6版样例/README.md) · `guide --check` |

第 5 版累计 27 条核对记录，其中 23 条支持特定比较，2 条说明限制，2 条标明冲突。自动定位到的段落只提供查找线索。运行 `status` 核对当前库，`evaluate` 查看检索评测，`audit` 检查原件与向量。

</details>

**资料范围**　仓库包含 76 份未加密 PDF、[第 2 版](写作库快照/v2/README.md)和[第 3 版](写作库快照/v3/README.md)索引，以及[协作快照](CONTRIBUTING.md#数据和密钥)中的图册、关联索引、3D 图谱、空个人文库和千问向量。读取仓库即可下载这些资料。API 密钥、模型权重、运行环境、个人偏好和工作备份均不随仓库分发。

实刊用于学习写法。稿件中的数据、引文与结论须回到作者的原始材料核对。
