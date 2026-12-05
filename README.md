# AstroPaperHub

天文学 AI 辅助文献发现与科研知识管理平台，目标是贯通 Paper Loop。当前已通过用户指定的 Astro Radar 快照导入 126 条真实来源记录（89 arXiv、37 期刊），支持真实列表测试；官方 arXiv API 仍受 HTTP 403 阻塞。已实现：arXiv `astro-ph.GA` / `astro-ph.CO` 公开元数据导入、论文版本去重、FastAPI 查询、React 检索与摘要展示。已加入邀请登录、私人收藏、阅读状态、标签、笔记和个人 JSON 导出。已接入私人 PDF 阅读、文件版本、原文证据笔记及跨文献研究主张；已接入实验语义检索、局部语义关联图和来源引文有向图；个性化推荐、完整引文图谱、团组和评阅尚未实现。桌面 Web 优先，完善客户端在 Web 主要功能完成后推进。当前仍为本地试用，不部署公网。

## 目录

```text
backend/astropaperhub/   FastAPI、arXiv 解析/导入、数据库模型
backend/migrations/     Alembic 迁移
backend/tests/          PostgreSQL 行为与边界测试
frontend/               React + TypeScript + Vite
scripts/                本地数据库、配置、OpenAPI、真实验收
docs/                   数据模型、许可核查、生成的 API 契约
```

## 本地启动

