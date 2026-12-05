import {test,expect} from '@playwright/test';

test('real Crossref references show direction, original evidence, pagination and missing coverage',async({page,request})=>{
  const journals=await(await request.get('http://127.0.0.1:8000/api/papers?category=journal')).json();
  const source=journals.items[0];
  const expected=await(await request.get(`http://127.0.0.1:8000/api/papers/${source.work_id}/citations`)).json();
  expect(expected.status).toBe('available');expect(expected.total).toBeGreaterThan(20);
  await page.setViewportSize({width:1440,height:1000});
  await page.goto('http://127.0.0.1:5173');
  await page.getByLabel('研究领域').selectOption('journal');await page.getByRole('button',{name:'搜索文献'}).click();
  await page.locator('article').first().getByRole('button',{name:'查看引文关系'}).click();
  const dialog=page.getByRole('dialog',{name:'来源引文关系'});
  await expect(dialog.getByRole('heading',{name:source.title,exact:true})).toBeVisible();
  await expect(dialog.getByRole('region',{name:'引文列表'}).locator('article')).toHaveCount(20);
  expect(await dialog.locator('line[marker-end]').count()).toBe(10);
  await dialog.getByRole('button',{name:'定位引文 1',exact:true}).press('Enter');
  const first=dialog.locator('#citation-0');
  await expect(first).toHaveAttribute('data-active','true');
  await first.getByText('引文来源与原始字段',{exact:true}).click();
  await expect(first).toContainText(expected.evidence.check.response_sha256);
  const evidence=first.getByRole('link',{name:'本条历史快照（JSON）'});
  const archived=await(await request.get(new URL((await evidence.getAttribute('href'))!,page.url()).href)).json();
  expect(archived.items[0].reference).toEqual(expected.items[0].reference);
  await expect(first.locator('pre')).toHaveText(JSON.stringify(expected.items[0].reference,null,2));
  await dialog.getByRole('button',{name:'下一页引文'}).click();
  await expect(dialog.getByRole('button',{name:'定位引文 21',exact:true})).toBeVisible();
  await dialog.getByRole('button',{name:'上一页引文'}).click();
  await expect(dialog.getByRole('button',{name:'定位引文 1',exact:true})).toBeVisible();
  await page.screenshot({path:'../.local/citations-desktop.png',fullPage:false});
  await dialog.getByRole('button',{name:'库内谁引用它'}).click();
  const incoming=await(await request.get(`http://127.0.0.1:8000/api/papers/${source.work_id}/citations?direction=incoming`)).json();
  await expect(dialog.getByText(`库内引用条目：${incoming.total} · 本页 ${incoming.items.length} 条`,{exact:true})).toBeVisible();
  if(incoming.total===0)await expect(dialog.getByText('当前采集范围内没有入向引用记录，不能据此断言无人引用。')).toBeVisible();
  else expect(await dialog.locator('line[marker-start]').count()).toBe(Math.min(10,incoming.items.length));
  await dialog.getByRole('button',{name:'关闭引文'}).click();
  await page.getByLabel('研究领域').selectOption('astro-ph.GA');await page.getByRole('button',{name:'搜索文献'}).click();
  await expect(page.locator('article').first()).toContainText('arXiv:');
  await page.locator('article').first().getByRole('button',{name:'查看引文关系'}).click();
  await expect(dialog).toContainText('尚未接入这类来源的引文采集');
  await expect(dialog.getByText('当前没有可展示的来源引文列表。')).toBeVisible();
  expect(await dialog.locator('line').count()).toBe(0);
});

test('real self-referencing source DOI remains visible as an anomaly, not a cross-paper edge',async({page,request})=>{
  const journals=await(await request.get('http://127.0.0.1:8000/api/papers?category=journal&limit=100')).json();
  let found:{source:any;entry:any;offset:number}|undefined;
  for(const source of journals.items){
    let offset=0,total=1;
    while(offset<total){
      const citations=await(await request.get(`http://127.0.0.1:8000/api/papers/${source.work_id}/citations?limit=50&offset=${offset}`)).json();
      total=citations.total;
      const index=citations.items.findIndex((entry:any)=>entry.identity_warning==='self_reference');
      if(index>=0){found={source,entry:citations.items[index],offset:Math.floor((offset+index)/20)*20};break;}
      offset+=50;
    }
    if(found)break;
  }
  expect(found,'real source anomaly must be preserved for this audit').toBeDefined();
  const {source,entry,offset}=found!;
  expect(entry.target_work_id).toBe(source.work_id);
  await page.goto('http://127.0.0.1:5173');
  await page.getByLabel('标题与摘要').fill(source.title.slice(0,100));await page.getByRole('button',{name:'搜索文献'}).click();
  const article=page.locator('article').filter({has:page.getByRole('heading',{name:source.title,exact:true})});
  await article.getByRole('button',{name:'查看引文关系'}).click();
  const dialog=page.getByRole('dialog',{name:'来源引文关系'});
  await expect(dialog.getByRole('heading',{name:source.title,exact:true})).toBeVisible();
  for(let i=0;i<offset;i+=20){
    await dialog.getByRole('button',{name:'下一页引文'}).click();
    await expect(dialog.getByRole('button',{name:`定位引文 ${i+21}`,exact:true})).toBeVisible();
  }
  const anomaly=dialog.locator(`#citation-${entry.ordinal-offset-1}`);
  await expect(anomaly).toContainText('来源 DOI 指向引用者自身，待核对');
  await expect(anomaly.getByRole('button',{name:'从这篇查看引文'})).toHaveCount(0);
  await anomaly.getByText('引文来源与原始字段',{exact:true}).click();
  await expect(anomaly.locator('pre')).toHaveText(JSON.stringify(entry.reference,null,2));
  await expect(dialog.getByRole('button',{name:`定位引文 ${entry.ordinal}`,exact:true})).toHaveCount(0);
  await dialog.getByRole('button',{name:'库内谁引用它'}).click();
  await expect(dialog.getByRole('region',{name:'引文列表'}).locator('article')).toHaveCount(1);
  await expect(dialog.getByRole('region',{name:'引文列表'})).toContainText('来源 DOI 指向引用者自身，待核对');
  await expect(dialog.locator('line')).toHaveCount(0);
});
