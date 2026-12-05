# 来源引文与桌面有向图

发现列表和“我的文献”中的“查看引文关系”打开独立引文窗口。选择“它引用了什么”读取参考文献，“库内谁引用它”查看当前采集范围内的入向记录。实线箭头从引用者指向被引用条目；编号对应列表，默认每页20条，图中显示该页前10条。点击或键盘选择节点定位原始条目；本地 DOI 目标可继续探索并返回。引文图和算法语义图分开，原有私人相关性/布局不变。

## 来源、许可与范围

数据来自原始 Crossref JSON 响应，而非从 Radar 标签、相似向量或私人 PDF 推断。[Crossref REST API](https://www.crossref.org/documentation/retrieve-metadata/rest-api)说明元数据由成员和可信来源提交；[官方字段定义](https://github.com/CrossRef/rest-api-doc/blob/master/api_format.md)区分出向参考文献列表、出向数量和被引数量。[Crossref 已移除参考文献可见性限制](https://www.crossref.org/reports/members-with-open-references/)，参考文献公开可复用；这不授权复制出版物全文，也不代表对每一引用进行了全文审核。本项目保留出处、原始字段和响应 SHA256，不引入参考项目代码。

当前只支持以 DOI 为主标识的公共 Work。arXiv 主标识与期刊 DOI 的跨来源身份合并尚未实现，不根据一个未经核实的 DOI 字段自动合并论文/版本。元数据匹配仅覆盖标识、标题、有序作者；参考条目、引用语境和科研结论未经逐条人工确认。Crossref 可能提供 publisher 或 crossref 标注的 DOI 来源；该原始字段保留展示，不笼统宣称全部 DOI 都由作者提供。

未在本库找到目标 DOI 时保留外部条目与 DOI 链接，不凭引用字符串伪造 Work、标题、作者、日期或版本。无 DOI / 无效 DOI 的参考文献保留原始字段，不做模糊匹配。相同 DOI 的重复源条目也按原顺序保留；页面计数是条目数，不是独立论文数、重要性或全球被引次数。

## 存储与时效

0009 新增 CitationSnapshot 与 CitationRelation。快照以 MetadataCheck.id 为键，引用记录以 check_id + ordinal 为键，目标 DOI 建索引。核验记录保存 WorkVersion、采集时间、原始响应 SHA256 和来源 URL；快照保存是否提供列表、来源报告数量、实际条目数及解析入库时间。引用记录保存规范化 DOI（若有效）和原始字段。原始响应仍在忽略目录 .local/source-checks；数据库保存可查询的引文证据。已核验的 WorkVersion 是导入方元数据快照身份，不能当作出版方论文版本号。

导入前重新验证响应哈希及标识、标题、有序作者与核验记录的一致性。相同 check_id 重放不重复入库。新的来源核验是独立观察，可产生新的历史快照；查询仅取当前 WorkVersion 的最新 Crossref 检查所对应的快照，不叠加历史造成重复引用。最新失败/差异/尚未解析时，不回退旧结果冒充当前数据。旧快照仍可通过历史接口读取。

缺少 reference 列表和明确提供空列表分别处理；声明数量和实际数量不一致时保留并提示。没有列表、没有采集、失败、未知论文分别有明确状态/错误，不能把 API 失败说成论文零引用。入向查询仅使用每篇论文当前版本、最新检查的已解析列表；页面显示可用列表覆盖篇数。没有入向记录只代表本地采集范围内未找到。

## 运行与 API

先由现有来源核验流程采集 Crossref 响应，再解析已匹配的证据；不是再次从聚合站导入：

```bash
.local/runtime/bin/alembic upgrade head
# 对公开导入批次刷新权威核验；有失败/差异时退出2并保留实际响应。
.local/runtime/bin/python scripts/check_sources.py --snapshot-sha256 <导入批次SHA256>
# 即使 arXiv 核验受阻，也可以单独导入已经成功匹配的 Crossref 证据。
.local/runtime/bin/python scripts/import_citations.py
# API 重启加载新代码后，核对历史响应字节与分页 HTTP 输出。
.local/runtime/bin/python scripts/verify_citations.py
```

文件缺失、哈希不符、身份/标题/作者变化、格式异常直接报错；不会建立空的成功列表。每个快照事务提交，已有完成项可重放；源码中没有自动下载 PDF 或调用外部 AI。

- GET /api/papers/{work_id}/citations?direction=outgoing|incoming&limit=20&offset=0：当前有向条目、来源证据、覆盖范围；limit最多50。
- GET /api/versions/{version_id}/citation-snapshots：该元数据版本的历史引文快照，默认20、最多50，支持offset。
- GET /api/citation-snapshots/{check_id}：该次观察的历史参考条目，分页约束相同。

公共接口只读公开元数据与引文表。私人 PDF/笔记/Claim/Evidence/个人布局不参与来源采集、匹配或响应。JSON v4 私人导出保持原契约，引文公共接口独立。

## 实测

37份真实 Crossref 快照、2,458条源参考文献，其中2,051条可用DOI、407条无可用DOI；1条 DOI 指向引用者自身，原始文字描述另一资源；已标为来源自指待核对，不画成跨论文连线。当前没有可用于真实浏览器跨论文跳转验收的本地引用。重放0新增/37跳过。逐条HTTP输出与带哈希原始字段比对一致，126篇的入向总数/方向全部核对；报告见 [crossref-citations.json](evaluation/crossref-citations.json)。这些是已归档来源观察，不是本轮重新联网刷新，也不是全库/全球完整引文图谱。

自动化回归使用真实PostgreSQL与显式合成契约夹具，覆盖幂等、方向、未收录目标、缺列表/空列表、最新失败、历史保留、新版本隔离、错误哈希/格式、分页和私人隔离。浏览器另外使用实际已导入论文及真实Crossref条目，覆盖来源字段、图形箭头、分页、无覆盖状态及真实自指异常在两个方向的保留/提示/不绘制连线；不拦截API或插入假论文。跨论文解析方向在显式合成的真实数据库测试中验证，真实浏览器跨论文跳转仍待有对应数据后验收。

自指检查仅比较来源 DOI 与目标 DOI 的身份相等，不自动改写原始记录或猜测正确目标；人工复核/纠正需后续权限及审核流程。
