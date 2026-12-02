# 当前状态（2026-12-02，Asia/Shanghai）

当前在未合并的 feat/project-bootstrap / 草稿 PR #1 增量开发；main 仍为初始 LICENSE。代码同步通过 GitHub 插件，服务器命令行 Git 无 HTTPS/SSH 写凭据。

## 已导入：126 条来源快照（非完整 Paper Loop）

按用户指定从 astro.ricktu.com 的公开 radar.json 导入 126 条：89 arXiv、37 期刊。网站批次日期为 2026-12-01，顶层生成时间换算北京时间为 12 月 2 日；不是全部于 12 月 2 日发表。首次新增 126，重复导入新增 0。数据库现有 126 个来源记录。

- GA 61、CO 42（存在交叉分类）、journal 37。
- 126 条无版本号、29 条无摘要，均存 NULL，页面明确提示；不伪造 v1/摘要。
- 迁移 0002 增加未知版本快照、记录摘要哈希和实际元数据来源；arXiv/DOI 身份分开，不做未经核实的跨来源合并。
- 原始快照保存在忽略目录 `.local/imports/astro-radar/2026-12-01-421dd0c5.json`，复现与完整 SHA 见 docs/radar-import.md。

## 验证结果

- 32 项后端测试通过（0.93s），保留 1 条 Starlette/httpx 弃用警告。
- Alembic check 无差异；独立空库 0002 升级/降级/再升级通过。
- 真实 HTTP 全部 126 条逐字段核对、7 页无遗漏/重复，分类/关键词正确；11 请求约 0.134s，非容量压测。
- Chromium 2 passed（2.6s）：真实列表、分页、期刊/GA 筛选、空搜索、摘要和 390px 移动布局，截图已检查。
- OpenAPI 类型生成、TypeScript 检查、Vite 构建通过（JS gzip 71.42kB）。
- 首次 nohup 启动未能保留子进程，连通性检查明确失败；改为持续会话启动后重新验证通过。当前后端 127.0.0.1:8000、前端 127.0.0.1:5173 留作用户测试，数据库使用既有私有 socket；Mac 需 SSH 转发。若会话进程退出，按 README 启动即可，数据已持久化。

## 仍未完成

- 官方 export.arxiv.org 返回 403；原 verify_live.py 的真实 arXiv 版本校验尚未通过。本次 Radar 为用户明确指定的数据入口。
- ADS/OpenAlex/Semantic Scholar 查询封装及 20 项凭据保护契约测试已实现；GitHub 插件不支持 Secrets API，三个 Secret 尚未创建，真实授权未验证。值未写项目文件，说明见 docs/api-secrets.md。
- AstroZotero 与上游许可差异未核实，本项目未复制参考源码。
- 私人文献、用户/团组权限、AI、图谱和评阅尚未实现。

## 最新修正：独立来源核验

- 新增 MetadataCheck 和迁移 0003，按快照保存核验状态、策略、字段差异、时间、请求及响应哈希，原值不覆盖。默认待核验；页面可以展开依据并查看历史。
- 真实 126 条核验：37 条 Crossref 的 DOI/标题/有序作者匹配；89 条 arXiv 两批均 HTTP 403，明确受阻。CLI 退出 2；无“全部通过”结论。
- 仅三字段比对，摘要/时间/分类/文档版本及科学结论不在核验范围。详情与命令见 docs/source-verification.md。
- 最新回归：39 passed（1.00s，仅既有 Starlette 弃用警告）；Alembic check 无差异，独立库 0003 升/降/再升通过；真实 HTTP 126 条状态与历史一致。Chromium 3 passed（3.3s）；修正测试自身相对 URL 未指定基址后重跑通过。移动截图已检查，OpenAPI/类型生成及生产构建通过。

## 下一步

1. 恢复 arXiv 权威来源检查，补版本与字段级核验；设计带处理人/理由的差异复核操作。
2. 优先实现邀请身份、私人收藏、阅读状态和笔记，测试跨用户隔离；随后打通可定位原文证据与导出。不要把继续增加论文列表当作 Paper Loop。
3. GitHub Secrets 和官方 API 的既有阻塞仍存在。