要求 Node.js 22+、Python 3.12、PostgreSQL 17 + pgvector 0.8。当前服务器使用项目内 micromamba 环境，不动全局环境。已有 micromamba 可直接执行下述命令；没有时按 [官方安装说明](https://mamba.readthedocs.io/en/latest/installation/micromamba-installation.html) 下载到 `.local/bin/`。

```bash
# 仓库根目录；首次安装
MAMBA_ROOT_PREFIX="$PWD/.local/mamba" .local/bin/micromamba create -y -p "$PWD/.local/runtime" -f environment.yml
export PATH="$PWD/.local/runtime/bin:$PATH"
python -m pip install -r requirements.lock
python -m pip install --no-deps -e .
python scripts/fetch_embedding_model.py
npm --prefix frontend ci
python scripts/configure-local.py
bash scripts/local-db.sh start
createdb -h "$PWD/.local/socket" -p 55432 astropaperhub
alembic upgrade head
aph-ingest --category astro-ph.GA --limit 5
uvicorn astropaperhub.api:app --host 127.0.0.1 --port 8000
```

另一个终端：

```bash
npm --prefix frontend run dev
```

浏览 [本机页面](http://127.0.0.1:5173) 和 [API 文档](http://127.0.0.1:8000/docs)。远程服务器需自行建立 SSH 本地端口转发，不能把远程 loopback 当本机地址。

之后启动只需激活 PATH、启动数据库（若已运行则不要重复 start）和两个服务。停止应用用 Ctrl-C，停止数据库 `bash scripts/local-db.sh stop`。数据库采用当前 OS 用户 peer 认证，仅私有 Unix socket；`.env` 自动生成并忽略，已有配置不会覆盖。另一台机器可配置自己的 PostgreSQL `DATABASE_URL`，迁移需具备创建 vector 扩展权限。

导入每次最多 50 条；多次调用之间至少等待 3 秒。请求失败非零退出并保留堆栈，不返回“空数据成功”。目前同一版本只保留首次快照；不自动刷新同版本的后续元数据纠错。

## 验证与接口更新

```bash
export PATH="$PWD/.local/runtime/bin:$PATH"
pytest -q
# 访问真实 arXiv，写入 5 篇 GA 与 Planck 论文 v1/v2；重复执行无新增重复版本
python scripts/verify_live.py
python scripts/export_openapi.py
npm --prefix frontend run generate:api
npm --prefix frontend run build
# 后端和 Vite 均运行后；首次需下载浏览器
cd frontend
PLAYWRIGHT_BROWSERS_PATH=../.local/browsers npx playwright install chromium --no-shell
PLAYWRIGHT_BROWSERS_PATH=../.local/browsers npx playwright test empty.spec.ts --workers=1
# 先成功导入真实文献（Radar 快照或官方 arXiv），再运行论文展示测试
PLAYWRIGHT_BROWSERS_PATH=../.local/browsers npx playwright test smoke.spec.ts --workers=1
```

pytest 使用真实 PostgreSQL，每个数据库用例在事务内回滚；合成夹具明确标记。网络失败测试使用真实本地 socket 与 HTTP 503 服务，不替代 `verify_live.py` 的外部抓取。后者网络受阻会直接失败。浏览器测试使用真实 API，不拦截或注入假响应。详细实测结果和限制见 [NOTES.md](NOTES.md)。

变更 API 后同时提交生成的 `docs/openapi.json` 和 `frontend/src/api.d.ts`。Python 精确依赖在 `requirements.lock`，前端在 `package-lock.json`。运行数据、日志、浏览器和依赖都在忽略目录；不提交私人论文与凭据。

开发规范：[AGENTS.md](AGENTS.md)；路线图：[PLAN.md](PLAN.md)；实体：[docs/data-model.md](docs/data-model.md)；许可：[docs/licensing.md](docs/licensing.md)。保留仓库既有 Apache-2.0；本次未复制参考项目代码。

## ADS / OpenAlex / Semantic Scholar

已提供可切换的公共元数据查询封装；通过 `APH_METADATA_PROVIDER` 选择来源，三个 API 密钥仅由 GitHub Secrets 注入后端运行环境。创建/替换 Secret、手动连通性探测及当前权限阻塞见 [密钥管理说明](docs/api-secrets.md)。真实凭据不写入 `.env` 或前端；这三个来源尚未接入文献入库/页面，也未完成真实授权验证。

## 已导入的 126 篇测试论文

批次日期 2026-12-01，来自 Astro Radar 在北京时间 12 月 2 日生成的公开快照。支持 GA/CO/期刊筛选、分页、摘要展开；未知版本和缺失摘要明确提示。数据在当前服务器 PostgreSQL 中持久化，未提交到 Git。重导与真实 API 校验命令见 [Radar 导入记录](docs/radar-import.md)。代码更新后先运行 `alembic upgrade head`；此批含 NULL 版本数据，不能直接降级到 0001。

## 来源核验与产品边界

当前是发现/导入/核验基础原型，不是完整科研知识平台。每篇可展开“来源核验”查看范围、失败原因、依据和历史。本批次 37 条期刊的 DOI、标题、作者与 Crossref 匹配；89 条 arXiv 因官方 HTTP 403 仍未核实。摘要、日期、版本与论文结论未获认证。[核验流程与运行命令](docs/source-verification.md)。

已实现有用户隔离的收藏、阅读状态、标签、私人笔记和 JSON 导出；支持上传合法 PDF 并建立绑定文件哈希的页码/文本证据锚点。升级本地代码后运行 `.local/runtime/bin/alembic upgrade head` 并重启 API。

## 试用私人阅读空间

在服务器仓库根目录生成一次性邀请码（24 小时有效）：

```bash
.local/runtime/bin/python scripts/invite_user.py owner
cat .local/invitations/owner.txt
```

在页面粘贴邀请码登录，点击论文上的“收藏 / 阅读笔记”，保存后到“我的文献”查看、筛选或导出。已有身份重发邀请码保留阅读数据；退出或会话过期后可同名重发。撤销该用户全部会话：`.local/runtime/bin/python scripts/invite_user.py owner --revoke`。

邀请码不入 Git，数据库只保存令牌哈希；本地文件权限 0600。完整操作、Mac SSH 转发、权限边界与测试说明见 [私人阅读说明](docs/private-reading.md)。论文级笔记关联 Work；原文证据单独绑定上传 PDF 的确切字节版本，尚无图表坐标锚点。

## 桌面 PDF 阅读与原文证据

登录后点击论文卡片的“收藏 / 阅读笔记”，先点“保存到我的文献”，再在弹窗下方“私人 PDF 与原文证据”选择本机有权上传的文件，勾选授权并点击“导入私人 PDF”。Mac 浏览器直接选择 Mac 文件，文件会上传到 Linux 服务器的私人存储。导入后选择文档版本，桌面宽屏左侧查看原页、右侧选择提取文字并写证据笔记；不选文字则保存页码锚点。“回到原页”定位该文件的物理页。新文件不会覆盖旧文件或迁移旧锚点。

相同用户、论文和内容哈希重复导入只保存一份。文件关联由上传者确认，平台不据此宣称已核实 arXiv/出版社版本。JSON 导出包含文件哈希和证据，PDF 本身通过“下载原文件”获取。移除收藏会保留文档和原文证据；重新收藏可继续访问。

单文件上限 20 MiB / 300 页；加密或损坏文件明确报错。文字提取有警告时应对照原页，不承诺 OCR 或复杂公式/图形文字完整识别。详细接口、限额、存储与真实文件验证见 [私人文档说明](docs/private-documents.md)。

## 研究主张与跨文献证据

在“我的主张”建立研究判断，选择不同论文的既有原文锚点，标明支持/反驳/相关并填写理由。可返回指定 PDF 版本和页码，修改判断或解除关系；内容默认私有，不改变公共文献事实。JSON v4 导出包含主张、关系与可追溯出处。完整步骤与约束见 [私人主张说明](docs/private-claims.md)。

## 检索基线（开发阶段）

已加入固定哈希的本地 CPU 语义编码与 BM25 对照脚本，实测现有126篇公开标题摘要；当前 Web 已加入实验语义/混合入口。首窗基线有85篇截断，现用完整分窗消除截断；中文探针仍失败，不能宣称检索质量达标。实测、复现与局限见 [检索基线](docs/retrieval-baseline.md)。模型资源计入下述交付预算，不进入 Git 历史。

## 应用交付体积上限

应用交付文件限制为 **100 MB（100,000,000 字节）**。源码、配置、文档等 Git 跟踪文件、`frontend/dist` 与 `models/minilm` 固定模型资源一起计入；开发工具/依赖、数据库和私人 PDF 分开统计。下载的模型权重和构建产物内打包的依赖仍计入，不按压缩包大小计算。完整开发环境实际可能明显大于 100 MB。

```bash
npm --prefix frontend run build
.local/runtime/bin/python scripts/check_delivery_size.py
```

CI 同样执行检查，超限返回非零状态。PDF 当前为每文件最多 20 MiB，尚未实现累计容量配额。

## 实验性公开语义检索

在“发现论文”输入英文研究问题，选择“语义检索（实验）”或“混合检索（实验）”，再搜索。页面显示索引覆盖、每篇的排名/匹配词干、是否仅有标题；来源核验保持独立。当前126篇已建索引，默认仍为字面检索。私人PDF/笔记不会进入这个公开索引；中文与天文领域质量尚未获研究者验收，混合排序不保证优于其他模式。

升级/重新建索引（数据库已启动）：

```bash
.local/runtime/bin/python -m pip install -r requirements.lock
.local/runtime/bin/python scripts/fetch_embedding_model.py
.local/runtime/bin/alembic upgrade head
.local/runtime/bin/python scripts/index_public.py
# 重启 API，前端开发服务按前述方式启动
```

新增公开元数据后重跑索引命令；已完成且未变化的输入会跳过。运行方式、参数和真实评估见 [公开检索说明](docs/public-retrieval.md)。当前私人PDF上传需先关联已有论文，独立库外PDF条目和批量导入尚未实现。

## 从论文探索关联

点击论文卡片或“我的文献”中的“查看语义关联”，查看10篇近邻和局部图。点击编号定位论文，展开摘要与来源/输入版本，选择“从这篇继续探索”；登录后可直接“收藏 / 阅读笔记”。连线仅是公开标题摘要的算法相似，不是引文或支持/反驳关系；私人内容不参与。圆形布局不代表距离或重要性，登录后可拖动节点、保存私人相关性与理由；这些调整不影响公共排序。详见 [语义邻域说明](docs/semantic-neighborhoods.md)。

私人图谱使用0008迁移：更新后运行 `.local/runtime/bin/alembic upgrade head` 并重启API。点击编号选择节点后拖动或按方向键，最后点“保存此节点调整”。判断资料过期会提示核对，多窗口冲突保留草稿，JSON v4包含图谱设置。详见 [私人图谱说明](docs/private-graph.md)。

## 来源引文关系

点击论文的“查看引文关系”，可查看它引用的条目和当前库内谁引用它。实线箭头标明引用方向，条目可展开原始字段、来源时间和响应哈希；本地 DOI 目标可继续探索。已从37份原始Crossref响应解析2,458条参考文献；未收录/无DOI条目保持外部记录，不伪造本地论文。当前覆盖不等于全球被引数据，也未对引用内容作全文人工认证。采集、重放与验证见 [引文说明](docs/citations.md)。升级需运行 Alembic 至0009、执行 scripts/import_citations.py 并重启API。
