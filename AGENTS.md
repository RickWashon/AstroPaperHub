# AstroPaperHub 开发规范

每次会话先读本文件、MEMORY.md、NOTES.md，再读相关 PLAN.md / TASKS.md，检查 git status、远程分支和已有代码。在最新主干上开短期功能分支，增量开发，不覆盖他人改动、不强推。用户当前明确指令优先。

## 项目边界

面向天文/天体物理的 Paper Loop：发现 → AI 分类关联 → 个人阅读积累 → 团组讨论 → 人类同行评阅 → 作者回应 → 版本修订。核心实体与天文分类解耦。一期九个月，先两名核心开发者使用合法文献，再邀请 20–50 名科研人员。二期才考虑公开注册、身份验证、信誉、公开评价和多端客户端。

## 技术与风格

- 模块化单体：React / TypeScript / Vite；FastAPI / Pydantic；PostgreSQL / pgvector / Alembic。OpenAPI 是唯一接口契约，前端类型由其生成。
- KISS、YAGNI、Fail Fast。边界校验一次，内部信任类型；不吞异常、不用假数据或静默 fallback 冒充成功；不把外部 API 错误当空结果。
- 只做当前阶段需要的抽象、数据库约束、事务、超时和权限隔离。常规技术决策自行作出并记录，真实凭据/许可/冲突阻塞才报告。
- 项目独立环境，不用 sudo、不改系统全局配置。当前服务只绑定 loopback，数据库使用私有 Unix socket。
- 外部 arXiv 请求串行，连续请求间隔至少 3 秒。默认每次最多 50 条，不下载 PDF。

## 数据不变量

- 同一论文属于同一 Work；版本在 WorkVersion；未来 Anchor 必须绑定具体 DocumentAsset / WorkVersion。
- 公共事实、算法推断、私人判断分别存储，图谱个人布局不修改引文或语义事实。
- 聚合站只能提供发现候选；成功导入不等于权威来源已核实。核验记录与来源快照分离，明确字段范围、依据、差异与失败。科学结论由证据和人类评阅判断，不能用元数据匹配替代。
- 私人 PDF、笔记和凭据默认隔离，未经授权不进入公共语料、外部 AI 或 Git。本仓库公开；运行环境、日志和私人配置只放忽略的 .local/ 或 .env。
- ADS/OpenAlex/Semantic Scholar 密钥只持久存储于 GitHub Secrets，由运行环境临时注入。不得写入 .env、Git、前端、命令行参数或日志；SecretStr 是脱敏，不是加密。
- 不引入参考项目代码，除非逐文件验证来源与许可。AstroZotero 与上游 COPYING 差异见 docs/licensing.md。

## 验收与交接

运行相关真实测试，区分合成单元夹具与真实外部抓取。没有实测的性能不得写成达标。失败如实保留原因，Done 只收验收通过项。结束前更新 NOTES/TASKS，稳定结论进入 MEMORY；提交并推送功能分支，有条件创建 PR，不自行合并。所有 Git 内容仅限可公开工程信息。
