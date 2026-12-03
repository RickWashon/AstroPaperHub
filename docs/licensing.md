# 许可与参考边界

核查日期：2026-12-02。仓库原始 main 提交 9757044 已有 Apache License 2.0，因此本次保留，不重新选证或改成双许可。

只读核查：
- [AstroZotero COPYING](https://github.com/RickWashon/AstroZotero/blob/main/COPYING) 为 GNU GPL v3。
- 其标明的上游 [zot-nasa-ads COPYING](https://github.com/samuelyeewl/zot-nasa-ads/blob/main/COPYING) 为 GNU AGPL v3。
- 上述文本存在差异；尚未逐提交逐文件核清授权历史，不能据此假设上游代码可按 Apache-2.0 引入。复用前由所有者核实授权与来源，本次未复制代码、图标或样式。
- Astro Radar 仅作为用户指定功能方向参考，本次未复用源码；未取得可据以复用的许可证，不将“同一所有者”视为授权依据。

本次实现自行编写。arXiv 元数据来源按 [API 手册](https://info.arxiv.org/help/api/user-manual.html) 接入，公开元数据不等于 PDF 可自由再分发；元数据采集不自动下载全文。私人 PDF 由用户确认上传权利后保存，不公开分发；验收下载的公开论文仅留在被忽略的本地目录。

PDF 依赖：pypdf 7.2.0 已安装包元数据为 BSD-3-Clause；pdfjs-dist 6.5.438 包声明 Apache-2.0，保留发行包许可。代码使用其公开接口，自行实现存储和锚点，未复制参考项目实现。依赖说明：[pypdf](https://github.com/py-pdf/pypdf)、[PDF.js](https://github.com/mozilla/pdf.js)。
