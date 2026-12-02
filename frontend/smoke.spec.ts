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
  await page.locator('summary').first().click();
  await expect(page.locator('.abstract').first()).toBeVisible();
  await page.screenshot({path:'../.local/frontend-papers-desktop.png', fullPage:true});
  await page.setViewportSize({width:390,height:844});
  expect(await page.evaluate(()=>document.documentElement.scrollWidth <= window.innerWidth)).toBeTruthy();
  await page.screenshot({path:'../.local/frontend-mobile.png', fullPage:true});
});
