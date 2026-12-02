# Astro Radar 真实批次导入

2026-12-02 从用户指定网站的 [公开快照](https://astro.ricktu.com/data/radar.json) 下载，未复制网站源码或使用其算法标签充当事实。数据只保存在本地数据库和忽略目录，不提交全文元数据到 Git。

## 本次批次

- 网站 `daily.releaseDate`：2026-12-01；顶层生成时间：2026-12-01T21:23:32.024Z（北京时间 12 月 2 日 05:23）。不改写成“全部发表于今天”。
- 126 条唯一记录：89 篇 arXiv、37 篇期刊；GA 61、CO 42（交叉分类），期刊 37。
- 全部未提供版本号，保存 NULL，展示“版本未标注”。29 篇期刊没有摘要，保存 NULL，展示“来源未提供摘要”。不补假数据。
- 原始文件 SHA-256：`421dd0c571519e644d59de9ab8d74e0647117e008eacd97d798941fb0cfd0760`。
- 本地留存：`.local/imports/astro-radar/2026-12-01-421dd0c5.json`；验证报告 `.local/radar-verification.json`。
- 首次入库 126、重导新增 0。真实 HTTP 分页核验全部标题/摘要/作者/来源；7 页记录无遗漏/重复，分类与搜索结果正确。本次 11 个串行 HTTP 请求约 0.134s，仅为本机小样本，不代表容量压测。

## 可复现操作

在仓库根目录，数据库已运行且迁移到 head：

```bash
export PATH="$PWD/.local/runtime/bin:$PATH"
alembic upgrade head
python scripts/import_radar.py \
  --snapshot .local/imports/astro-radar/2026-12-01-421dd0c5.json \
  --release-date 2026-12-01 --expected-count 126
# 需后端监听 127.0.0.1:8000；该校验用于此批次作为唯一数据集的测试库
python scripts/verify_radar.py \
  --snapshot .local/imports/astro-radar/2026-12-01-421dd0c5.json \
  --release-date 2026-12-01 --expected-count 126
```

新机器可从上述公开 URL 下载到忽略目录，但实时快照会变化；必须核对 releaseDate/total，不能把新数据冒充本批次。导入器在日期、条数、唯一 ID 或来源 URL 不一致时直接失败，整批事务原子提交。

## 身份与版本语义

arXiv 记录沿用 `DataSource=arxiv` + 无版本 ID；期刊记录用 `DataSource=doi` + 小写 DOI，不能伪装 arXiv。相同论文跨 arXiv/DOI 的自动合并未实现，本次统计为 126 个来源记录，不声称已去除跨来源的同一研究成果。

新增迁移 0002 允许 WorkVersion 保存尚未确认版本的元数据快照：`version=NULL` 时必须有 `record_digest`；其唯一约束保证相同元数据重导不新增。摘要缺失允许 NULL。`metadata_source_url` 与 `metadata_snapshot_sha256` 记录实际获取来源；重复记录保留首次导入的来源快照，不因不同下载时间新增。

已验证的数字版本优先于未标版本快照；未标版本之间按来源 updated_at、fetched_at、ID 排序。新的无版本快照不能冒充已确认的新修订。后续解析具体文档版本后再对齐，未确认版本不得作为段落/图表锚点的目标。迁移降级遇到 NULL 数据会明确失败，不会伪造 v1 或空摘要；当前含真实数据的库不要直接降级。

## 实测与边界

32 项后端测试通过；Alembic check 无差异，独立空库迁移升级/降级/再升级通过；OpenAPI/TypeScript/Vite 构建通过。Chromium 2 项测试通过，覆盖真实论文展示、分页、期刊/GA 筛选、空搜索、摘要和移动端无水平溢出，截图已检查。

官方 arXiv API 的 403 尚未解决；本次是明确授权的 Astro Radar 数据入口，不是对原抓取失败的静默 fallback。原 verify_live.py 的官方 API 双版本验证仍待完成。
