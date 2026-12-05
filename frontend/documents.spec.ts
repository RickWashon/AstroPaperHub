import { test,expect } from '@playwright/test';
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
function python(code:string,input?:string) {
  return execFileSync('.local/runtime/bin/python',['-c',code],{cwd:'..',input,encoding:'utf8'});
}

test('private PDF versions render and evidence returns to its exact file and page',async ({browser})=>{
  test.setTimeout(180000);
  const setup=JSON.parse(python(`
import sys,json,uuid,base64
sys.path.insert(0,'backend/tests')
from pdf_fixture import make_pdf
from sqlalchemy.orm import Session
from astropaperhub.auth import issue_invitation
from astropaperhub.db import engine
with Session(engine) as s,s.begin():
 handles=['doc_e2e_'+uuid.uuid4().hex[:16] for _ in range(2)]
 users=[{'handle':h,'token':issue_invitation(s,h)} for h in handles]
 print(json.dumps({'users':users,'first':base64.b64encode(make_pdf('First actual PDF fixture')).decode(),
                   'second':base64.b64encode(make_pdf('Second actual PDF fixture')).decode()}))
`));
  // Optional legally held PDF for real-document validation; never committed.
  if(process.env.APH_E2E_PDF)setup.first=readFileSync(process.env.APH_E2E_PDF).toString('base64');
  const a=await browser.newContext({viewport:{width:1440,height:1000}}), b=await browser.newContext({viewport:{width:1440,height:1000}});
  a.setDefaultTimeout(8000);b.setDefaultTimeout(8000);
  try {
    const page=await a.newPage(), other=await b.newPage();
    for(const [view,identity] of [[page,setup.users[0]],[other,setup.users[1]]] as const) {
      await view.goto('http://127.0.0.1:5173');
      await view.getByLabel('邀请码',{exact:true}).fill(identity.token);
      await view.getByRole('button',{name:'登录私人空间'}).click();
      await expect(view.getByText(identity.handle,{exact:true})).toBeVisible();
    }
    await page.locator('article').first().getByRole('button',{name:'收藏 / 阅读笔记'}).click();
    await page.getByRole('button',{name:'保存到我的文献'}).click();
    await expect(page.getByRole('status')).toHaveText('已保存到我的文献');
    async function upload(key:'first'|'second') {
      await page.getByLabel('上传 PDF（最多20 MiB、300页）').setInputFiles({name:`${key}.pdf`,mimeType:'application/pdf',buffer:Buffer.from(setup[key],'base64')});
      await page.getByRole('checkbox').check();
      const response=page.waitForResponse(r=>r.request().method()==='POST'&&r.url().includes('/documents?'),{timeout:65000});
      await page.getByRole('button',{name:'导入私人 PDF'}).click();
      const result=await response;expect(result.ok()).toBeTruthy();return result.json();
    }
    const first=await upload('first');
    if(process.env.APH_E2E_PDF)console.log({pages:first.page_count,bytes:first.byte_size,extraction_warning_count:first.extraction_warnings.length});
    await expect(page.locator('canvas')).toHaveAttribute('data-rendered','true');
    if(first.extraction_warnings.length)await expect(page.getByText('文字提取有警告，请对照原页核查')).toBeVisible();
    await page.getByLabel('跳转到PDF页码').fill('2');
    await page.getByRole('button',{name:'跳页',exact:true}).click();
    await expect(page.getByLabel('本页提取文字（选中文字建立精确引文）')).toHaveValue(/\S/);
    const text=page.getByLabel('本页提取文字（选中文字建立精确引文）');
    await expect(text).toHaveAttribute('data-page','2');
    const quote=await text.inputValue();expect(quote.length).toBeLessThanOrEqual(10000);
    await text.click();await text.press('ControlOrMeta+A');
    await expect(page.getByText(/^引文：/)).toContainText(quote);
    await page.getByLabel('证据笔记',{exact:true}).fill('Private page-two evidence');
    await page.getByRole('button',{name:'保存原文证据'}).click();
    await expect(page.locator('.evidence')).toHaveCount(1);
    await expect(page.locator('.evidence')).toContainText('文本锚点');
    const second=await upload('second');expect(second.id).not.toBe(first.id);
    await expect(page.locator('.evidence')).toHaveCount(0);
    await page.getByLabel('已上传的文档版本').selectOption(String(first.id));
    await expect(page.locator('.evidence')).toHaveCount(1);
    await page.getByRole('button',{name:'回到原页'}).click();
    await expect(page.getByRole('navigation',{name:'PDF页码',exact:true})).toContainText(`第 2 / ${first.page_count} 页`);
    await expect(page.locator('canvas')).toHaveAttribute('data-rendered','true');
    await page.getByRole('button',{name:'编辑证据笔记',exact:true}).click();
    await page.getByLabel('证据笔记',{exact:true}).fill('Updated exact-file evidence');
    await page.getByRole('button',{name:'保存证据修改'}).click();
    await expect(page.locator('.evidence')).toContainText('Updated exact-file evidence');
    await page.getByLabel('证据笔记',{exact:true}).fill('Unsaved draft');
    page.once('dialog',dialog=>dialog.dismiss());
    await page.getByRole('button',{name:'前一页',exact:true}).click();
    await expect(page.getByLabel('证据笔记',{exact:true})).toHaveValue('Unsaved draft');
    await expect(page.getByRole('navigation',{name:'PDF页码',exact:true})).toContainText(`第 2 / ${first.page_count} 页`);
    await page.getByLabel('证据笔记',{exact:true}).fill('');
    const readerBox=await page.locator('.document-page').boundingBox();
    const notesBox=await page.locator('.document-evidence').boundingBox();
    expect(notesBox!.x).toBeGreaterThan(readerBox!.x+readerBox!.width);
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();
    await page.locator('.document-workspace').evaluate(element=>element.scrollIntoView({block:'start'}));
    await page.screenshot({path:'../.local/document-evidence-desktop.png'});
    for(const tail of ['file','pages/2','anchors']) {
      expect((await b.request.get(`http://127.0.0.1:5173/api/me/documents/${first.id}/${tail}`)).status()).toBe(404);
    }
    await page.getByRole('button',{name:'关闭',exact:true}).click();
    await page.getByRole('button',{name:'我的文献',exact:true}).click();
    const event=page.waitForEvent('download');await page.getByRole('button',{name:'导出我的记录'}).click();
    const downloaded=await event;
    const exported=JSON.parse(readFileSync((await downloaded.path())!,'utf8'));
    expect(exported.schema_version).toBe(4);
    expect(exported.documents).toHaveLength(2);
    const proof=exported.documents.find((d:{id:number})=>d.id===first.id);
    expect(proof.extraction_warnings).toEqual(first.extraction_warnings);
    expect(proof.sha256).toBe(first.sha256);expect(proof.anchors[0].page).toBe(2);
    expect(proof.anchors[0].quote).toBe(quote);
    expect(proof.anchors[0].note).toBe('Updated exact-file evidence');
    expect((await (await b.request.get('http://127.0.0.1:5173/api/me/library/export')).json()).documents).toEqual([]);
    await other.locator('article').first().getByRole('button',{name:'收藏 / 阅读笔记'}).click();
    await other.getByRole('button',{name:'保存到我的文献'}).click();
    await other.getByLabel('上传 PDF（最多20 MiB、300页）').setInputFiles({name:'bob.pdf',mimeType:'application/pdf',buffer:Buffer.from(setup.first,'base64')});
    await other.getByRole('checkbox').check();
    const bobUpload=other.waitForResponse(r=>r.request().method()==='POST'&&r.url().includes('/documents?'),{timeout:65000});
    await other.getByRole('button',{name:'导入私人 PDF'}).click();
    const bobAsset=await (await bobUpload).json();
    expect(bobAsset.id).not.toBe(first.id);expect(bobAsset.sha256).toBe(first.sha256);
    await expect(other.locator('canvas')).toHaveAttribute('data-rendered','true');
    await other.getByLabel('证据笔记',{exact:true}).fill('Bob private page evidence');
    await other.getByRole('button',{name:'保存原文证据'}).click();
    await expect(other.locator('.evidence')).toContainText('页码锚点');
    await other.getByRole('button',{name:'回到原页'}).click();
    await expect(other.getByRole('navigation',{name:'PDF页码',exact:true})).toContainText(`第 1 / ${bobAsset.page_count} 页`);
    expect((await a.request.get(`http://127.0.0.1:5173/api/me/documents/${bobAsset.id}/file`)).status()).toBe(404);
    const bobExport=await (await b.request.get('http://127.0.0.1:5173/api/me/library/export')).json();
    expect(bobExport.documents).toHaveLength(1);
    expect(bobExport.documents[0].anchors[0].note).toBe('Bob private page evidence');
    const original=await a.request.get(`http://127.0.0.1:5173/api/me/documents/${first.id}/file`);
    expect(Buffer.compare(await original.body(),Buffer.from(setup.first,'base64'))).toBe(0);
  } finally {
    python(`
import json,sys
from sqlalchemy import select,delete
from sqlalchemy.orm import Session
from astropaperhub.db import engine
from astropaperhub.models import User,DocumentAsset
from astropaperhub.config import settings
handles=json.load(sys.stdin)
assert all(h.startswith('doc_e2e_') for h in handles)
with Session(engine) as s,s.begin():
 keys=s.scalars(select(DocumentAsset.storage_key).join(User,User.id==DocumentAsset.owner_id).where(User.handle.in_(handles))).all()
 s.execute(delete(User).where(User.handle.in_(handles)))
for key in keys:(settings.private_storage_dir/key).unlink()
`,JSON.stringify(setup.users.map((u:{handle:string})=>u.handle)));
    await Promise.all([a.close(),b.close()]);
  }
});
