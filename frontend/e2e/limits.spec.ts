import { expect, test } from '@playwright/test';
import { accessible, send, signIn } from './helpers';

test('save limits, add and end a ban, give a sector (RUL-P0-015, 016, 020)', async ({ page }) => {
  const errors: string[] = [];
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));
  page.on('pageerror', (e) => errors.push(e.message));
  const run = Date.now().toString(36).toUpperCase().slice(-6);
  const symbol = `L${run}`;

  await signIn(page, '/#/trades');
  await expect(page.getByTestId('trade-filter-form')).toBeVisible();
  expect(
    await send(page, 'POST', '/api/fills', {
      broker: 'e2e',
      account: 'L1',
      symbol,
      side: 'buy',
      quantity: '10',
      price: '50',
      executedAt: '2024-03-04T15:00:00Z',
    }),
  ).toBe(201);

  await page.getByTestId('nav-limits').click();
  await page.getByTestId('limits-active-drawdown').check();
  await page.getByTestId('limits-drawdown-risk-per-trade').fill('101');
  await page.getByTestId('limits-save').click();
  await expect(page.getByTestId('limits-error')).toBeVisible();
  await accessible(page, 'limits with an error');

  // by keyboard from here: type, then Enter saves
  await page.getByTestId('limits-drawdown-risk-per-trade').fill('0.75');
  await page.getByTestId('limits-drawdown-open-positions').fill('4');
  await page.getByTestId('limits-drawdown-open-positions').press('Enter');
  await expect(page.getByTestId('limits-done')).toContainText('not for earlier trades');
  await expect(page.getByTestId('limits-saved')).toContainText('Drawdown tier is active');

  await page.getByTestId('limits-active-drawdown').focus();
  await page.keyboard.press('ArrowRight');
  await page.getByTestId('limits-save').press('Enter');
  await expect(page.getByTestId('limits-saved')).toContainText('Normal tier is active');
  await page.reload();
  await expect(page.getByTestId('limits-saved')).toContainText('Normal tier is active');
  await expect(page.getByTestId('limits-drawdown-risk-per-trade')).toHaveValue('0.75');

  await page.getByTestId('limits-ban-symbol').fill(symbol);
  await page.getByTestId('limits-ban-until').fill('2999-12-31');
  await page.getByTestId('limits-ban-reason').fill('made up');
  await page.getByTestId('limits-ban-save').click();
  const ban = page.getByTestId('limits-ban-row').filter({ hasText: symbol });
  await expect(ban.getByTestId('limits-ban-status')).toHaveText('Current');
  await ban.getByTestId('limits-ban-end').click();
  await expect(ban.getByTestId('limits-ban-status')).toHaveText('Ended');

  const ticker = page.getByTestId('limits-sector-row').filter({ hasText: symbol });
  await expect(ticker).toContainText('none');
  await ticker.getByTestId('limits-sector-name').fill('Made-up sector');
  await ticker.getByTestId('limits-sector-save').click();
  await expect(ticker).toContainText('Made-up sector');
  await accessible(page, 'limits');

  await page.setViewportSize({ width: 375, height: 800 });
  await accessible(page, 'limits narrow');
  const wide = await page.evaluate(() => document.documentElement.scrollWidth);
  expect(wide).toBeLessThanOrEqual(375);
  expect(errors).toEqual([]);
});
