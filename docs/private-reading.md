# 邀请登录与私人阅读（本地试用）

当前可用：一次性邀请码登录 → 从发现列表收藏 → 保存待读/在读/已读、标签、私人笔记 → 在“我的文献”按阅读状态筛选 → 导出自己的 JSON。每篇论文每个用户只有一份阅读记录；目前不建多收藏夹、分享和团组角色。论文级笔记与 PDF 原文证据分开保存；后者绑定具体文件哈希和页码/文本区间。

## 登录与使用

在服务器仓库根目录执行：

```bash
.local/runtime/bin/alembic upgrade head
.local/runtime/bin/python scripts/invite_user.py owner
cat .local/invitations/owner.txt
```

复制输出的邀请码到页面“邀请码”输入框。命令为指定 handle 建立普通用户身份；`owner` 只是用户名，不授予网页管理权限。没有公开注册、默认密码、邮箱发送或外部身份服务。邀请码有效 24 小时、只能消费一次；同名重发会替换未使用的邀请码，保留已有文献记录和会话。登录会话有效 7 天；退出后重新登录需重新生成邀请码。

运行 `scripts/invite_user.py <handle> --revoke` 可撤销该用户全部邀请与登录会话，保留阅读记录。重新发邀请码后可恢复访问。邀请码明文只存忽略的 `.local/invitations/<handle>.txt`，权限 0600；使用后可删除本地文件。不要提交或转发给非受邀者。数据库仅保存高熵随机邀请/会话令牌的 SHA256，不保存原始令牌。

前后端启动命令见 README。Mac 连接 Linux 后，在 Mac 终端使用已有 SSH 别名：

```bash
ssh -N -o ExitOnForwardFailure=yes \
  -L 127.0.0.1:5173:127.0.0.1:5173 \
  -L 127.0.0.1:8000:127.0.0.1:8000 <SSH别名>
```

浏览 `http://127.0.0.1:5173`。前端代理 API，登录后点击论文的“收藏 / 阅读笔记”，保存后才加入“我的文献”。移除会删除该用户对应的收藏、笔记和标签，页面要求确认；其他用户的记录不受影响；已上传的文档和原文证据保留，重新收藏后可继续进入。

## 数据与权限

- User 与公共 Work 独立。PersonalPaperState 以 `(user_id, work_id)` 为主键；身份完全由服务器 Cookie 会话解析，写入体不允许指定 user_id。
- 所有私有读、写、删除、筛选、分页和导出均带当前用户范围。未登录 401；对自己未收藏的论文读取/删除返回 404，不能探测别人是否收藏。
- 原始公共论文接口不返回私人字段。私人记录不进入外部元数据查询、AI 服务或公共 Git；当前没有分享入口。
- 笔记上限 20,000 字符；最多 20 个标签，每个 1–40 字符。笔记按纯文本显示；不执行用户 HTML。
- 写入使用 revision：新建提交 0，更新提交读取到的修订号。已有记录的新建冲突、旧修订保存或删除均 409，草稿留在页面供用户处理。保存过程中禁止继续修改表单，关闭未保存草稿需要确认。
- JSON 导出覆盖该用户全部收藏，不局限当前分页或筛选；带 schema_version=4、导出时间、外部标识、阅读状态、标签、笔记、修订号。也包含私人主张与证据关系，以及该用户全部文档资产和锚点（包括已移除收藏的文档），不嵌入 PDF 字节；当前不支持导回。

## 本地安全边界

会话使用 HttpOnly、SameSite=Strict、`/api` 路径 Cookie；登录/退出/私有写操作严格检查 Origin，只接受 localhost/127.0.0.1 的 5173 和 8000 端口。无 CORS 放开、无前端 localStorage 令牌。私人响应（包括拒绝请求）设置 `Cache-Control: no-store`，校验错误不回显凭据或笔记。设计依据：[OWASP CSRF 防护说明](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html)。

当前是本地 HTTP + SSH 隧道，因此 Cookie 未设置 Secure，所有服务必须继续只绑定 loopback。公网邀请部署需先完成 HTTPS、Secure Cookie、受信任域配置与部署验收；本次没有部署公网。浏览器隔离不等于防御服务器管理员，拥有数据库/文件权限的人仍能读取本机数据。

## 验证方式

```bash
.local/runtime/bin/pytest -q
.local/runtime/bin/alembic check
npm --prefix frontend run build
cd frontend
PLAYWRIGHT_BROWSERS_PATH=../.local/browsers npx playwright test --workers=1
```

后端测试使用真实 PostgreSQL、合成身份与笔记、每例回滚。浏览器测试用实际导入论文和两个临时身份，经真实 HTTP 完成登录、收藏、标签、笔记、刷新持久性、筛选、JSON 下载、跨用户拒绝访问、删除和会话撤销；结束清理测试身份和笔记，不复制真实私人资料。浏览器测试需要本地服务及已有公开论文；不以外部来源不可用为理由注入假论文。

已实现文件哈希版本、PDF.js 原页阅读及页码/文本锚点，见 [私人文档说明](private-documents.md)。Claim/Evidence和私人图谱已实现；图表坐标和版本比较后续按阶段推进。当前快照无来源版本，上传的文件哈希身份不能冒充已核验的来源版本。

JSON v4另包含私人图谱位置和相关性依据（graph_nodes），见 [私人图谱](private-graph.md)。
