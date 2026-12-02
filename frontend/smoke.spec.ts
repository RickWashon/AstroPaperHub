import { test, expect } from '@playwright/test';

test('real papers render, paginate, filter and show available abstracts', async ({ page, request }) => {
  const response = await request.get('http://127.0.0.1:8000/api/papers');
  expect(response.ok()).toBeTruthy();
  const data = await response.json();
  expect(data.total).toBeGreaterThan(0);
  await page.goto('http://127.0.0.1:5173');
  await expect(page.locator('article')).toHaveCount(data.items.length);
  await expect(page.getByRole('heading', {name:data.items[0].title, exact:true})).toBeVisible();
  if (data.total > data.limit) {
    const next = await (await request.get('http://127.0.0.1:8000/api/papers?offset=20')).json();
    await page.getByRole('button', {name:'下一页'}).click();
    await expect(page.getByRole('heading', {name:next.items[0].title, exact:true})).toBeVisible();
    await page.getByRole('button', {name:'上一页'}).click();
    await expect(page.getByRole('heading', {name:data.items[0].title, exact:true})).toBeVisible();
  }
  await page.getByLabel('标题与摘要').fill('APH_NO_MATCH_73e91');
  await page.getByRole('button', {name:'搜索文献'}).click();
  await expect(page.getByText('没有匹配的文献。', {exact:false})).toBeVisible();
  await page.getByLabel('标题与摘要').fill('');
  await page.getByLabel('研究领域').selectOption('journal');
  await page.getByRole('button', {name:'搜索文献'}).click();
  const journals = await (await request.get('http://127.0.0.1:8000/api/papers?category=journal')).json();
  await expect(page.locator('article')).toHaveCount(journals.items.length);
  if (journals.items.length) {
    await expect(page.locator('article').first()).toContainText('DOI:');
    await expect(page.locator('article').first()).toContainText('版本未标注');
  }
  await page.getByLabel('研究领域').selectOption('astro-ph.GA');
  await page.getByRole('button', {name:'搜索文献'}).click();
  const galaxies = await (await request.get('http://127.0.0.1:8000/api/papers?category=astro-ph.GA')).json();
  await expect(page.getByRole('heading', {name:galaxies.items[0].title, exact:true})).toBeVisible();
  await page.locator('summary').filter({hasText:'阅读摘要'}).first().click();
  await expect(page.locator('.abstract').first()).toBeVisible();
  await page.screenshot({path:'../.local/frontend-papers-desktop.png', fullPage:true});
  await page.setViewportSize({width:390,height:844});
  expect(await page.evaluate(()=>document.documentElement.scrollWidth <= window.innerWidth)).toBeTruthy();
  await page.screenshot({path:'../.local/frontend-mobile.png', fullPage:true});
});


test('source checks expose scope and authority evidence for the real batch', async ({ page, request }) => {
  await page.goto('http://127.0.0.1:5173');
  await page.getByLabel('研究领域').selectOption('journal');
  await page.getByRole('button', {name:'搜索文献'}).click();
  const article = page.locator('article').first();
  await expect(article).toContainText('三项书目字段匹配');
  await article.locator('.verification summary').click();
  await expect(article).toContainText('不代表论文结论通过审核');
  await expect(article).toContainText('crossref');
  const evidence = article.getByRole('link', {name:'完整核验记录（JSON）'});
  const history = await (await request.get(new URL((await evidence.getAttribute('href'))!, page.url()).href)).json();
  expect(history[0].status).toBe('matched');
  await page.getByLabel('研究领域').selectOption('astro-ph.GA');
  await page.getByRole('button', {name:'搜索文献'}).click();
  await expect(article).toContainText('核验受阻');
  await article.locator('.verification summary').click();
  await expect(article).toContainText('HTTP 403');
  await page.setViewportSize({width:390,height:844});
  expect(await page.evaluate(()=>document.documentElement.scrollWidth <= window.innerWidth)).toBeTruthy();
  await page.screenshot({path:'../.local/source-checks-mobile.png', fullPage:false});
});
