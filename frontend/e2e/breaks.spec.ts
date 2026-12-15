import { expect, test } from '@playwright/test';
import { accessible, send, signIn } from './helpers';

test('break a rule, explain it, correct the data (RUL-P0-017 to 019)', async ({ page }) => {
  const errors: string[] = [];
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));
  page.on('pageerror', (e) => errors.push(e.message));
  const run = Date.now().toString(36).toUpperCase().slice(-6);
  const symbol = `B${run}`;

  await signIn(page, '/#/limits');
  await expect(page.getByTestId('limits-saved')).toBeVisible();
  // limits must be there before the trade, or its breaks need no reason
  const basedOn = await page.evaluate(
    async () => (await (await fetch('/api/rules')).json()).limits?.id ?? null,
  );
  const names = [
    'riskPerTrade', 'newTradesPerDay', 'openPositions', 'positionsPerSector', 'totalOpenRisk',
    'stopDistance', 'positionSize', 'lossPerDay', 'lossPerWeek', 'lossPerMonth',
  ]; // prettier-ignore
  const blank = Object.fromEntries(names.map((name) => [name, null]));
  const tier = { ...blank, stopDistance: '9' };
  expect(
    await send(page, 'POST', '/api/rules/limits', {
      basedOn,
      active: 'normal',
      drawdown: blank,
      normal: tier,
    }),
  ).toBe(201);
  await page.waitForTimeout(1100); // a limit counts for what comes after it
  expect(
    await send(page, 'POST', '/api/fills', {
      broker: 'e2e',
      account: 'B1',
      symbol,
      side: 'buy',
      quantity: '10',
      price: '50',
      executedAt: new Date().toISOString(),
    }),
  ).toBe(201);

  // a stop that is too far, typed on the trade's page
  await page.goto(`/#/trades?symbol=${symbol}`);
  await page.getByTestId('trade-list-row').getByRole('link').first().click();
  await expect(page.getByTestId('trade-checks-unknown')).toContainText(`the stop of ${symbol}`);
  const trancheId = await page.evaluate(async () => {
    const id = location.hash.split('/').pop();
    return (await (await fetch(`/api/trades/${id}`)).json()).tranches[0].id;
  });
  expect(await send(page, 'POST', `/api/tranches/${trancheId}/stops`, { price: '40' })).toBe(201);
  await page.reload();
  const card = page.getByTestId('break-row').filter({ hasText: 'Stop too far from the entry' });
  await expect(card).toContainText('9%');
  await expect(card).toContainText('20%');
  await accessible(page, 'trade with a break');

  // explained from the list, by keyboard
  await page.getByTestId('nav-breaks').click();
  await expect(page.getByTestId('nav-breaks-count')).toBeVisible();
  // the trade also has no plan; this is about the stop
  const row = page
    .getByTestId('break-row')
    .filter({ hasText: symbol })
    .filter({ hasText: 'Stop too far from the entry' });
  await expect(row).toContainText('Unexplained');
  await accessible(page, 'breaks');
  await row.getByTestId('break-save').click();
  await expect(row.getByTestId('break-error')).toBeVisible();
  await row.getByTestId('break-reason').fill('<b>made up</b>');
  await row.getByTestId('break-reason').press('Tab');
  await page.keyboard.press('Enter');
  await expect(page.getByTestId('breaks-done')).toContainText('saved');
  await expect(row).toHaveCount(0);
  await page.getByTestId('breaks-filter-explained').click();
  await expect(row).toContainText('<b>made up</b>');

  // the stop was typed wrong: the break is cleared, and kept with its reason
  expect(
    await send(page, 'POST', `/api/tranches/${trancheId}/stop-corrections`, {
      price: '47',
      reason: 'typed wrong',
    }),
  ).toBe(201);
  await page.reload();
  await page.getByTestId('breaks-filter-cleared').click();
  await expect(row).toContainText('Cleared by correction');
  await expect(row).toContainText('<b>made up</b>');
  await expect(row.getByTestId('break-reason')).toHaveCount(0);

  await page.setViewportSize({ width: 375, height: 800 });
  await accessible(page, 'breaks narrow');
  const wide = await page.evaluate(() => document.documentElement.scrollWidth);
  expect(wide).toBeLessThanOrEqual(375);
  expect(errors).toEqual([]);
});
