import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

test.beforeEach(async ({ page }) => {
  const problems: string[] = [];
  page.on('console', (message) => {
    if (message.type() === 'error') problems.push(message.text());
  });
  page.on('pageerror', (error) => problems.push(error.message));
  await page.goto('/');
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
  // Also catches anything the content security policy blocks.
  expect(problems).toEqual([]);
});

for (const colorScheme of ['light', 'dark'] as const) {
  test(`looks right and can be used by everyone, ${colorScheme}`, async ({ page }, info) => {
    await page.emulateMedia({ colorScheme });
    expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
    const tooWide = await page.evaluate(
      () => document.documentElement.scrollWidth > document.documentElement.clientWidth,
    );
    expect(tooWide).toBe(false);
    await page.screenshot({
      path: `screenshots/${info.project.name}-${colorScheme}.png`,
      fullPage: true,
    });
    if (colorScheme === 'light') {
      await page.screenshot({ path: `screenshots/${info.project.name}-top.png` });
    }
  });
}

test('the slider works with the keyboard', async ({ page }) => {
  await page.getByRole('slider').focus();
  await page.keyboard.press('Home');
  await expect(page.getByText('No change')).toHaveCount(2);
  await page.keyboard.press('End');
  await expect(page.getByText('81 fewer right')).toBeVisible();
});

test('pointing at the chart shows both numbers', async ({ page }) => {
  const chart = page.getByRole('img', { name: /gained or lost/ });
  await chart.scrollIntoViewIfNeeded();
  const box = await chart.boundingBox();
  if (!box) throw new Error('no chart');
  await page.mouse.move(box.x + 44 + (box.width - 60) / 2, box.y + 100);
  await expect(page.locator('.tip')).toContainText('Less than 50% sure');
  await expect(page.locator('.tip')).toContainText('+5.0 practice questions');
  await expect(page.locator('.tip')).toContainText('−0.3 test questions');
});
