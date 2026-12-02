# 稳定决策

- 模块化单体；Python 3.12 独立环境、React/TS/Vite、PostgreSQL/pgvector/Alembic；不使用系统默认 Python 3.8，不用 sudo。
- OpenAPI 为接口唯一契约，docs/openapi.json 和前端类型从 FastAPI 生成。
- DataSource + 外部无版本 ID 确定 Work，Work + 正整数版本确定 WorkVersion；数据库唯一约束，事务导入。相同版本首次快照不被重导覆盖。
- 当前只提供公共元数据只读 HTTP 接口；导入为本地 CLI；服务绑定 127.0.0.1，PG 使用权限 0700 的 Unix socket 与 peer 认证。
- 运行环境、数据、日志、密钥均放被忽略的 .local/ 或 .env；公开文档不保存服务器私人配置。
- 上游 main 9757044 已有 Apache-2.0，保留。AstroZotero 与其上游 COPYING 分别 GPLv3/AGPLv3，未厘清前不复制代码。
- 只有真实验收才能进 TASKS Done；合成测试输入只用于单元/数据库行为验证，不作为真实导入证据。
- 当前服务器命令行 Git 无可用 HTTPS/SSH 写凭据；已连接 GitHub 插件可写。首次同步保留原本地提交分支，文件树核对相同后跟踪远端，未重写主干。
