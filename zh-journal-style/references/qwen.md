# 可选的千问检索

默认用本机 BGE 和 BM25。处理未公开稿件、作者偏好、原始数据或敏感问题时保留默认设置。需要在线检索时，先把需求改写成不含稿件细节的通用问题，并核对允许发送的内容。

| 选项 | 召回与排序 | 发往千问北京接口的内容 |
| --- | --- | --- |
| 不加参数 | 本地 BGE 与 BM25 融合 | 无 |
| `--rerank` | 保留本地召回，请千问重排 | 问题与每路最多 12 条候选的意图、正文 |
| `--provider qwen` | 用千问编码问题，在本机查千问向量和 BM25 | 问题，须已建好本地千问索引 |
| `--provider qwen --rerank` | 千问向量召回后再重排 | 问题、候选意图和正文 |

已有本地库时可先单用 `--rerank`，无需建千问索引。希望查询时只发问题，可在授权建库后选 `--provider qwen`。候选按融合分数选取，先重排再按需跨论文去重。章节、图表、个人偏好和原页核验仍在本机处理。多路查例可能调用多次重排，候选少于两条时跳过。

## 查询和回退

使用[技能入口](../SKILL.md#用本地库核实写法)的变量。以下命令从工作库根目录运行，第一组只读本机。

```powershell
$root = (Get-Location).Path
$python = Join-Path $root '.runtime/Scripts/python.exe'
$entry = Join-Path $root 'zh-journal-style/scripts/journal.py'
& $python -B -X utf8 $entry --root $root cloud status
& $python -B -X utf8 $entry --root $root cloud verify
& $python -B -X utf8 $entry --root $root search '引言如何尽快聚焦到具体问题？'
```

已授权发送相应内容时，按需选一条执行。

```powershell
& $python -B -X utf8 $entry --root $root search '算法计时应交代哪些环节？' --rerank --json
& $python -B -X utf8 $entry --root $root examples '消融中有一组回落，哪些结果写进正文？' --section 实验 --provider qwen
& $python -B -X utf8 $entry --root $root figures '如何用图标简化架构图？' --intent --provider qwen --rerank
& $python -B -X utf8 $entry --root $root tables '不同算法的开销怎样对照？' --rerank --fallback-local
```

- 仅支持《信息安全学报》研究型增量库。指定表号直查、普通图号定位、旧基准检索和单稿检查均无需联网。纯关键词 `--mode bm25` 可以重排，不能选择千问向量。
- 联网参数只对本次命令有效。省略它们即恢复离线。默认遇到鉴权、网络或千问索引错误会明确报错。加 `--fallback-local` 可让整个查询重新按本地方式执行，已发出的请求仍可能计费。
- 用量和回退原因写到标准错误，正常结果仍走标准输出。`search --json` 中 `score` 是融合分数，`rrf_rank` 是重排前名次，`rerank_score` 是重排分数。按结果顺序阅读，每一项都要回查来源和适用范围。

## 连接和建库

沿用工作库的 Python 3.12 环境。调用固定的[北京地域](https://platform.qianwenai.com/docs/developer-guides/getting-started/regions) DashScope 接口。使用同地域的 Windows 本机普通凭据 `zh-journal-style/DASHSCOPE_API_KEY`，持久范围为本机。鉴权时从凭据管理器读取，脚本不从环境变量、项目配置或命令行接收密钥。不要把密钥写到稿件、脚本、日志或 Git。

- [向量模型](https://platform.qianwenai.com/docs/api-reference/text-embedding/dashscope-embedding)为 `qwen3.7-text-embedding`，指定 768 维。区分文档和查询，归一化后分别在本地内容、意图两列检索，和 BGE 各用自己的向量。
- [重排模型](https://platform.qianwenai.com/docs/api-reference/rerank/dashscope-rerank)为 `qwen3.7-text-rerank`。两项均可单独使用。可先执行 `cloud probe --rerank` 联网试调，只发送固定的虚构样例和问题。

### 初建或更新千问索引

1. 运行 `cloud plan`，离线查看论文、去重条数、待发送字符、预计批次和计划码。范围包括活跃研究型实刊的原文片段、随库笔记及其检索意图。排除综述、验证与排除材料、用户手工追加规则、个人偏好和稿件。PDF 文件、文件路径和编号不作为请求字段。
2. 核实这批材料已获准外发，再按当前计划码执行建库。主库发生变化时重新核对范围。导入、撤回、切换版本或更新笔记都不会自动联网。
3. 用 `cloud verify` 核对原件摘要、向量校验值及覆盖范围。只查状态用 `cloud status`。中断时保留完整批次，重新查看计划后可以续建。缺失或过期的索引不能用于千问向量查询。

```powershell
& $python -B -X utf8 $entry --root $root cloud plan
# 核对范围、取得授权后，手动填入本次计划码
& $python -B -X utf8 $entry --root $root cloud build --confirm '<本次计划码>'
& $python -B -X utf8 $entry --root $root cloud verify
```

千问索引在 `写作库数据/千问向量/research.sqlite`，仅保存摘要、向量、校验值与发布标记。增量更新复用相同文本的向量，历史缓存不参加当前查询。完整仓库的协作快照包含一份检查过的索引副本，供开发者恢复。日常运行的索引和评测结果由 Git 忽略。快照不含密钥，在线调用仍需自行配置凭据。BGE 主库和第 4、5 版批次保持独立。

## 如何比较检索效果

日常离线回归仍用 `evaluate`。获准外发当前库的通用题后，使用 `cloud evaluate` 对比 BGE 和千问向量。再加 `--rerank` 将发送候选文本，同时比较两种召回各自重排后的表现。先核对题库中没有私稿和敏感内容。该命令会重新调用接口并计费。

开发题按目标条目，验证题按目标论文。分别看首条、前三和逐题名次变化。默认排序优先不同论文，`--rank relevance` 允许同篇结果连续出现。题库命中只衡量既定目标能否被找到，不能代表所有论文或生成稿件的质量。
