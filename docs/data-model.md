# 实体边界

初始 0001 建三表：DataSource（唯一 name）、Work（唯一 source_id + external_id）、WorkVersion（唯一 work_id + 正整数 version）。arXiv ID 去除 vN 后归 Work，版本数字和标题、摘要、作者、类别、DOI、时间、来源链接属于 WorkVersion。跨来源实体合并尚未实现；未来增加来源标识映射，不以标题相似自动合并。

当前采用首次观察的版本快照；相同版本重复导入不覆盖已存元数据，fetched_at 表示首次获取时间。未来若需要更新同版本的 DOI/摘要纠错，须引入明确的来源修订记录和测试。最新资料查询优先数字版本，再按来源更新时间/抓取时间/行ID排序；旧版本不会覆盖较新数字版本。

以下为实体设计，未注明已实现的部分按后续阶段迁移：

| 实体 | 边界与所有权 |
| --- | --- |
| User / Group / GroupMembership | User 已建；Group/GroupMembership 待建；身份与授权独立于公共文献 |
| DocumentAsset | 已建：具体文件、内容哈希、owner、Work 与存储键；来源 WorkVersion 映射待证据确认，默认私有 |
| CitationRelation | 可核查来源的客观引文；source/target Work 与来源证据 |
| SemanticRelation | 当前为即时算法邻域视图，未建持久表：两端版本/Embedding/输入hash、模型/参数/余弦/生成时间，不伪装引文 |
| Embedding | 已建：公开版本、输入哈希、模型/修订/预处理/维度、标题摘要向量；私人全文块索引未建 |
| Collection / PersonalPaperState | PersonalPaperState 已建；多 Collection 尚未实现，图谱判断/布局由 PersonalGraphNode 独立保存 |
| Annotation / Anchor | 已建：所有权继承 DocumentAsset；Anchor 绑定具体文件、页码/文本区间，Annotation 保存笔记；坐标后续实现 |
| Claim / EvidenceRelation | 已建：私人主张与支持/反驳/相关判断；关系指向同一所有者的确切 Anchor |
| Submission / Discussion | 提交权限与 WorkVersion；讨论范围明确为个人/团组/评阅 |
| ReviewInvitation / Review | 邀请人、受邀人、COI、状态与目标版本；AI 无评阅者身份 |
| ReviewComment / AuthorResponse | 人类评阅意见对应章节/图表/结论锚点；作者回应链接意见与修订版本 |

个人用户隔离已实现；开放团组试用前必须实现团组授权、权限负向测试；私人表查询必须受所有者/成员范围约束，不能只靠前端隐藏。文件接口用内部存储键读写，绝不以用户给定任意本机路径访问文件。

## 0002：实际来源元数据不完整

Radar 批次未提供版本号，WorkVersion.version 可空，空时 record_digest 必填且与 work_id 唯一；摘要缺失同样为 NULL，不造 v1 或假摘要。新增 metadata_source_url / metadata_snapshot_sha256 保留获取出处。查询优先确认版本，未确认快照按来源更新时间与抓取时间排序。未确认快照不能作为文档锚点。期刊 DOI 与 arXiv 分来源标识，跨来源合并待实现。详见 radar-import.md。

## 0003 来源核验历史

MetadataCheck 通过 work_version_id 绑定具体快照，保存 authority/status/checked_at/request_url/response_sha256/policy/fields/error。不存在检查时为 pending；记录只能追加，不更新 WorkVersion。最新一次失败不能沿用旧成功标记；新快照不继承旧状态。当前仅比对标识、标题、有序作者，文档版本与科研结论尚未核实。

## 0004 私人阅读

User(handle 唯一)；LoginInvitation/LoginSession 存随机令牌哈希、user_id、expires_at；用户删除时登录材料级联删除。PersonalPaperState 的复合主键 user_id + work_id 防止重复收藏，reading_status 仅 to_read/reading/read，tags 为字符串数组，note 为论文级纯文本，revision > 0，updated_at 带时区。所有私有操作在 SQL 中使用会话用户，公共 API 不关联这张私人表。

当前一篇论文一份个人笔记，与 Work 关联，不宣称属于任何 PDF 版本。Annotation/Anchor 已独立建表，以 DocumentAsset 明确字节版本，不能把本字段直接当作原文锚点。

## 0005 私有文件和证据

DocumentAsset 的 (owner_id, work_id, sha256) 唯一，storage_key 也唯一。文件不可覆盖；同时保存 byte_size、page_count、固定 page_texts、extractor 和 extraction_warnings。上传不创建/更改公共 WorkVersion；用户指定关联不构成外部来源认证。

Anchor 的 document_asset_id 指向确定的字节版本，page 为 1 起的物理页。文本锚点的 text_start/text_end/quote 全有或全空，区间使用 Unicode 码点 [start,end)，服务端与保存的页文本逐字核对。页码锚点三字段为空。一个 Anchor 对应一个 Annotation，body 和 revision 可修改，原锚点位置不可覆盖；删除 Anchor 级联删除笔记。

用户删除时其文档数据库记录、锚点和笔记级联删除；本地文件不是数据库事务的一部分，物理清理需另行处理，目前没有用户删除 HTTP 接口。移除 PersonalPaperState 不删除 DocumentAsset。所有读取、写入、文件下载和导出从会话 owner 限定范围。版本约定见 adr/0001-private-document-versions.md。

## 0006 私人主张与证据关系

Claim 保存 owner、正文和聚合 revision；EvidenceRelation 唯一 (claim_id, anchor_id)，kind 限 supports/contradicts/related，理由必填。编辑主张、增加/修改/解除关系均锁定主张并核对修订号；关系不能指向他人锚点。被引用 Anchor 的删除接口返回 409，需先解除关系；删除主张仅级联关系，保留文件/锚点。API 所有者检查及并发行锁细节见 private-claims.md。用户判断与公共 WorkVersion、引文和算法关系分离。

## 0007 公开标题摘要索引

Embedding 唯一 (work_version_id, model_signature)，保存输入 SHA256、模型清单/运行时/分窗策略、确切来源标题摘要、384维向量、窗口数与token数。HNSW 使用 cosine，GIN 对生成的英文 tsvector 建索引。源版本删除级联索引；旧模型或旧论文版本记录保留，但查询只使用当前模型签名、最新 WorkVersion 且来源字段仍一致的条目。写入分20篇提交，重跑跳过已完成输入；不建立全库两两距离矩阵，不读取私人表，不改变核验事实。

## 0008 私人图谱节点

PersonalGraphNode唯一用户+中心Work+目标Work，禁止自身，归一化x/y同时空或在0–1内，revision>0；外键用户/Work删除级联。judgment为边界类型校验的JSON，保存私人相关性/理由及两端版本/输入hash/模型签名，位置与判断均不改公共Embedding。移动时保留旧判断依据，修改判断需验证当前输入；读取时计算judgment_current。移除收藏不删除节点；恢复默认清空内容并递增修订保留空行，避免修订复用；JSON v4导出非空私人节点，含外部标识。详情见private-graph.md。
