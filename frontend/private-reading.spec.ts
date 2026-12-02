import { test, expect } from '@playwright/test';
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';

// Only ephemeral test identities are created; real imported papers remain untouched.
function python(script:string, input?:string) {
  return execFileSync('.local/runtime/bin/python', ['-c',script], {cwd:'..', input, encoding:'utf8'});
}

test('two invited researchers can save private reading records and export only their own', async ({ browser }) => {
  test.setTimeout(45000);
  const identities: {handle:string; token:string}[] = JSON.parse(python(`
import json,uuid
from sqlalchemy.orm import Session
from astropaperhub.db import engine
from astropaperhub.auth import issue_invitation
with Session(engine) as s, s.begin():
 handles=['e2e_'+uuid.uuid4().hex[:20] for _ in range(2)]
 print(json.dumps([{'handle':h,'token':issue_invitation(s,h)} for h in handles]))
`));
  const a = await browser.newContext();
  const b = await browser.newContext();
  a.setDefaultTimeout(5000); b.setDefaultTimeout(5000);
  try {
    const pa = await a.newPage();const pb = await b.newPage();
    for (const [page, identity] of [[pa,identities[0]],[pb,identities[1]]] as const) {
      await page.goto('http://127.0.0.1:5173');
      await page.getByLabel('邀请码', {exact:true}).fill(identity.token);
      await page.getByRole('button',{name:'登录私人空间'}).click();
      await expect(page.getByText(identity.handle,{exact:true})).toBeVisible();
    }
    await pa.locator('article').first().getByRole('button',{name:'收藏 / 阅读笔记'}).click();
    await pa.getByLabel('阅读状态', {exact:true}).selectOption('reading');
    await pa.getByLabel('标签（逗号分隔，最多20个）').fill('星系, 待讨论');
    await pa.getByLabel('私人笔记', {exact:true}).fill('E2E_ALPHA_NOTE：需要复核图表的误差来源。');
    await pa.getByRole('button',{name:'保存到我的文献'}).click();
    await expect(pa.getByRole('status')).toHaveText('已保存到我的文献');
    await pa.getByRole('button',{name:'关闭',exact:true}).click();
    await pa.reload();
    await pa.getByRole('button',{name:'我的文献',exact:true}).click();
    await expect(pa.locator('article')).toHaveCount(1);
    await expect(pa.locator('article')).toContainText('E2E_ALPHA_NOTE');
    await pa.getByLabel('按阅读状态筛选').selectOption('read');
    await expect(pa.locator('article')).toHaveCount(0);
    await pa.getByLabel('按阅读状态筛选').selectOption('reading');
    await expect(pa.locator('article')).toHaveCount(1);
    const downloaded = pa.waitForEvent('download');
    await pa.getByRole('button',{name:'导出我的记录'}).click();
    const download = await downloaded;
    const exported = JSON.parse(readFileSync((await download.path())!,'utf8'));
    expect(exported.items).toHaveLength(1);
    expect(exported.items[0].note).toContain('E2E_ALPHA_NOTE');
    expect(exported.items[0].tags).toEqual(['星系','待讨论']);
    expect(exported.items[0].reading_status).toBe('reading');
    await pb.getByRole('button',{name:'我的文献',exact:true}).click();
    await expect(pb.getByText('0 篇私人收藏')).toBeVisible();
    const missing = await b.request.get(`http://127.0.0.1:5173/api/me/library/${exported.items[0].work_id}`);
    expect(missing.status()).toBe(404);
    const otherExport = await b.request.get('http://127.0.0.1:5173/api/me/library/export');
    expect((await otherExport.json()).items).toEqual([]);
    await pb.getByRole('button',{name:'发现论文',exact:true}).click();
    await pb.locator('article').first().getByRole('button',{name:'收藏 / 阅读笔记'}).click();
    await pb.getByLabel('私人笔记', {exact:true}).fill('E2E_BETA_NOTE');
    await pb.getByRole('button',{name:'保存到我的文献'}).click();
    await expect(pb.getByRole('status')).toHaveText('已保存到我的文献');
    await pb.getByRole('button',{name:'关闭',exact:true}).click();
    await pa.locator('article').first().getByRole('button',{name:'编辑阅读记录'}).click();
    await expect(pa.getByLabel('私人笔记', {exact:true})).toHaveValue('E2E_ALPHA_NOTE：需要复核图表的误差来源。');
    await pa.setViewportSize({width:390,height:844});
    expect(await pa.evaluate(()=>document.documentElement.scrollWidth <= window.innerWidth)).toBeTruthy();
    await pa.screenshot({path:'../.local/private-reading-mobile.png'});
    pa.once('dialog',dialog=>dialog.accept());
    await pa.getByRole('button',{name:'移除收藏与笔记'}).click();
    await expect(pa.getByText('0 篇私人收藏')).toBeVisible();
    expect((await (await b.request.get(`http://127.0.0.1:5173/api/me/library/${exported.items[0].work_id}`)).json()).note).toBe('E2E_BETA_NOTE');
    await pa.getByRole('button',{name:'退出登录'}).click();
    await expect(pa.getByLabel('邀请码', {exact:true})).toBeVisible();
    expect((await a.request.get('http://127.0.0.1:5173/api/me/library/export')).status()).toBe(401);
    execFileSync('.local/runtime/bin/python', ['scripts/invite_user.py', identities[1].handle, '--revoke'], {cwd:'..'});
    expect((await b.request.get('http://127.0.0.1:5173/api/me/library')).status()).toBe(401);
  } finally {
    python(`
import json,sys
from sqlalchemy import delete
from sqlalchemy.orm import Session
from astropaperhub.db import engine
from astropaperhub.models import User
handles=json.load(sys.stdin)
assert all(h.startswith('e2e_') for h in handles)
with Session(engine) as s,s.begin(): s.execute(delete(User).where(User.handle.in_(handles)))
`,JSON.stringify(identities.map(i=>i.handle)));
    await Promise.all([a.close(),b.close()]);
  }
});
