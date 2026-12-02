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
- Radar 公开快照含 arXiv 和期刊：分别以 arxiv+ID、doi+小写DOI 标识，来源 URL/文件 SHA 可追溯。版本和摘要未知时允许 NULL，前端明确显示；算法标签不进入公共事实字段。未确认版本不可建立文档锚点。
- 查询优先已确认数字版本，再按未标版本快照的来源更新时间/抓取时间排序；跨来源论文合并尚未实现。

- 导入成功不等于来源核验通过。MetadataCheck 追加保存每个 WorkVersion 的检查历史；无检查默认待核验，最新尝试决定显示状态；三字段匹配不等于科学结论可靠。原值和核验值分离，差异不自动覆盖。

- 本地试用身份：24 小时一次性邀请、7 天服务端会话；随机令牌只在数据库存 SHA256。普通用户名无管理员含义；CLI 重发邀请保留数据，--revoke 撤销全部会话/邀请。外部 API 密钥仍只能存 GitHub Secrets，与本地登录邀请分开。
- PersonalPaperState 的 (user_id, work_id) 主键同时代表个人默认收藏与阅读记录；所有 CRUD/列表/导出由会话限定 owner，不接受客户端 user_id。纯文本论文级笔记暂存在 note，未来 Annotation/Anchor 单独承载版本证据。
- 私人写请求校验固定 loopback Origin，Cookie HttpOnly/SameSite Strict，私人响应 no-store。当前 HTTP 隧道未用 Secure Cookie，公网部署前必须改为 HTTPS 并验收。
