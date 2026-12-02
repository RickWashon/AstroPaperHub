# 当前状态（2026-12-02，Asia/Shanghai）

当前继续未合并的 feat/project-bootstrap / 草稿 PR #1；main 仍为初始 LICENSE，私人阅读依赖已有初始化代码。通过 GitHub 插件同步，服务器命令行没有 GitHub 写凭据；不强推、不合并主干。

## 最新交付：私人阅读工作流

- 迁移 0004：User、LoginInvitation、LoginSession、PersonalPaperState。24 小时一次性邀请，7 天 Cookie 会话，支持退出和 CLI 全部会话撤销；令牌仅存哈希。
- 发现页面可收藏；“我的文献”保存待读/在读/已读、标签和论文级私人笔记，按状态筛选、分页、编辑、删除并导出个人 JSON。
- 每个操作由会话限定用户；拒绝输入 user_id；公共 API 不返回私人字段。写入校验 Origin，私人响应 no-store；revision 冲突 409，不静默覆盖。笔记不会发送外部服务。
- 登录、Mac SSH 转发与完整边界见 docs/private-reading.md。已准备本地 owner 试用邀请，忽略文件权限 0600；过期或使用后通过同名 CLI 重发，不重置阅读数据。
- API 127.0.0.1:8000、前端 127.0.0.1:5173 当前保留运行；若执行会话退出，按 README 重启。现阶段只支持 loopback HTTP + SSH 隧道，不开放公网。

## 实测与修复

- 52 项后端测试通过（1.47s），仅保留既有 Starlette/httpx 弃用警告；覆盖身份生命周期、双用户 CRUD/导出隔离、非法 Origin、修订冲突、参数边界。
- 全部 Chromium 4 passed（5.8s）；新增 CLI 撤销后私人阅读用例再次通过（1 passed / 4.1s）。用现有真实论文和两个临时身份完成登录、收藏、笔记/标签、刷新持久性、筛选、导出下载、同文不同笔记、删除隔离和移动布局；未伪造论文响应。截图已检查。
- 先前浏览器测试因下拉框/已有笔记的隐式标签匹配失败；已改为显式 label 关联。清理逻辑调整为先删除临时身份再关闭浏览器，避免超时留下账号；中断时残留的两个测试身份已精确删除。初次在错误 cwd 执行导致浏览器路径错误，按 frontend 目录重跑通过。
- Alembic check 无差异；独立库 0004 升级/降级/再升级通过。OpenAPI 声明 Cookie 身份，类型生成/TypeScript/Vite 构建通过，JS gzip 74.71kB。
- 自动审批曾因工作区额度耗尽中断，恢复后完成上述测试；未绕过审批。

## 现有真实数据与来源边界

- Radar 批次日期 2026-12-01、生成时间为北京时间 12 月 2 日；126 条来源快照（89 arXiv、37 期刊），重复导入新增 0。GA 61/CO 42（交叉分类），journal 37。
- 126 条无版本、29 条无摘要，均为 NULL。公开元数据原文件只保存在忽略目录，SHA 和导入复现见 docs/radar-import.md。
- 权威来源检查：37 条期刊 DOI/标题/有序作者与 Crossref 匹配，89 条 arXiv 两批均 HTTP 403，明确受阻。检查策略、历史和证据见 docs/source-verification.md。摘要/日期/分类/文档版本及科学结论尚未核实。

## 下一步与阻塞

1. 合法文件私有存储、确定文档版本和 Anchor，再连接 Claim/Evidence；当前笔记只关联 Work，不宣称定位原文证据。
2. 恢复 arXiv 官方核验和版本抓取；差异人工处理需额外明确维护者权限，普通邀请用户没有审核权限。
3. ADS/OpenAlex/Semantic Scholar 封装已实现，但三个 GitHub Secret 尚未创建；插件不支持 Secrets API，真实授权尚未验证。值没有写项目文件。
4. 多收藏夹、导出重导、AI、图谱、团组与评阅尚未实现；AstroZotero 上游许可差异未解决，未复制参考项目代码。
