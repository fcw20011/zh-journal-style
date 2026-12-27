# 用一份合成稿复核八个模块

本目录中的观测、稿件、图和书目均为测试材料，不用于论文引用。两张图独立演示结构图减字，与示例稿中的统计图没有对应关系。

在含 `requirements.txt` 的目录按[运行说明](../../本地运行说明.md)准备环境。以下演练仅使用本目录和技能源码，无需论文库、模型或网络。它把中间文件写入新建的系统临时目录，在结束时清理。

```powershell
$py = '.\.runtime\Scripts\python.exe'
$cli = '.\zh-journal-style\scripts\journal.py'
$ex = '.\测试\第6版样例'
& $py -B -X utf8 "$ex\演练.py"
```

## 从记录到结论

[示例稿](示例稿.md)对照两种配置。[记录](记录.csv)里每组有 4 条有效记录，S1 重复观测，统计单位是 3 个会话。第 10 行不入组。[统计计划](统计.json)明确了两种计算方式。

| 读数 | 甲 | 乙 | 能写进正文的判断 |
| --- | --- | --- | --- |
| 合并检出率 | 28/40 = 70.00% | 30/40 = 75.00% | 提高 5.00 个百分点，变化来自 S1，其余两个会话持平 |
| 会话等权平均时延 | 14.00 ms | 16.00 ms | 三个配对会话均增加 2.00 ms |

一种简短写法如下。

> 在 3 个配对会话中，乙的总体检出率较甲提高 5 个百分点，增量来自 S1，另两个会话的检出率不变。乙在每个会话中的平均时延均增加 2 ms。

该段展示数字取舍。样本量小且没有显著性检验，不能由总体变化推及全部会话。逐条核稿使用原始示例稿中的位数和措辞。若改写，应同步更新统计计划和[论证定位](论证.json)。

```powershell
$out = Join-Path ([System.IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString('N'))
New-Item -Path $out -ItemType Directory | Out-Null
& $py -B -X utf8 $cli guide '复核实验结果与结论，别改正文' --check
& $py -B -X utf8 $cli stats "$ex\记录.csv" --plan "$ex\统计.json" --draft "$ex\示例稿.md" --out "$out\复算.json"
& $py -B -X utf8 $cli argument "$ex\示例稿.md" --map "$ex\论证.json" --stats "$out\复算.json"
```

应有 7 处已绑定读数、2 项论证差值。`--out` 只写新文件。手动运行时报告保留在 `$out` 中。

## 看图和书目里故意保留的问题

| [示意图](示意.svg) | [改图](改图.svg) |
| --- | --- |
| ![原图说明堆在左框，右框长句越过边界](示意.svg) | ![用分帧波形和比特输入表达嵌入过程](改图.svg) |

```powershell
& $py -B -X utf8 $cli figcheck "$ex\示意.svg" --width-mm 83 --min-pt 8
& $py -B -X utf8 $cli figcheck "$ex\改图.svg" --width-mm 83 --min-pt 8
& $py -B -X utf8 $cli refcheck "$ex\书目.bib" --source "$ex\元数据甲.json" --source "$ex\元数据乙.json"
```

原图有 4 处字号偏小，左框分行累计 20 个字符，右框长句越过边缘。改图保留两个输入，用箭头交代汇合点。字号和越界量来自 SVG 的几何估计，必须复看实际成稿。[合成书目](书目.bib)的页码末页为 19，[来源甲](元数据甲.json)写 19，[来源乙](元数据乙.json)写 18。应看到字段和来源间差异。

## 走一遍返修

[演练脚本](演练.py)按实际文件字节生成审读材料清单，再构造两份模拟意见。它们只用于验证接口。先读[修订稿](修订稿.md)第 11、14 行，再核[逐条回复](回复.json)。两条都有回复，未由复核人确认，仍有两条未结。预检有意要求未附上的正文 PDF，应同时报告未结意见和缺交付件。

换成自己的文件前，按[审读说明](../../zh-journal-style/modules/reviewer/guide.md)准备真实意见，按[返修说明](../../zh-journal-style/modules/revision/guide.md)区分投稿件、仅核对用材料与内部报告。

[返回写作库](../../README.md)
