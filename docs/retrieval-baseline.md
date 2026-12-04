# 公开标题摘要检索基线

本文保留首次256-token语义/BM25对照及其原始报告，不覆盖历史基线。后续完整分窗、增量索引和实验 Web 检索已接通，见 [公开检索](public-retrieval.md)。研究者质量验收、个性化推荐与图谱尚未完成。

## 模型、许可与分发

候选为官方 [sentence-transformers/all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2)，固定修订 `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`；使用该仓库提供的 `onnx/model_quint8_avx2.onnx`，没有自行训练/转换。模型卡标注 Apache-2.0，许可与来源声明保存在 models/minilm。384 维、attention-mask mean pooling 后 L2 归一化，256-token 上限按官方配置。模型是英文通用模型，不是天文专用或多语言模型。

manifest.json 固定来源、字节数、SHA256、输入策略和推理批量。模型 23,046,789 字节，tokenizer 466,247 字节；下载后逐项验证。权重不放入 Git 历史，但属于应用交付资源，交付体积检查实际统计 models/minilm 全目录，不当作缓存排除；缺文件即失败。CI 从固定官方修订下载，没有在线推理服务。

推理使用 ONNX Runtime 1.23.2 CPU，intra threads=2、inter threads=1。Tokenizer 从本地文件加载，不执行远程代码，不发送查询、公共摘要或私人内容。脚本只查询 DataSource/Work/WorkVersion；从未读取私人文档或笔记。后续实验 API 使用同一模型的完整分窗策略，本文初始报告仍为首窗策略。

## 输入和评估方法

- 每个 Work 取现有规则下最新的 WorkVersion：数字版本优先，其次更新时间/抓取时间/ID。只读查询，不回写来源事实。
- `title-abstract-v1`：标题 strip；有非空摘要时追加两个换行和 strip 后摘要。缺摘要只编码标题，不填假摘要。记录输入哈希、截断列表；不宣称编码了完整长摘要。
- 固定每次 ONNX 推理一篇文本。初测 batch=16 的动态 int8 量化使同一句向量随同批文本变化，不适合作为增量索引的稳定输入。逐篇推理已有实测完全一致性测试；这一选择属于模型输入约定。
- 只计算每个查询对语料的得分，不构建全库两两距离矩阵。评估脚本内存上限通过最多 10k 条的显式语料限制控制范围，默认 1k；超过上限直接失败，不静默截断。该实现不是生产 ANN 索引。
- 词项对照为 BM25：k1=1.2、b=0.75、正 Robertson IDF；ASCII 字母数字分词，无停用词表。公式与默认参数参照 [Lucene BM25Similarity](https://lucene.apache.org/core/9_12_1/core/org/apache/lucene/search/similarities/BM25Similarity.html)。不是已有页面的字面子串检索。
- `docs/evaluation/retrieval-seeds.json`：8 条英文已知正例探针、1 条中文诊断、1 条域外诊断。由开发代理按公开标题编写，尚未经科研人员标注；不是完整相关性判断集。报告的 seed recall@10 / seed reciprocal rank 只描述这些已知目标，不是完整 recall/nDCG，更不能代表科研用户质量。
- 无已知目标的域外探针只记录排名和分数，指标置 null；没有据单个例子设相关阈值。向量近邻必然返回结果，不等于结果真的相关。并列得分按来源键排序。

## 2026-12-04 实测

可审计报告：`docs/evaluation/minilm-baseline.json`，包含运行时版本、模型、语料/查询哈希、各查询前十和已知目标。语料为当前 Radar 批次的 126 篇最新公开元数据，29 篇只有标题，85 篇超过 256-token 限制；摘要和权威来源核验边界不因编码而改变。

| 工程探针 | 语义模型 | BM25 |
| --- | --- | --- |
| 8 条英文 seed recall@10 均值 | 1.000 | 1.000 |
| 8 条英文 seed reciprocal rank 均值 | 0.810 | 0.889 |
| 中文射电暴探针的已知目标排名 | 40 | 无词项命中 |
| 域外烘焙探针最高语义相似度 | 0.225 | 仅保留原始排名，不给出质量结论 |

具体差异：暗能量方程探针的已知目标语义第 1 / BM25 第 9；类星体回声探针语义第 7 / BM25 第 1；缺失测光探针语义第 3 / BM25 第 1。现有证据不支持用纯语义替换词项检索。

固定逐篇推理实测：加载 0.169s、126 篇编码 2.169s（58.1篇/s）、30 次查询编码+小语料点积 p50=2.715ms / p95=3.361ms；进程峰值 RSS 169384 KiB。126×384 float32 向量原始内存 193536 字节。时间不含 HTTP、数据库索引查询或并发负载。初测 batch=16 为 4.483s、峰值 993260 KiB，且向量受批次影响；结果仅作已踩问题记录，不保留为生产策略。

不能将小语料吞吐当作 10万/50万/100万承载证据。384 维 float32 的纯向量理论体积分别约 153.6/768/1536 MB，尚不含索引和元数据；这些是算术预算，不是实测容量。

## 复现

```bash
.local/runtime/bin/python -m pip install -r requirements.lock
.local/runtime/bin/python scripts/fetch_embedding_model.py
.local/runtime/bin/python scripts/evaluate_retrieval.py --output .local/evaluation/minilm-baseline.json
.local/runtime/bin/pytest -q
npm --prefix frontend run build
.local/runtime/bin/python scripts/check_delivery_size.py
```

评估要求数据库已包含种子引用的公开论文；缺少目标明确失败。下载错误、缺模型或哈希不符明确报错，不伪造向量或切换成另一个模型。现有模型文件损坏时先人工核实，再重新下载；脚本不静默覆盖。

后续已保留这份基线并完成完整分窗与增量检索；新增报告 minilm-windows.json 为离线 BM25 融合，postgres-retrieval.json 为实际 HTTP 的 PostgreSQL 词项融合，两者不可混称。仍需两位研究者至少100条查询的正式标注，不能用十条工程探针完成 M3 的研究者验收。
