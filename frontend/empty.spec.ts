import { test, expect } from '@playwright/test';

test('real API empty search is displayed without inventing papers', async ({ page }) => {
  await page.goto('http://127.0.0.1:5173');
  await expect(page.getByRole('heading', {name:'文献列表'})).toBeVisible();
  await page.getByLabel('标题与摘要').fill('APH_NO_MATCH_73e91');
  await page.getByRole('button', {name:'搜索文献'}).click();
  await expect(page.getByText('没有匹配的文献。', {exact:false})).toBeVisible();
  await expect(page.locator('article')).toHaveCount(0);
  await page.setViewportSize({width:390,height:844});
  expect(await page.evaluate(()=>document.documentElement.scrollWidth <= window.innerWidth)).toBeTruthy();
  await page.screenshot({path:'../.local/frontend-empty-mobile.png', fullPage:true});
});
