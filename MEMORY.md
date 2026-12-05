# 稳定决策

- 模块化单体；Python 3.12 独立环境、React/TS/Vite、PostgreSQL/pgvector/Alembic；不使用系统默认 Python 3.8，不用 sudo。
- OpenAPI 为接口唯一契约，docs/openapi.json 和前端类型从 FastAPI 生成。
- DataSource + 外部无版本 ID 确定 Work，Work + 正整数版本确定 WorkVersion；数据库唯一约束，事务导入。相同确认版本首次快照不被重导覆盖；未提供版本号的来源使用 NULL + record_digest 唯一快照，不臆造 v1。
- 公共元数据 HTTP 接口保持只读；私人阅读通过邀请身份认证后读写；公共导入和邀请签发为本地 CLI。服务绑定 127.0.0.1，PG 使用权限 0700 的 Unix socket 与 peer 认证。
- 运行环境、数据、日志、密钥均放被忽略的 .local/ 或 .env；公开文档不保存服务器私人配置。
- 上游 main 9757044 已有 Apache-2.0，保留。AstroZotero 与其上游 COPYING 分别 GPLv3/AGPLv3，未厘清前不复制代码。
- 只有真实验收才能进 TASKS Done；合成测试输入只用于单元/数据库行为验证，不作为真实导入证据。
- 当前服务器命令行 Git 无可用 HTTPS/SSH 写凭据；已连接 GitHub 插件可写。首次同步保留原本地提交分支，文件树核对相同后跟踪远端，未重写主干。
- 外部服务凭据唯一持久来源为 GitHub Secrets：ADS_API_KEY、OPENALEX_API_KEY、SEMANTIC_SCHOLAR_API_KEY。运行时环境注入、SecretStr 脱敏、固定 HTTPS 端点与请求头认证；不读取数据库 .env。
- 文献来源通过 APH_METADATA_PROVIDER 切换；现阶段仅公共元数据查询，不将第三方来源强行映射为 arXiv WorkVersion。手动 probe 工作流仅 main 可运行，普通 PR CI 不接触真实密钥。
- Radar 公开快照含 arXiv 和期刊：分别以 arxiv+ID、doi+小写DOI 标识，来源 URL/文件 SHA 可追溯。版本和摘要未知时允许 NULL，前端明确显示；算法标签不进入公共事实字段。没有文件证据的元数据快照不可建立文档锚点；实际私有文件按 SHA256 确定字节版本，不能冒充已核验的来源版本。
- 查询优先已确认数字版本，再按未标版本快照的来源更新时间/抓取时间排序；跨来源论文合并尚未实现。

- 导入成功不等于来源核验通过。MetadataCheck 追加保存每个 WorkVersion 的检查历史；无检查默认待核验，最新尝试决定显示状态；三字段匹配不等于科学结论可靠。原值和核验值分离，差异不自动覆盖。

- 本地试用身份：24 小时一次性邀请、7 天服务端会话；随机令牌只在数据库存 SHA256。普通用户名无管理员含义；CLI 重发邀请保留数据，--revoke 撤销全部会话/邀请。外部 API 密钥仍只能存 GitHub Secrets，与本地登录邀请分开。
- PersonalPaperState 的 (user_id, work_id) 主键同时代表个人默认收藏与阅读记录；所有 CRUD/列表/导出由会话限定 owner，不接受客户端 user_id。纯文本论文级笔记暂存在 note，Annotation/Anchor 独立承载具体文件版本的证据。
- 私人写请求校验固定 loopback Origin，Cookie HttpOnly/SameSite Strict，私人响应 no-store。当前 HTTP 隧道未用 Secure Cookie，公网部署前必须改为 HTTPS 并验收。

- 桌面 Web 优先，原文与证据笔记在宽屏并排；移动端只做基本可访问性，完善客户端在 Web 主要功能完成后启动。
- DocumentAsset 以 owner + Work + SHA256 去重，同一文件跨用户独立授权；固定保存页文本、解析器版本与警告。Anchor 使用 PDF 物理页（1起）、Unicode 码点区间 [start,end) 和逐字引文，归属由文档所有者确定，不跨文件自动迁移。见 docs/adr/0001-private-document-versions.md。
- 公开 WorkVersion 不被上传修改；文件与 Work 的关联由用户指定，不是来源版本认证。文件只在私有存储，当前没有 S3、OCR、图形坐标锚点或对外分享。
- 个人导出 schema_version=4，包含全部个人文档哈希、锚点、主张与证据关系，不嵌入 PDF 字节；原文件单独授权下载。移除收藏保留文档和证据，重新收藏可再次进入；当前不提供文件删除或导出重导。

