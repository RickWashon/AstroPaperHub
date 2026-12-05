import {test,expect} from '@playwright/test';
import {execFileSync} from 'node:child_process';
function python(code:string,input?:string){return execFileSync('.local/runtime/bin/python',['-c',code],{cwd:'..',input,encoding:'utf8'});}

test('semantic neighborhood preserves evidence and leads into private reading',async({browser})=>{
  const identities=JSON.parse(python(`
import json,uuid
from sqlalchemy.orm import Session
from astropaperhub.db import engine
from astropaperhub.auth import issue_invitation
with Session(engine) as s,s.begin():
 handles=['related_e2e_'+uuid.uuid4().hex[:16] for _ in range(2)]
 print(json.dumps([{'handle':h,'token':issue_invitation(s,h)} for h in handles]))
`));
  const a=await browser.newContext({viewport:{width:1440,height:1000}}),b=await browser.newContext();
  try {
    const page=await a.newPage();await page.goto('http://127.0.0.1:5173');
    const received=page.waitForResponse(r=>r.url().includes('/related?'));
    await page.locator('article').first().getByRole('button',{name:'查看语义关联',exact:true}).click();
    const neighborhood=await (await received).json();
    const dialog=page.getByRole('dialog',{name:'论文语义关联 · 实验',exact:true});
    await expect(dialog.locator('.related-paper')).toHaveCount(10);
    expect(neighborhood.items.every((p:any)=>p.work_id!==neighborhood.source.work_id)).toBeTruthy();
    await expect(dialog.getByRole('region',{name:'中心论文',exact:true})).toContainText(neighborhood.source.title);
    await expect(dialog).toContainText('不是引文、支持或反驳关系');
    await expect(dialog.getByRole('button',{name:'收藏 / 阅读笔记',exact:true})).toHaveCount(0);
    const nodes=dialog.locator('svg [role="button"]');await expect(nodes).toHaveCount(10);
    await nodes.nth(1).focus();await nodes.nth(1).press('Enter');
    await expect(dialog.locator('.related-paper').nth(1)).toHaveAttribute('data-active','true');
    await dialog.locator('.related-paper').first().getByText(/^输入版本与来源核验：/).click();
    await expect(dialog.locator('.related-paper').first()).toContainText(neighborhood.items[0].embedding.input_sha256);
    const graph=await dialog.getByRole('region',{name:'局部关联图',exact:true}).boundingBox();
    const list=await dialog.getByRole('region',{name:'关联论文列表',exact:true}).boundingBox();
    expect(list!.x).toBeGreaterThan(graph!.x+graph!.width);
    expect(await dialog.evaluate(el=>el.scrollWidth<=el.clientWidth)).toBeTruthy();
    await dialog.evaluate(el=>el.scrollTo(0,0));
    await page.screenshot({path:'../.local/related-desktop.png'});
    await dialog.locator('.related-paper').first().getByRole('button',{name:'从这篇继续探索'}).click();
    await expect(dialog.getByRole('region',{name:'中心论文',exact:true})).toContainText(neighborhood.items[0].title);
    await dialog.getByRole('button',{name:'返回上一篇'}).click();
    await expect(dialog.getByRole('region',{name:'中心论文',exact:true})).toContainText(neighborhood.source.title);
    await dialog.getByRole('button',{name:'关闭关联'}).click();
    await page.getByLabel('邀请码',{exact:true}).fill(identities[0].token);
    await page.getByRole('button',{name:'登录私人空间'}).click();
    await expect(page.getByText(identities[0].handle,{exact:true})).toBeVisible();
    await page.locator('article').first().getByRole('button',{name:'查看语义关联',exact:true}).click();
    const neighbor=dialog.locator('.related-paper').first();
    await expect(neighbor.getByRole('button',{name:'调整我的相关性',exact:true})).toBeEnabled();
    const controls=dialog.getByRole('region',{name:'我的图谱调整',exact:true});
    await nodes.first().focus();await nodes.first().press('Enter');
    await nodes.first().press('ArrowRight');
    await expect(nodes.first().locator('circle')).toHaveAttribute('cx','210');
    await nodes.first().scrollIntoViewIfNeeded();
    const nodeBox=(await nodes.first().boundingBox())!;
    await page.mouse.move(nodeBox.x+nodeBox.width/2,nodeBox.y+nodeBox.height/2);await page.mouse.down();
    await page.mouse.move(nodeBox.x+nodeBox.width/2+40,nodeBox.y+nodeBox.height/2+50,{steps:5});await page.mouse.up();
    expect(Number(await nodes.first().locator('circle').getAttribute('cx'))).toBeGreaterThan(210);
    await controls.getByLabel('我的相关性判断',{exact:true}).selectOption('relevant');
    await controls.getByLabel('判断理由（可选，仅自己可见）',{exact:true}).fill('PRIVATE_GRAPH_BROWSER_REASON');
    const savedResponse=page.waitForResponse(r=>r.request().method()==='PUT'&&r.url().includes('/graphs/'));
    await controls.getByRole('button',{name:'保存此节点调整',exact:true}).click();
    const saved=await (await savedResponse).json();expect(saved.revision).toBe(1);
    await expect(controls.getByRole('status')).toHaveText('私人图谱调整已保存');
    const exportedGraph=await (await a.request.get('http://127.0.0.1:5173/api/me/library/export')).json();
    expect(exportedGraph.schema_version).toBe(4);
    expect(exportedGraph.graph_nodes[0].judgment.reason).toBe('PRIVATE_GRAPH_BROWSER_REASON');
    await dialog.getByRole('button',{name:'关闭关联'}).click();
    await page.locator('article').first().getByRole('button',{name:'查看语义关联',exact:true}).click();
    await expect(neighbor.getByRole('button',{name:'调整我的相关性',exact:true})).toBeEnabled();
    await expect(nodes.first().locator('circle')).toHaveAttribute('cx',String(saved.position.x*400));
    await neighbor.getByRole('button',{name:'调整我的相关性',exact:true}).click();
    await expect(controls.getByLabel('判断理由（可选，仅自己可见）',{exact:true})).toHaveValue('PRIVATE_GRAPH_BROWSER_REASON');
    const privateUrl=`http://127.0.0.1:5173/api/me/graphs/${neighborhood.source.work_id}/nodes/${neighborhood.items[0].work_id}`;
    const otherWindow=await a.request.put(privateUrl,{headers:{Origin:'http://127.0.0.1:5173'},data:{revision:1,position:{x:.7,y:.3},judgment:saved.judgment}});
    expect(otherWindow.status()).toBe(200);
    await controls.getByLabel('判断理由（可选，仅自己可见）',{exact:true}).fill('UNSAVED_GRAPH_DRAFT');
    await controls.getByRole('button',{name:'保存此节点调整',exact:true}).click();
    await expect(controls.getByRole('alert')).toContainText('草稿已保留');
    await expect(controls.getByLabel('判断理由（可选，仅自己可见）',{exact:true})).toHaveValue('UNSAVED_GRAPH_DRAFT');
    page.once('dialog',d=>d.dismiss());await dialog.getByRole('button',{name:'关闭关联'}).click();await expect(dialog).toBeVisible();
    page.once('dialog',d=>d.accept());await dialog.getByRole('button',{name:'关闭关联'}).click();
    await page.locator('article').first().getByRole('button',{name:'查看语义关联',exact:true}).click();
    await expect(neighbor.getByRole('button',{name:'调整我的相关性',exact:true})).toBeEnabled();
    await expect(nodes.first().locator('circle')).toHaveAttribute('cx','280');
    await neighbor.getByRole('button',{name:'调整我的相关性',exact:true}).click();
    await controls.scrollIntoViewIfNeeded();await page.screenshot({path:'../.local/personal-graph-desktop.png'});
    page.once('dialog',d=>d.accept());await controls.getByRole('button',{name:'恢复此节点默认',exact:true}).click();
    await expect(controls.getByRole('status')).toHaveText('已恢复此节点默认显示');
    await expect(nodes.first().locator('circle')).toHaveAttribute('cx','200');
    await expect(controls.getByLabel('我的相关性判断',{exact:true})).toHaveValue('');
    await controls.getByLabel('我的相关性判断',{exact:true}).selectOption('uncertain');
    await controls.getByRole('button',{name:'保存此节点调整',exact:true}).click();
    await expect(controls.getByRole('status')).toHaveText('私人图谱调整已保存');
    const afterReset=await (await a.request.get(`http://127.0.0.1:5173/api/me/graphs/${neighborhood.source.work_id}`)).json();
    expect(afterReset.items[0].revision).toBe(4);
    await neighbor.getByRole('button',{name:'收藏 / 阅读笔记',exact:true}).click();
    const reader=page.getByRole('dialog',{name:'私人阅读记录',exact:true});
    await expect(reader).toContainText(neighborhood.items[0].title);
    await reader.getByLabel('私人笔记',{exact:true}).fill('Private interpretation of a semantic neighbor.');
    await reader.getByRole('button',{name:'保存到我的文献'}).click();
    await expect(reader.getByRole('status')).toHaveText('已保存到我的文献');
    await reader.getByRole('button',{name:'关闭',exact:true}).click();
    await expect(dialog).toBeVisible();await dialog.getByRole('button',{name:'关闭关联'}).click();
    await page.getByRole('button',{name:'我的文献',exact:true}).click();
    await expect(page.getByRole('region',{name:'我的文献',exact:true})).toContainText(neighborhood.items[0].title);
    await page.locator('article').first().getByRole('button',{name:'查看语义关联',exact:true}).click();
    await expect(dialog.getByRole('region',{name:'中心论文',exact:true})).toContainText(neighborhood.items[0].title);
    const other=await b.newPage();await other.goto('http://127.0.0.1:5173');
    await other.getByLabel('邀请码',{exact:true}).fill(identities[1].token);
    await other.getByRole('button',{name:'登录私人空间'}).click();
    await expect(other.getByText(identities[1].handle,{exact:true})).toBeVisible();
    expect((await b.request.get(`http://127.0.0.1:5173/api/me/library/${neighborhood.items[0].work_id}`)).status()).toBe(404);
    expect((await (await b.request.get(`http://127.0.0.1:5173/api/me/graphs/${neighborhood.source.work_id}`)).json()).items).toEqual([]);
    const publicResult=await (await b.request.get(`http://127.0.0.1:5173/api/papers/${neighborhood.source.work_id}/related`)).json();
    expect(JSON.stringify(publicResult)).not.toContain('Private interpretation');
    expect(publicResult.items.map((p:any)=>p.work_id)).toEqual(neighborhood.items.map((p:any)=>p.work_id));
  } finally {
    await Promise.all([a.close(),b.close()]);
    python(`
import sys,json
from sqlalchemy import delete
from sqlalchemy.orm import Session
from astropaperhub.db import engine
from astropaperhub.models import User
handles=json.load(sys.stdin)
assert all(h.startswith('related_e2e_') for h in handles)
with Session(engine) as s,s.begin():s.execute(delete(User).where(User.handle.in_(handles)))
`,JSON.stringify(identities.map((i:{handle:string})=>i.handle)));
  }
});
