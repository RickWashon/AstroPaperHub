# 可执行任务

## P0
- 恢复 arXiv 权威核验；扩展版本/日期/摘要的字段证据，不能将受阻当作通过。
- 邀请身份与私人收藏/阅读状态/笔记：先验证跨用户拒绝访问，再实现版本证据锚点和个人导出。
- 差异复核需记录处理人和理由；权限实现后再开放人工处理入口。

## P1
- 增量采集游标、全 astro-ph 分类与跨进程请求限流，测试中断续跑。
- 真实 1k/10k 数据吞吐、延迟与存储基线。
- 邀请用户、私人收藏/笔记权限隔离，先做跨用户访问负向测试。

## P2
- ADS/OpenAlex/Semantic Scholar 来源标识映射及入库。
- 评估开源 embedding，定义标注样本与检索质量基线。
- 跟进 Starlette TestClient 的 httpx2 迁移，当前警告保留。

## Backlog
- 图谱、PDF 版本锚点、证据问答、团组、同行评阅，按 PLAN 阶段推进。
- 二期公开注册、信誉、身份与公开评价，仅一期验证后启动。

## Blocked
- 三个 API Secret 尚未创建：GitHub 插件不支持 Secrets API，服务器无写凭据；需所有者在仓库 Actions Secrets 添加。工作流合入 main 后执行真实授权探测。
- 官方 arXiv API HTTP 403：官方 API 抓取与真实 v1/v2 校验；Radar 快照导入展示已通过，89 条原始来源尚未核实。恢复后运行 scripts/verify_live.py 和 frontend/smoke.spec.ts。
- AstroZotero 上游许可差异：复用代码前核实；不影响独立实现。

## Done
- 基于已有 main 9757044 初始化功能分支，保留 Apache-2.0。
- 建立 AGENTS/PLAN/MEMORY/NOTES/TASKS/README 与实体/许可文档。
- 项目独立 Python/PostgreSQL/pgvector 环境；私有 socket、peer 认证，无系统改动。
- Alembic 建表、独立库迁移回放和模型一致性验证。
- 6 项真实 PostgreSQL/本地 HTTP/解析/失败行为测试通过，合成夹具不持久化。
- OpenAPI 生成前端类型、TypeScript 检查及生产构建通过。
- 本机前后端 HTTP 与 API 代理均返回 200，空库状态真实。
- Chromium 真实空结果搜索与移动布局测试通过（1 passed），截图已检查。
- GitHub 插件同步分支，创建草稿 PR #1；远端 1e1ba47 的 CI 全部通过。
- 三个文献来源共用查询接口，环境选择与 Secret 替换、请求头认证及脱敏；20 项合成接口契约/凭据保护测试通过，完整回归 26 passed。
- Radar 批次 126 条真实来源记录入库，重导 0 新增；未知版本/缺失摘要保持 NULL，并记录出处哈希。
- 完整回归 32 passed；真实 HTTP 全批次/分页/分类核对通过；Chromium 2 passed，生产构建和迁移回放通过。

- 独立来源核验：37 条三字段匹配、89 条 HTTP 403 明确受阻；历史和来源证据可查看，原始快照不覆盖。
- 来源核验回归 39 passed、真实浏览器 3 passed、126 条 HTTP 核验历史一致、0003 迁移回放与构建通过。
