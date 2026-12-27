# 引文核查

把三件事分开报告。第一，文内引用键与书目条目是否一一对应。第二，书目字段与所查来源是否一致。第三，被引原文是否支持这句话、版本是否有更正或撤回。缺少第三步的材料时标“引文支持未核”。

## 默认离线

`evidence main.tex --parts 正文.tex --bib refs.bib` 定位未定义和重复键。`refcheck refs.bib --draft main.tex --source 来源甲.json --source 来源乙.json` 比对作者顺序、题名、刊名、年份、卷期、页码和 DOI。`--key` 可重复指定。支持常规 BibTeX、具名来源记录、常见 CSL JSON 及两种接口的记录。宏、拼接、复杂姓名与同名不同版本人工核对。

```json
{"来源":"出版页摘录","记录":[{"键":"demo","题名":"示例题名","作者":["示例作者"],"年份":2025,"刊名":"示例刊名","卷":"1","期":"2","页码":"12-19"}]}
```

同一来源重复导出只算一次。按键、DOI 或规范化题名定位，再读各字段实际值。两个来源名称不同也可能共享底层数据。出现冲突要核出版方、更正记录和所引版本。未命中、单来源和字段冲突分别说明，不能据此判定文献虚假。姓名、页码或年卷不同不得直接覆盖作者条目。

## 用户要求联网核查时

只有明确需要并允许外查时，才对需要核实的公开 DOI 使用 `--key 文献键 --online crossref --online openalex`。程序只用 DOI 请求 [Crossref 书目接口](https://www.crossref.org/documentation/retrieve-metadata/rest-api/)与 [OpenAlex 条目接口](https://help.openalex.org/api/get-single-entities/)。服务访问条件可能变化，见 [OpenAlex 访问说明](https://help.openalex.org/api/authentication/)。无 DOI 或访问受限时，保留未核状态，使用已获授权的离线导出物。不得上传本地库、稿件或作者数据。

最后回到被引材料核对具体页、条件和原句。用[期刊体例](../../references/conventions.md)处理引用位置、双语著录和 DOI 显示，保留核对所需的原始元数据。
