# 私人研究主张与跨文献证据

在“我的主张”建立研究判断或问题，选择已保存的私人 PDF 锚点，填写支持、反驳或相关及判断理由。同一主张可关联多篇论文；同一个锚点在该主张下只保留一个可修改的判断。关系由用户明确填写，不是 AI 推断、客观引文或来源核验结果。

## 使用流程

1. 用邀请码登录，在论文的“收藏 / 阅读笔记”中先“保存到我的文献”。
2. 在下方“私人 PDF 与原文证据”选择本机有权上传的 PDF，勾选授权并导入。Mac 浏览器直接选择 Mac 文件，经 SSH 转发上传到 Linux，不必先手动复制文件。
3. 选择文件和页码，选中提取文字（可选），填写证据笔记，点击“保存原文证据”。不同论文重复此流程。
4. 关闭阅读弹窗，进入“我的主张”，点击“新建主张”，填写并保存。右侧选择锚点，填写关系和理由后关联。
5. 左侧查看已关联证据、修改判断或解除关系；“打开证据原文”直接打开对应 PDF 版本和物理页，并标出目标锚点。即使论文已移除收藏，既有证据仍可访问；再次上传需重新收藏。
6. 在“我的文献”点击“导出我的记录”，JSON v4 同时包含阅读记录、所有私人文档/锚点、主张和证据关系。PDF 字节仍单独授权下载。

目前只支持关联已收录论文的文件；没有任意 PDF 自动识别入库、OCR、自动证据判断、全文问答或团组共享。

## 所有权与一致性

Claim 保存 owner、body、revision、created_at、updated_at；EvidenceRelation 保存 claim_id、anchor_id、kind、reason、created_at。关系通过 Claim 继承所有者，新增关系时必须同时拥有目标锚点的 DocumentAsset，查询/导出再次限定两端所有者。所有私人接口 require Cookie，写入检查 Origin；跨用户 ID 与不存在 ID 均返回 404，匿名返回 401，响应 no-store。

主张与其全部关系共用一个修订号。任何修改先锁定该主张行并核对 revision；成功后加一，旧窗口修改/删除返回 409，前端保留未保存草稿。关系的目标锚点不可修改，重定位需要解除后重新关联。原文哈希、页码与引文来自不可变锚点；证据笔记为可修改注释，当前没有完整编辑历史。

已被引用的锚点在 API 中禁止删除（409），必须先解除全部主张关系。添加关系和删除锚点使用同一 Anchor 行锁，避免检查后并发删除造成出处丢失。删除主张仅级联其关系，保留原文锚点及文件；底层用户删除仍级联所有私人记录，没有新增用户删除界面。当前数据库外键保证存在性，跨所有者一致性由服务边界和所有者查询保证；普通用户无直接数据库写权限。

## 接口与验证

- GET/POST `/api/me/claims`：分页列表 / 建立主张。
- GET/PUT/DELETE `/api/me/claims/{id}`：详情 / 带 revision 修改或删除。
- POST `/api/me/claims/{id}/evidence`：链接自己的 anchor_id，附关系、理由、revision。
- PUT/DELETE `/api/me/claims/{id}/evidence/{relation_id}`：更新判断或解除关系，附 revision。
- GET `/api/me/evidence-anchors?q=&limit=20&offset=0`：自己的锚点及文件/论文信息，可按论文标题筛选。
- GET `/api/me/library/export`：schema_version=4，新增 claims（包含 evidence/source）。原有 documents 保留全部锚点。

```bash
.local/runtime/bin/pytest backend/tests/test_claims.py -q
cd frontend
PLAYWRIGHT_BROWSERS_PATH=../.local/browsers npx playwright test claims.spec.ts --workers=1
```

测试用自编实际 PDF、真实数据库/存储和 HTTP，不伪造来源核验。浏览器使用临时身份在真实目录中的两篇论文上验证流程；测试文件不是该论文的已核实全文，结束清理临时身份和文件。实测结果见 NOTES.md。

JSON v4另包含私人图谱位置和相关性依据（graph_nodes），见 [私人图谱](private-graph.md)。
