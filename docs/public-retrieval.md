# 实验性公开标题摘要检索

从“发现论文”输入英文研究问题，选择语义或混合检索。默认字面检索保留。当前功能帮助发现候选，不是个性化推荐、引文图谱、私人全文问答或来源认证。

## 输入与增量索引

0007 的 Embedding 只读取公开 Work/WorkVersion。每个 Work 取数字版本优先、再按更新时间/抓取时间/ID 排序的最新资料；来源标题摘要与已编码输入逐项相同且模型签名相同才参与查询。新版本未编码时不回退到旧版本，界面显示 indexed_total/corpus_total；非空语料完全无当前索引返回503。模型缺失/损坏明确抛错，不伪造结果或静默换模型。

模型与许可沿用 [初始基线](retrieval-baseline.md)。`title-abstract-windows-v2` 将完整输入按256-token、零重叠分窗，每窗单独进行本地 ONNX 推理；归一化窗口向量按非特殊token数加权平均，再L2归一化。缺摘要只用标题，不补造摘要。模型签名包含固定模型清单、此预处理策略及 numpy/onnxruntime/tokenizers 版本；输入 SHA256、原始字段、窗口/token数独立保留。旧索引不自动清理。

`scripts/index_public.py` 按 Work ID 游标、每20篇提交；版本+模型签名唯一，未变化输入跳过，可在失败后重跑。当前126篇真实来源元数据，29篇只有标题，共222窗口、38077 payload tokens，重跑0写入/126跳过。私人文档、笔记、主张不在索引查询中，也不发送外部AI。

## 排序与接口

GET `/api/search?q=...&mode=hybrid`：q 非空、最多200字符；mode 为 semantic/hybrid；category 与原列表一致；limit 1–50、offset 0–100。原 `/api/papers` 字面查询不变。

- 语义路：pgvector 384维 cosine distance，HNSW 索引；请求事务设置 ef_search=100、iterative_scan=strict_order，每路最多50候选。近邻仍为算法候选，未做大规模召回验收。参照 [pgvector](https://github.com/pgvector/pgvector)。
- 词项路：ASCII英文字母数字取词，PostgreSQL English 词干/停用词与 OR 查询，GIN；按 `ts_rank_cd(..., 2)` 排序，除以文档长度。它没有 BM25 的全库词频权重，不能把离线BM25成绩当作此接口的成绩。参照 [PostgreSQL 排名说明](https://www.postgresql.org/docs/17/textsearch-controls.html)。
- 混合路：两路各前50，等权 RRF：各有效排名贡献 `1/(60+rank)`；合并后最多100，重复论文不重复计数。排序后以来源/标识破同分；total 是候选数，不是全库相关数量。返回模型签名、输入策略、词项方法、两路排名、余弦值、命中词干及输入范围；余弦值和RRF均非概率。参照 [RRF](https://www.elastic.co/docs/reference/elasticsearch/rest-apis/reciprocal-rank-fusion)。

版本/输入在两路查询之间变化时重新验证候选，避免返回已过期版本。同一查询不同时间可能因公开语料/索引更新而变化，目前无查询快照分页。没有经验证的相关性阈值，域外查询也会得到近邻。

## 评估与限制（2026-12-04）

报告保留三份，不覆盖首窗基线。标签为8条英文已知正例、1条中文和1条域外工程探针，均由开发代理编写，非完整相关性标注。以下 MRR 只针对已知目标。

| 报告/方法 | 英文 seed MRR | 英文 seed recall@10 |
| --- | --- | --- |
| minilm-baseline.json：首窗语义 / BM25 | 0.810 / 0.889 | 均1.000 |
| minilm-windows.json：完整分窗语义 / BM25 / 两者RRF | 0.792 / 0.889 / 0.844 | 均1.000 |
| postgres-retrieval.json：实际HTTP语义 / PG词项混合 | 0.792 / 0.719 | 均1.000 |

实际浏览器曾发现未归一化词项分数偏向长摘要；按文档长度归一化后，指定星系形态查询的目标可排第一，但整体种子 MRR 从0.764降到0.719。这项取舍会偏向短文档，不能宣称整体质量提升或优于纯语义。保持实验标签与默认字面检索，继续收集两位研究者至少100查询及相关性标注，再决定排序策略。中文探针的目标仍第33；中文质量不达标。没有为这十条种子逐条调权或设置阈值。

完整分窗离线实测126篇编码5.696秒、22.12篇/秒；30次查询编码+内存点积 p50=2.132ms、p95=2.691ms。该次进程报告峰值RSS993260KiB，高于首次单窗记录；保留原始测量，不宣称优化了内存。此时间不含HTTP/数据库查询，不能外推10万/50万/100万容量。实际HTTP逐查询耗时与排名在对应报告中，含冷启动且不是并发性能基准。

## 复现与验收

```bash
.local/runtime/bin/python scripts/fetch_embedding_model.py
.local/runtime/bin/alembic upgrade head
.local/runtime/bin/python scripts/index_public.py
# API重启到当前代码后
.local/runtime/bin/python scripts/evaluate_search_api.py --output .local/evaluation/postgres-retrieval.json
.local/runtime/bin/python scripts/evaluate_retrieval.py --complete --output .local/evaluation/minilm-windows.json
.local/runtime/bin/pytest -q
cd frontend
PLAYWRIGHT_BROWSERS_PATH=../.local/browsers npx playwright test --workers=1
```

评估要求当前真实公开语料；HTTP错误明确失败，不变成零分/空结果。离线脚本检查已知目标存在。实际完整回归70后端/7浏览器通过；补充参数元数据后再跑3后端检索/1浏览器检索通过。包括模型真实推理、无丢失/重复token、增量幂等、版本/字段过期过滤、缺索引503、私人隔离、排序依据、分页/领域筛选与保留来源核验。0007在独立迁移库升级/检查/降至0006/再升级通过；开发数据库只升级，Alembic check无差异。契约生成、TypeScript和生产构建通过。

CI首轮暴露部分覆盖测试隐式依赖开发库论文；已显式建立第二篇合成测试论文，保持“全部无当前索引时503”的服务契约。在独立空迁移库再跑完整70项通过（5.11s），与已填充开发库的通过结果分开记录。
