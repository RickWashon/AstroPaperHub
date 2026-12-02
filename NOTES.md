# 当前状态（2026-12-02，Asia/Shanghai）

分支 feat/project-bootstrap，基于 main 9757044。原仓库只有 Apache-2.0 LICENSE；现有后端/前端、迁移、测试、依赖锁和交接文档。尚未打通真实 arXiv 数据闭环，不能将本次交付称为完整 Paper Loop。

## 已验证

- 项目独立 Python 3.12.16、PostgreSQL 17.12、pgvector 0.8.1；Node 24.22.2。无 sudo / 全局配置变更。
- `alembic upgrade head` 成功，`alembic check` 无模型差异；独立新建测试库完成 upgrade → downgrade → upgrade。
- `pytest -q`：6 passed，0.84s。覆盖真实 PG 唯一约束/事务回滚、重复导入、乱序版本、最新版本查询、分类/字面关键词/分页、422 校验、Atom 解析、真实 socket 拒绝连接及本地 HTTP 503。测试数据为显式合成夹具，事务结束回滚，不是外部抓取成功证据。
- 1 条依赖弃用警告：当前 Starlette TestClient 对 httpx 的支持提示以后迁移 httpx2；没有过滤警告，不影响当前测试。
- OpenAPI 导出和 TypeScript 类型生成成功；`npm run build` 通过（Vite 6.4.6，28 modules，JS gzip 71.29kB）。npm 安装审计报告 0 vulnerabilities。
- 实际 HTTP：FastAPI health=200，papers=200/total 0；Vite 页面=200，Vite /api/papers 代理=200/total 0。数据库未灌入假文献。
- GitHub Actions 配置已编写，远端执行结果尚未核实。

## 阻塞与限制

- `python scripts/verify_live.py` 正式客户端请求官方 export.arxiv.org 返回 HTTP 403，非零退出并显示 HTTPStatusError。curl + 正式 User-Agent 同样 403；arxiv.org 官方主域名 API 重定向后仍为 403。没有替换数据源或假造成功。真实 GA 抓取、Planck v1/v2 入库与真实论文页面展示均未验收。
- Chromium 浏览器下载仍在进行；浏览器交互验证尚未完成，HTTP 200/构建通过不等于视觉验收。
- AstroZotero 与上游 COPYING 不一致；不复制参考代码，不阻碍独立开发。
- 当前为本机公共元数据切片，无用户/私有存储/AI/图谱/评阅，不具备邀请试用上线条件。

## 环境经验

默认 Python 3.8、Git 2.27，无 Docker/系统 PG/GPU 工具。未发现上级 AGENTS.md。Git init -b 不可用，使用 init + checkout。沙箱禁止外网与 Unix socket；通过权限提升完成网络访问和本地服务验证。运行状态/日志/配置仅存忽略目录。

## 下一步

1. 排查官方 arXiv API 403（网络出口或服务端策略），恢复后运行 `python scripts/verify_live.py`；不修改测试以掩盖失败。
2. 成功导入后运行 frontend/smoke.spec.ts；实际通过才将真实闭环移入 Done。
3. 建立 1k/10k 基线及增量采集；邀请试用前完成用户与私人数据隔离。
