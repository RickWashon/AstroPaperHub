# 当前状态（2026-12-02，Asia/Shanghai）

分支 feat/project-bootstrap，基于 main 9757044。原仓库只有 Apache-2.0 LICENSE；现有后端/前端、迁移、测试、依赖锁和交接文档。尚未打通真实 arXiv 数据闭环，不能将本次交付称为完整 Paper Loop。

## 本次增量：外部 API 凭据封装

继续未合并的 feat/project-bootstrap / PR #1；最新 main 仍只有 LICENSE，本次依赖当前初始化代码，不重建空白骨架。新增 providers.py 统一 ADS/OpenAlex/Semantic Scholar 查询，SecretStr 运行时脱敏、固定 HTTPS 请求头认证、无重定向；provider-probe 仅手动/main/单一 Secret 注入。API 凭据不写 .env。20 项新增契约测试通过；完整回归为 26 passed、1 条既有弃用警告（0.85s）。新增契约使用合成凭据/响应，不是实际授权成功。

真实 Secrets 创建受工具权限阻塞：GitHub 插件不支持 Secrets API，服务器无 GitHub 写凭据。未持久化或通过日志输出用户提供的值；三个服务真实授权尚未验证。操作入口与名称见 docs/api-secrets.md。

## 已验证

- 项目独立 Python 3.12.16、PostgreSQL 17.12、pgvector 0.8.1；Node 24.22.2。无 sudo / 全局配置变更。
- `alembic upgrade head` 成功，`alembic check` 无模型差异；独立新建测试库完成 upgrade → downgrade → upgrade。
- `pytest -q`：6 passed，0.84s。覆盖真实 PG 唯一约束/事务回滚、重复导入、乱序版本、最新版本查询、分类/字面关键词/分页、422 校验、Atom 解析、真实 socket 拒绝连接及本地 HTTP 503。测试数据为显式合成夹具，事务结束回滚，不是外部抓取成功证据。
- 1 条依赖弃用警告：当前 Starlette TestClient 对 httpx 的支持提示以后迁移 httpx2；没有过滤警告，不影响当前测试。
- OpenAPI 导出和 TypeScript 类型生成成功；`npm run build` 通过（Vite 6.4.6，28 modules，JS gzip 71.29kB）。npm 安装审计报告 0 vulnerabilities。
- 实际 HTTP：FastAPI health=200，papers=200/total 0；Vite 页面=200，Vite /api/papers 代理=200/total 0。数据库未灌入假文献。
- GitHub Actions 在远端提交 1e1ba47 上已全部通过（run 46813176918），包括依赖安装、数据库测试、迁移、契约无漂移和生产构建。

## 阻塞与限制

- `python scripts/verify_live.py` 正式客户端请求官方 export.arxiv.org 返回 HTTP 403，非零退出并显示 HTTPStatusError。curl + 正式 User-Agent 同样 403；arxiv.org 官方主域名 API 重定向后仍为 403。没有替换数据源或假造成功。真实 GA 抓取、Planck v1/v2 入库与真实论文页面展示均未验收。
- Chromium 159 的 empty.spec.ts 已通过（1 passed，1.5s）：真实 API 空结果、搜索和 390px 移动布局无水平溢出；截图已检查。真实论文展示 smoke.spec.ts 仍需 arXiv 恢复后验证。
- AstroZotero 与上游 COPYING 不一致；不复制参考代码，不阻碍独立开发。
- 当前为本机公共元数据切片，无用户/私有存储/AI/图谱/评阅，不具备邀请试用上线条件。

## Git 交付

已通过 GitHub 插件同步分支并创建草稿 PR #1：https://github.com/RickWashon/AstroPaperHub/pull/1 。服务器 HTTPS Git 无登录凭据、SSH publickey 被拒绝；未写入新凭据。原本地提交 3b2ea9b 保留在 local/project-bootstrap-initial，远端首个提交 1e1ba47 文件树完全一致，当前功能分支跟踪远端。后续可通过插件同步，或配置服务器 Git 身份后常规 push。

## 环境经验

默认 Python 3.8、Git 2.27，无 Docker/系统 PG/GPU 工具。未发现上级 AGENTS.md。Git init -b 不可用，使用 init + checkout。沙箱禁止外网与 Unix socket；通过权限提升完成网络访问和本地服务验证。运行状态/日志/配置仅存忽略目录。验证结束后停止本次前端/后端和数据库，按 README 重新启动。

## 下一步

1. 排查官方 arXiv API 403（网络出口或服务端策略），恢复后运行 `python scripts/verify_live.py`；不修改测试以掩盖失败。
2. 成功导入后运行 frontend/smoke.spec.ts；实际通过才将真实闭环移入 Done。
3. 建立 1k/10k 基线及增量采集；邀请试用前完成用户与私人数据隔离。
