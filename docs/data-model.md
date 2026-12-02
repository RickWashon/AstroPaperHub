# 实体边界

当前已建三表：DataSource（唯一 name）、Work（唯一 source_id + external_id）、WorkVersion（唯一 work_id + 正整数 version）。arXiv ID 去除 vN 后归 Work，版本数字和标题、摘要、作者、类别、DOI、时间、来源链接属于 WorkVersion。跨来源实体合并尚未实现；未来增加来源标识映射，不以标题相似自动合并。

当前采用首次观察的版本快照；相同版本重复导入不覆盖已存元数据，fetched_at 表示首次获取时间。未来若需要更新同版本的 DOI/摘要纠错，须引入明确的来源修订记录和测试。最新版本查询用 max(version)，不会被较晚导入的旧版本倒退。

以下仅设计，按阶段迁移，不预建空表：

| 实体 | 边界与所有权 |
| --- | --- |
| User / Group / GroupMembership | 用户、团组、成员角色；身份与授权独立于公共文献 |
| DocumentAsset | 具体文件、内容哈希、权限与存储键；关联 WorkVersion，私有默认 |
| CitationRelation | 可核查来源的客观引文；source/target Work 与来源证据 |
| SemanticRelation | 算法推断，模型/参数/得分/生成时间；不伪装引文 |
| Embedding | 版本、输入哈希、模型/修订/预处理/维度；摘要与全文块索引分离 |
| Collection / PersonalPaperState | 个人或团组收藏；用户阅读进度、标签、相关性和布局独立存储 |
| Annotation / Anchor | 笔记所有者与可见性；Anchor 绑定具体 DocumentAsset、版本与文本/页码/坐标，不仅 Work |
| Claim / EvidenceRelation | 带作者/来源的主张；支持/反驳/关联证据指向可核查 Anchor |
| Submission / Discussion | 提交权限与 WorkVersion；讨论范围明确为个人/团组/评阅 |
| ReviewInvitation / Review | 邀请人、受邀人、COI、状态与目标版本；AI 无评阅者身份 |
| ReviewComment / AuthorResponse | 人类评阅意见对应章节/图表/结论锚点；作者回应链接意见与修订版本 |

邀请试用前必须实现用户及团组授权、权限负向测试；私人表查询必须受所有者/成员范围约束，不能只靠前端隐藏。未来文件接口用存储键读写，绝不以用户给定任意本机路径访问文件。

## 0002：实际来源元数据不完整

Radar 批次未提供版本号，WorkVersion.version 可空，空时 record_digest 必填且与 work_id 唯一；摘要缺失同样为 NULL，不造 v1 或假摘要。新增 metadata_source_url / metadata_snapshot_sha256 保留获取出处。查询优先确认版本，未确认快照按来源更新时间与抓取时间排序。未确认快照不能作为文档锚点。期刊 DOI 与 arXiv 分来源标识，跨来源合并待实现。详见 radar-import.md。

## 0003 来源核验历史

MetadataCheck 通过 work_version_id 绑定具体快照，保存 authority/status/checked_at/request_url/response_sha256/policy/fields/error。不存在检查时为 pending；记录只能追加，不更新 WorkVersion。最新一次失败不能沿用旧成功标记；新快照不继承旧状态。当前仅比对标识、标题、有序作者，文档版本与科研结论尚未核实。
