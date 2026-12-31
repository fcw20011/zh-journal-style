# 本地 RAG 开发指南

在 Windows 上用 Python 3.12 开发。完整克隆后，先用关键词检索验证论文、图表和正文的对应关系。运行工作台时再准备本地 BGE 模型。两步都不需要千问密钥。

## 首次运行

在 PowerShell 中执行下面的命令。已克隆仓库的开发者从仓库根目录开始，跳过前两行。环境管理工具为 [uv](https://docs.astral.sh/uv/getting-started/installation/)。

```powershell
git clone https://github.com/fcw20011/zh-journal-style.git
Set-Location zh-journal-style
uv venv --python 3.12 .runtime
$py = '.\.runtime\Scripts\python.exe'
$cli = '.\zh-journal-style\scripts\journal.py'
uv pip install --python $py -r requirements.txt
& $py -I -B -X utf8 .\写作库快照\restore.py
if ($LASTEXITCODE -ne 0) { throw '请先解决上面的恢复错误。' }
$env:ZH_JOURNAL_HOME = (Get-Location).Path
& $py -B -X utf8 $cli --root . examples 'R23 表8 的收益与代价' --mode bm25 --brief --top 1
```

预期能定位到 R23 的表 8。表格在 PDF 第 14 页，正文候选包括第 13 页，核对记录为 C25。可以从 [指定来源的测试](测试/test_skill_focus.py) 了解预期返回字段。

[恢复脚本](写作库快照/restore.py) 在写入前校验 200 个文件，按清单复制到当前仓库的工作目录。重复执行会跳过内容相同的文件。若个人文库或索引已有改动，脚本会停止并保留原文件。只检查时加 `--check`。已有工作库请在全新克隆中复现实验，避免混用不同版本。

## 数据和密钥

| 数据 | 快照内容 | 恢复后的用途 |
| --- | --- | --- |
| [原件](写作库快照/v2/README.md)和[主索引](写作库快照/v3/README.md) | 76 份 PDF 和第 3 版 SQLite 主库 | 默认检索 49 篇研究论文。综述、验证和排除材料单独管理 |
| [图文索引](写作库快照/协作版/写作库数据) | 第 4 版增强、第 5 版关联及 3D 图谱页面 | 直接回读图表和正文，无需首次重建 |
| [个人文库](写作库快照/协作版/写作库数据/个人文库) | 空的 `personal.sqlite`，个人论文、片段、阅读记录和导入任务均为 0 | 启动工作台后可自行导入 PDF。实刊库与个人文库各自维护 |
| [千问向量](写作库快照/协作版/写作库数据/千问向量) | `research.sqlite` 中有 6,618 条 768 维向量 | 可离线校验。在线编码问题、重排或更新向量需要开发者自己的密钥 |

快照包含可阅读的论文原件、原文片段、图表和向量。任何能读取仓库的人都能下载这些资料。论文与第三方组件各自保留原有权利，使用或再次分发前请核对相应授权。

**密钥未随仓库分发。** 默认 BM25、BGE、工作台和下方的验证命令均可离线运行。仅在使用千问在线功能时，按[千问配置说明](zh-journal-style/references/qwen.md#连接和建库)在 Windows 凭据管理器中添加普通凭据，目标名称为 `zh-journal-style/DASHSCOPE_API_KEY`。这是凭据名称。将自己的北京地域密钥保存在该凭据的密码栏。`--provider qwen` 会发送查询，`--rerank` 还会发送候选正文和意图。请先核对外发范围。

仓库不包含 BGE 模型、Python 环境、用户偏好和工作备份。运行中的个人文库、原件、索引及本机生成的图谱由 Git 忽略。后续导入的论文和笔记不会自动进入快照。请勿将密钥、日志或个人资料复制到 `写作库快照/`。

## 启动工作台

沿用上面的 PowerShell 窗口。模型脚本首次运行时从 Hugging Face 获取指定版本的模型和分词器，并校验文件摘要。已有相符文件时只做本地校验。

```powershell
& $py -B -X utf8 .\zh-journal-style\scripts\model_files.py --root .
& $py -I -B -X utf8 .\学术工作台\server.py --root . --open
```

浏览器访问 [本机工作台](http://127.0.0.1:8765/)。可检索 R23、打开表格原页并回读正文，或导入自己的 PDF。服务只监听本机回环地址。用 `Ctrl+C` 停止，详见[工作台操作](学术工作台/使用说明.md)。

## 从哪里修改

| 任务 | 入口和主要模块 |
| --- | --- |
| 命令行、问题范围与精确定位 | [journal.py](zh-journal-style/scripts/journal.py)、[edit_intent.py](zh-journal-style/scripts/edit_intent.py)、[specified_source.py](zh-journal-style/scripts/specified_source.py) |
| 文献检索、向量与排序 | [collection.py](zh-journal-style/scripts/collection.py)、[vector_store.py](zh-journal-style/scripts/vector_store.py)、[retrieval.py](zh-journal-style/scripts/retrieval.py)、[casebook.py](zh-journal-style/scripts/casebook.py) |
| 图表与同篇原文回读 | [reading_graph.py](zh-journal-style/scripts/reading_graph.py)、[link_index.py](zh-journal-style/scripts/link_index.py)、[图谱构建](写作库数据/知识图谱/build.py) |
| 工作台与个人文库 | [页面交互](学术工作台/app.js)、[HTTP 接口](学术工作台/server.py)、[文库与导入](学术工作台/shelf.py)、[问答检索](学术工作台/finder.py)、[原页渲染](学术工作台/render_page.py) |

## 提交前验证

在仓库根目录执行。前四条命令只依赖已恢复的快照和 Python 环境。运行工作台自检前先准备好 BGE。自检使用独立的临时个人文库和回环端口。

```powershell
& $py -B -X utf8 $cli --root . enhance --verify
& $py -B -X utf8 $cli --root . links --verify
& $py -B -X utf8 $cli --root . cloud verify
& $py -I -B -X utf8 -m unittest discover -s 测试 -p 'test_*.py'
& $py -I -B -X utf8 .\学术工作台\selfcheck.py --root .
git status --short
```

建议用独立分支开发。提交时说明改动解决了哪个查询或操作问题，附复现输入和测试结果。涉及索引结构的改动，请说明旧库兼容性及重建步骤。提交前检查暂存清单，保留原始快照，避免把本地运行数据带进代码变更。