- 长期开发授权覆盖一期 Paper Loop 主线；子阶段完成只记录里程碑，不结束整体 Goal。桌面 Web 稳定性优先，每次一个核心流程，新增便利功能必须证明直接主线价值，否则留 Backlog。
- 额度刷新后的续跑取决于 Goal 仍可继续、客户端调度、服务器连接和工具审批；本项目不安装轮询额度的脚本或绕过限制的机制。每次恢复先核对工作树与真实任务状态。

- 用户确认 100M 限制针对应用交付文件：全部 Git 跟踪文件 + frontend/dist + 固定模型资源，严格按 100,000,000 字节检查；数据库、开发工具/依赖另计，PDF 独立统计。不是整个开发工作区大小。构建产物内的依赖仍计入；PDF 只有现有 20 MiB 单文件限制，尚无累计配额。

- Claim / EvidenceRelation 是私人判断，不是客观引文或来源核验。关系只链接同一所有者的不可变 Anchor，(claim_id, anchor_id) 唯一；正文及全部关系共用 Claim.revision，写入先锁行核对，防止旧窗口覆盖。
- 已被主张引用的锚点不能通过 API 删除，需先解除关系；链接与删除共用 Anchor 行锁。删除主张保留原文文件/锚点。移除收藏后仍能从证据关系打开对应文档版本与页码。详见 docs/private-claims.md。

- 语义候选 all-MiniLM-L6-v2 使用官方固定修订的 quint8 ONNX，权重+tokenizer 23,513,036 字节计入交付；许可/哈希/配置在 models/minilm。推理完全本地，已接实验 Web API。
- 动态 int8 在混合批次内会改变同一文本的向量；本项目固定逐篇推理保证增量一致性。首窗基线126篇实测29篇缺摘要、85篇超过256 tokens；英文种子上纯语义未优于BM25，中文目标第40。后续已改完整分窗，中文目标仍第33；代理种子不替代研究者标注。

- 0007 Embedding 仅存公开 WorkVersion 的标题摘要，唯一版本+模型签名；签名含模型修订、预处理和推理依赖版本。完整分窗、payload token 加权聚合、L2；逐窗口推理保持量化稳定。输入或最新版本变化时，旧索引不回退冒充当前结果，重跑 index_public.py 增量更新。
- 实验检索采用 pgvector 余弦近邻与 PostgreSQL 英文 OR 词项 ts_rank_cd（按文档长度归一化2），每路50、等权 RRF k=60；不是 BM25，也不是个性化推荐。126篇/222窗口/38077 tokens 已入库，重跑0新增。种子上混合未优于语义/BM25，字面检索保持默认，科研质量仍待人工标注。

- 检索部分覆盖测试必须显式建立至少另一篇有效索引论文；不能依赖开发库现有126篇。所有论文都缺当前索引时正确返回503，CI空库与已填充开发库需分别验收。

- 论文语义邻域是即时算法视图，未持久化SemanticRelation。CTE/LATERAL在一条SQL快照里读取中心和有界近邻的最新公开版本/向量，附两端Embedding ID、输入hash、模型签名；排除自身和失效输入。无中心索引503，单中心无其他索引为空结果。默认图10个邻居，原生SVG圆形布局仅便于浏览，不表示距离/重要性；共同词干不是模型因果解释。个人相关性/布局通过独立私人表保存，不与公共事实混写。

- 0008 PersonalGraphNode以(user_id, center_work_id, work_id)为主键，保存0–1位置、私人相关性/理由及判断时两端版本/输入hash/模型签名。更新有节点级revision；公共API不读此表。只移动位置保留旧判断依据，修改/重新确认判断必须匹配当前索引；陈旧判断显示需核对，不静默更新。移除收藏不删除设置，近邻变化后不可见节点仍保留并导出。JSON v4新增graph_nodes及两端外部标识。

- 私人图谱“恢复默认”通过清空位置/判断并递增revision实现，保留空记录；不物理删行后重置revision，避免旧窗口在删除/重建后覆盖新设置。空记录不导出。该ABA问题已真实复现并有回归测试。

- 0009 CitationSnapshot绑定已匹配的Crossref MetadataCheck，CitationRelation以check_id+ordinal保留源条目和规范化目标DOI；原始响应哈希与标识/标题/作者在解析前复核。重复解析同次检查幂等，历史检查独立保留。当前视图只用最新WorkVersion及其最新Crossref检查，不回退失败前的列表；缺列表不同于空列表。目标仅精确解析为公共DOI主标识Work，无DOI/库外目标不猜测身份；不把arXiv DOI字段自动合并。入向数仅本地当前采集范围，原始重复条目保留，不能称全球被引次数或独立论文数。私人PDF/判断不参与。

- 实测Crossref参考条目存在目标DOI指向引用者自身、原始文字却描述另一资源的情况。保留原始证据并返回self_reference身份警示，页面不把它画成普通跨论文边或允许跳转回自身；不能因DOI能匹配本地Work就宣称引文已证实。当前37份快照2458条中只有这一条本地匹配，没有真实跨论文的本地边。
