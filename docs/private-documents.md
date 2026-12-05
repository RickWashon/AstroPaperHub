# 私人 PDF 与原文证据

桌面 Web 为当前主要界面：原文在左、提取文字和证据笔记在右。先登录并保存论文，再上传自己有权使用的 PDF。选择文件版本和物理页，选中提取文字后写笔记，建立文本锚点；没有文字选区则建立页码锚点。点击“回到原页”或“编辑证据笔记”会打开该文件的对应页。

## 文件版本与证据含义

- SHA256 标识具体文件字节；同一用户、Work 和哈希重复导入返回同一资产。不同文件生成新资产，不覆盖旧文件或自动迁移锚点。
- 上传者主动关联 Work；平台没有据此核实 arXiv/出版社的来源版本，也不修改公共 WorkVersion。版本约定见 [ADR](adr/0001-private-document-versions.md)。
- 页码是 PDF 物理页，从 1 开始，不等于印刷页码。文本区间是固定解析快照中的 Unicode 码点 [start,end)，服务端逐字验证 quote。它不是图形坐标或公式结构识别。
- pypdf 的文本顺序、连字和公式可能与视觉阅读不同；提取警告会随文档保存、显示并导出。没有警告也不保证文字完整。PDF.js 原页供人工核查，当前不做 OCR。空文本页可保存页码锚点。
- 修改笔记使用 revision 防止旧内容覆盖新内容；定位锚点不可修改，需删除并重建。被研究主张引用时先解除关系才能删除。切换文件、页码或关闭时，未保存笔记需要确认。文本只按纯文本呈现。

## 接口和存储

OpenAPI 为完整契约；所有下列操作均使用 Cookie 身份，写入同时检查 Origin。

| 接口 | 行为 |
| --- | --- |
| GET/POST /api/me/library/{work_id}/documents | 列表 / 导入；上传必须已收藏、确认权利，并以 application/pdf 发送原始字节 |
| GET /api/me/documents/{id}/file | 验证所有者和文件 SHA256，授权下载原文件 |
| GET /api/me/documents/{id}/pages/{page} | 返回该具体文档页的固定提取文字 |
| GET/POST /api/me/documents/{id}/anchors | 列表 / 建立页码或文本锚点与笔记 |
| PUT/DELETE /api/me/anchors/{id} | 带修订号改笔记 / 删除锚点与笔记 |
| GET /api/me/library/export | schema_version=4；导出本人全部阅读记录、文档信息、解析警告、锚点与主张证据关系 |

所有权从会话取得；别人的文件、文字、锚点返回 404，未登录返回 401。私人响应 no-store，没有公开静态路径和外部 AI 请求。JSON 导出不包含 PDF 字节；原文件单独下载。移除收藏保留文档与原文证据，重新收藏可访问；目前没有文件删除界面、导入导出重导或团组分享。

PrivateStorage 当前只有本地实现，默认忽略目录 `.local/documents/`，目录 0700 / 文件 0600；内部键由用户、论文和哈希生成，用户文件名不用作路径。先写临时文件再原子链接，拒绝覆盖。文件和数据库不是同一个事务：数据库提交失败或管理者删除用户后可能有未引用私有文件，自动清理尚未实现。只有会话授权的已登记资产能通过 API 读取。系统管理员仍可读取本机文件；这不等于文件静态加密，外部 API 密钥的 GitHub Secrets 约定独立保留。

## 当前资源边界

单文件最多 20 MiB、1–300 页；最多 200,000 字符/页和 4,000,000 字符/文档。加密/损坏 PDF 返回明确错误。解析在独立 Python 子进程中，虚拟内存上限 1 GiB、CPU 30 秒、外层墙钟超时 40 秒；超限返回 422，不保存半份资产。此限额用于当前两位核心用户本地试用，不代表高并发容量已测得。解析器版本和 NUL 替换策略固定保存在 extractor 中。

## 验证与复现

```bash
# 真实 PostgreSQL，使用自编实际 PDF 文件和隔离的临时存储
.local/runtime/bin/pytest -q
# API、Vite 已启动，且库中已有公开论文
cd frontend
PLAYWRIGHT_BROWSERS_PATH=../.local/browsers npx playwright test documents.spec.ts --workers=1
# 可选：将自己有权使用、至少两页且第二页可提取文字的实际文件传入同一测试
APH_E2E_PDF=/absolute/path/to/legal-paper.pdf \
PLAYWRIGHT_BROWSERS_PATH=../.local/browsers npx playwright test documents.spec.ts --workers=1
```

浏览器默认使用自编的两个实际 PDF，不拦截 API、不伪造响应；临时身份在真实已导入论文上测试文件关联，结束删除其记录和文件。传入真实文件时，文件仅由测试临时身份使用；测试关联用于验证流程，不能作为论文身份核实。测试覆盖两用户各自上传、页码/文字锚点、编辑、返回原页、不同文件版本隔离、JSON 导出与拒绝跨用户读取。

2026-12-03 从 [arXiv 公共 PDF](https://arxiv.org/pdf/1807.06209) 下载 Planck 2018 results. VI. Cosmological parameters，9,317,371 字节 / 73 页；SHA256 `8e172730faf07c9f4ff3fdcc7043f76ed67df6f76066d47df30d693025b6ce77`。原文件仅保存在忽略目录。独立解析实测 15.88 秒、最大 RSS 234,800 KiB、提取 429,712 字符；pypdf 提示复杂图形超过 5000 次 form XObject 调用，部分内容被跳过，因此增加警告保存与显示。原 15 秒 CPU 限制实测拒绝该文件，现调整为 30 秒 CPU / 40 秒墙钟。浏览器验收结果以 NOTES 为准。此前 A&A 出版社 PDF 请求 HTTP 403；arXiv PDF 可用不等于 arXiv 元数据 API 已恢复。

JSON v4另包含私人图谱位置和相关性依据（graph_nodes），见 [私人图谱](private-graph.md)。
