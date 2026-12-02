# 来源核验与可信度边界

成功下载、成功入库只证明数据链路可用，不证明来源内容正确。Astro Radar 仅是本批次候选发现入口。AstroPaperHub 自己执行结构校验、权威来源比对、保存核验历史；存在差异时不覆盖原记录，不自动判定哪方正确。

## 已实现

- 导入边界检查数量、唯一标识、来源 URL 与 DOI/arXiv ID 一致性，未知版本/摘要保持 NULL。
- 每个 WorkVersion 默认待核验；独立 MetadataCheck 表追加检查，不污染来源快照。新快照不继承旧快照的核验结论。
- arXiv 通过官方 API 的 id_list 查询，每批最多 50，串行至少间隔 3 秒；期刊逐 DOI 查询 Crossref。没有代理来源或静默 fallback。
- 策略 `identity-title-authors-v1` 仅比较标识、标题、有序作者列表。文本只去 HTML 标签、解码实体、NFKC、合并空白并忽略大小写，不做模糊匹配。作者缩写/顺序和数学排版差异也可能需要人工判断。
- 状态：待核验（无记录）、三项书目字段匹配、存在差异、核验受阻。缺少权威字段不算匹配；HTTP 错误、超时、无记录、响应格式错误都不能算成功。未预期的程序错误直接抛出。
- 记录检查时间、策略版本、请求 URL、响应 SHA256、逐字段原值与权威值、失败原因。响应体仅存忽略目录 `.local/source-checks/<sha>.body`；超时无响应时哈希为空。
- 列表显示该快照最新一次检查；`GET /api/versions/{id}/checks` 返回完整历史。后续失败不会沿用旧成功绿标。CLI 有差异或受阻时退出 2；每批独立提交，重复检查增加历史、不增加论文。

这些检查**不是**科学结论核实、同行评阅或撤稿检查。摘要、日期、分类、文档版本尚未比对；不能据此创建文档锚点或认定两条跨来源记录为同一论文。Crossref 元数据由出版方等注册者提交，可能与聚合站同源，不构成独立科学证据。

接口依据：[arXiv API 手册](https://info.arxiv.org/help/api/user-manual.html)、[Crossref REST API](https://www.crossref.org/documentation/retrieve-metadata/rest-api/)。

## 2026-12-02 实测

对 Radar 批次 `2026-12-01` 的 126 条快照运行：

```bash
.local/runtime/bin/alembic upgrade head
.local/runtime/bin/python scripts/check_sources.py \
  --snapshot-sha256 421dd0c571519e644d59de9ab8d74e0647117e008eacd97d798941fb0cfd0760
```

37 条 Crossref 标识/标题/作者匹配，89 条 arXiv 核验受阻（两批官方请求均 HTTP 403），0 条字段差异。126 次逐记录检查保存，命令退出 2 是准确报告受阻，不是测试失败。尚无证据证明 arXiv 的 89 条元数据与原始来源一致。

## 后续审核流程（尚未实现）

1. 恢复 arXiv 官方采集；核实版本/时间/分类及摘要，保留各字段来源，不以“多数来源一致”代替权威记录。
2. 有身份的维护者复核差异：查看双方原值与原文，记录理由和处理人；修正生成新记录，不改写历史。无权限隔离前不开放写入审核端点。
3. DOI/arXiv 关联要有原始标识依据；撤稿/更正状态单独记录，不混入科研评价。
4. 私人资料默认不进入核验请求或外部模型。科学观点的核查在 Claim/Evidence 和人类评阅流程完成。
