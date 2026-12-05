import { test,expect } from '@playwright/test';
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
function python(code:string,input?:string){return execFileSync('.local/runtime/bin/python',['-c',code],{cwd:'..',input,encoding:'utf8'});}

test('a private claim connects two papers and returns to exact source files',async({browser})=>{
  test.setTimeout(90000);
  const setup=JSON.parse(python(`
import sys,json,uuid,base64
sys.path.insert(0,'backend/tests')
from pdf_fixture import make_pdf
from sqlalchemy.orm import Session
from astropaperhub.auth import issue_invitation
from astropaperhub.db import engine
with Session(engine) as s,s.begin():
 handles=['claim_e2e_'+uuid.uuid4().hex[:16] for _ in range(2)]
 print(json.dumps({'users':[{'handle':h,'token':issue_invitation(s,h)} for h in handles],
 'pdf':base64.b64encode(make_pdf('Cross-paper evidence fixture')).decode()}))
`));
  const a=await browser.newContext({viewport:{width:1440,height:1000}}),b=await browser.newContext();
  a.setDefaultTimeout(8000);b.setDefaultTimeout(8000);
  const origin={Origin:'http://127.0.0.1:5173'};
  try {
    const page=await a.newPage(), other=await b.newPage();
    for(const [view,identity] of [[page,setup.users[0]],[other,setup.users[1]]] as const){
      await view.goto('http://127.0.0.1:5173');await view.getByLabel('邀请码',{exact:true}).fill(identity.token);
      await view.getByRole('button',{name:'登录私人空间'}).click();await expect(view.getByText(identity.handle,{exact:true})).toBeVisible();
    }
    const assets:any[]=[];
    // Upload actual PDFs and create page anchors through the existing user flow for two real catalog works.
    for(let i=0;i<2;i++){
      await page.locator('article').nth(i).getByRole('button',{name:'收藏 / 阅读笔记'}).click();
      await page.getByRole('button',{name:'保存到我的文献'}).click();
      await page.getByLabel('上传 PDF（最多20 MiB、300页）').setInputFiles({name:`source-${i}.pdf`,mimeType:'application/pdf',buffer:Buffer.from(setup.pdf,'base64')});
      await page.getByRole('checkbox').check();
      const uploaded=page.waitForResponse(r=>r.request().method()==='POST'&&r.url().includes('/documents?'));
      await page.getByRole('button',{name:'导入私人 PDF'}).click();assets.push(await (await uploaded).json());
      await page.getByLabel('跳转到PDF页码').fill('2');await page.getByRole('button',{name:'跳页',exact:true}).click();
      await expect(page.locator('#page-text')).toHaveAttribute('data-page','2');
      if(i===0){await page.locator('#page-text').click();await page.locator('#page-text').press('ControlOrMeta+A');}
      await page.getByLabel('证据笔记',{exact:true}).fill(`Evidence from paper ${i}`);
      await page.getByRole('button',{name:'保存原文证据'}).click();await expect(page.locator('.evidence')).toHaveCount(1);
      await page.getByRole('button',{name:'关闭',exact:true}).click();
    }
    await page.getByRole('button',{name:'我的主张',exact:true}).click();
    await page.getByRole('button',{name:'新建主张'}).click();
    const dialog=page.getByRole('dialog',{name:'私人研究主张',exact:true});
    await dialog.getByLabel('研究主张',{exact:true}).fill('Two independent observations constrain this hypothesis.');
    await dialog.getByRole('button',{name:'建立研究主张',exact:true}).click();
    await expect(dialog.locator('.anchor-candidate')).toHaveCount(2);
    for(let i=0;i<2;i++){
      await dialog.locator('.anchor-candidate').nth(i).getByRole('button',{name:'选择此锚点'}).click();
      await dialog.getByLabel('证据关系',{exact:true}).selectOption(i===0?'supports':'contradicts');
      await dialog.getByLabel('判断理由',{exact:true}).fill(i===0?'Observation supports the hypothesis.':'Independent observation conflicts with it.');
      await dialog.getByRole('button',{name:'关联到主张',exact:true}).click();
      await expect(dialog.locator('.claim-evidence')).toHaveCount(i+1);
    }
    const records=await (await a.request.get('http://127.0.0.1:5173/api/me/library/export')).json();
    const claim=records.claims[0];expect(claim.evidence).toHaveLength(2);
    expect(new Set(claim.evidence.map((e:any)=>e.source.work_id)).size).toBe(2);
    const evidence=claim.evidence[0];
    expect((await b.request.get(`http://127.0.0.1:5173/api/me/claims/${claim.id}`)).status()).toBe(404);
    expect((await b.request.post(`http://127.0.0.1:5173/api/me/claims/${claim.id}/evidence`,{headers:origin,
      data:{revision:claim.revision,anchor_id:evidence.source.id,kind:'supports',reason:'foreign'}})).status()).toBe(404);
    expect((await (await b.request.get('http://127.0.0.1:5173/api/me/evidence-anchors')).json()).items).toEqual([]);
    // Evidence remains accessible after removing its paper bookmark.
    expect((await a.request.delete(`http://127.0.0.1:5173/api/me/library/${evidence.source.work_id}?revision=1`,{headers:origin})).status()).toBe(204);
    await dialog.locator('.claim-evidence').first().getByRole('button',{name:'打开证据原文'}).click();
    const reader=page.getByRole('dialog',{name:'私人阅读记录',exact:true});
    await expect(reader.getByLabel('已上传的文档版本')).toHaveValue(String(evidence.source.document_asset_id));
    await expect(reader.getByRole('navigation',{name:'PDF页码',exact:true})).toContainText('第 2 / 2 页');
    await expect(reader.locator('canvas')).toHaveAttribute('data-rendered','true');
    await expect(reader.locator('.evidence[data-target="true"]')).toContainText(evidence.source.note);
    await reader.getByRole('button',{name:'关闭',exact:true}).click();
    await dialog.locator('.claim-evidence').first().getByRole('button',{name:'修改判断'}).click();
    await dialog.getByLabel('证据关系',{exact:true}).selectOption('related');
    await dialog.getByLabel('判断理由',{exact:true}).fill('Method overlap only.');
    await dialog.getByRole('button',{name:'保存判断修改'}).click();
    await expect(dialog.locator('.claim-evidence').first()).toContainText('Method overlap only.');
    await dialog.getByLabel('研究主张',{exact:true}).fill('Unsaved claim draft');
    page.once('dialog',d=>d.dismiss());await dialog.getByRole('button',{name:'关闭主张'}).click();
    await expect(dialog.getByLabel('研究主张',{exact:true})).toHaveValue('Unsaved claim draft');
    // A concurrent update produces a visible conflict and preserves the local draft.
    const current=await (await a.request.get(`http://127.0.0.1:5173/api/me/claims/${claim.id}`)).json();
    expect((await a.request.put(`http://127.0.0.1:5173/api/me/claims/${claim.id}`,{headers:origin,data:{body:'Update from another window',revision:current.revision}})).status()).toBe(200);
    await dialog.getByRole('button',{name:'保存主张修改'}).click();
    await expect(dialog.getByRole('alert')).toContainText('409');
    await expect(dialog.getByLabel('研究主张',{exact:true})).toHaveValue('Unsaved claim draft');
    page.once('dialog',d=>d.accept());await dialog.getByRole('button',{name:'关闭主张'}).click();
    await page.getByRole('button',{name:'查看主张与证据'}).click();
    await expect(dialog.getByLabel('研究主张',{exact:true})).toHaveValue('Update from another window');
    const box=await dialog.boundingBox();expect(box!.width).toBeGreaterThan(1200);
    const left=await dialog.getByRole('region',{name:'主张证据关系',exact:true}).boundingBox();
    const right=await dialog.getByRole('region',{name:'选择原文证据',exact:true}).boundingBox();
    expect(right!.x).toBeGreaterThan(left!.x+left!.width);
    expect(await dialog.evaluate(el=>el.scrollWidth<=el.clientWidth)).toBeTruthy();
    await page.screenshot({path:'../.local/claims-desktop.png'});
    await dialog.getByRole('button',{name:'关闭主张'}).click();
    await page.getByRole('button',{name:'我的文献',exact:true}).click();
    const download=page.waitForEvent('download');await page.getByRole('button',{name:'导出我的记录'}).click();
    const exported=JSON.parse(readFileSync((await (await download).path())!,'utf8'));
    expect(exported.schema_version).toBe(4);expect(exported.claims[0].evidence).toHaveLength(2);
    expect(exported.claims[0].evidence[0].source.sha256).toBe(assets[0].sha256);
    await other.getByRole('button',{name:'我的主张',exact:true}).click();await expect(other.getByText('0 条私人主张')).toBeVisible();
    expect((await (await b.request.get('http://127.0.0.1:5173/api/me/library/export')).json()).claims).toEqual([]);
  } finally {
    python(`
import json,sys
from sqlalchemy import select,delete
from sqlalchemy.orm import Session
from astropaperhub.db import engine
from astropaperhub.models import User,DocumentAsset
from astropaperhub.config import settings
handles=json.load(sys.stdin)
assert all(h.startswith('claim_e2e_') for h in handles)
with Session(engine) as s,s.begin():
 keys=s.scalars(select(DocumentAsset.storage_key).join(User,User.id==DocumentAsset.owner_id).where(User.handle.in_(handles))).all()
 s.execute(delete(User).where(User.handle.in_(handles)))
for key in keys:(settings.private_storage_dir/key).unlink()
`,JSON.stringify(setup.users.map((u:{handle:string})=>u.handle)));
    await Promise.all([a.close(),b.close()]);
  }
});
