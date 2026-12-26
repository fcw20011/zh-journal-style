# 《信息安全学报》写作库第 3 版

2026 年 12 月 26 日 · [SQLite 索引](写作库数据/文献索引.sqlite) · [工作库校验清单](SHA256SUMS) · [按问题查例](../../第3版实刊对读.md)

本版沿用[第 2 版的 76 份 PDF](../v2/README.md)。两版索引均保留，原件只存一份。仓库读者可下载未加密的原件和索引。没有打包本地模型、运行环境、写作偏好数据库或工作备份。

49 篇研究论文现在都有结构笔记。综述 1 篇单独留存，7 篇验证材料和 19 篇排除材料保持隔离。4,896 条检索单元中有 4,588 条原文。新增的 204 条对读记录包括 64 条章节笔记、16 条实验案例、49 条跨章指引、52 条图解和 23 条表解。

## 恢复工作库

先在[仓库根目录准备 Python 环境](../../README.md#准备命令行环境)。在同一目录运行下面的 PowerShell 命令。它将两处原件和新版索引复制到一个新目录，按相对于工作库的路径核对 77 个文件。可把 `$root` 改成其他尚未创建的目录。

```powershell
$ErrorActionPreference = 'Stop'
$repo = (Get-Location).Path
$v2 = Join-Path $repo '写作库快照/v2'
$v3 = Join-Path $repo '写作库快照/v3'
$root = Join-Path $HOME 'Documents/zh-journal-v3'
if (Test-Path -LiteralPath $root) { throw '请指定一个尚未创建的目录。' }
New-Item -ItemType Directory -Path $root | Out-Null
Copy-Item -LiteralPath (Join-Path $v2 '信息安全学报') -Destination $root -Recurse
Copy-Item -LiteralPath (Join-Path $v3 '写作库数据') -Destination $root -Recurse
Copy-Item -LiteralPath (Join-Path $v2 '写作库数据/原件') -Destination (Join-Path $root '写作库数据') -Recurse

$lines = @(Get-Content -LiteralPath (Join-Path $v3 'SHA256SUMS') -Encoding UTF8)
if ($lines.Count -ne 77) { throw '请核对校验清单。' }
foreach ($line in $lines) {
    $expected, $relative = $line -split '  ', 2
    $file = Join-Path $root $relative
    if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ne $expected) { throw "校验失败 $relative" }
}
$env:ZH_JOURNAL_HOME = $root
$py = Join-Path $repo '.runtime/Scripts/python.exe'
$cli = Join-Path $repo 'zh-journal-style/scripts/journal.py'
& $py -B -X utf8 $cli --root $root coverage
& $py -B -X utf8 $cli --root $root examples '结论怎样避免重复摘要？' --mode bm25 --top 1
```

`coverage` 应显示版本 3、49 篇研究型论文、204 条对读记录。关键词检索和上述命令无需模型。完整核查及混合检索请先按[本地运行说明](../../本地运行说明.md)准备模型，再运行 `audit` 和 `evaluate`。已有第 2 版工作库且希望保留本地增量时，按[扩建指南](../../扩建指南.md#发布实刊对读)运行 `enrich`，勿直接覆盖工作索引。

## 验收范围

发布时通用笔记跨篇优先检索的旧开发题前三命中 23/24，旧验证题前三命中 7/7。全部笔记混排时分别为 22/24 和 6/7。日常建议用 `examples` 分栏检索。实验对读与个人问法两组开发题各 16 道，目标均进入前三。两组新题参与过开发，不能替代独立验证。

图表选例均已定位到正文提及页。63 个关联片段含图表号，4 个只关联同篇相关片段，其余 8 个需直接回查原页。图文冲突的例子仅供学习如何核对证据。
