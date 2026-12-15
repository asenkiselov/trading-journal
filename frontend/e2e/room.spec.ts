import { expect, test } from '@playwright/test';
import { accessible, send, signIn } from './helpers';

test('the room for today follows a new trade, and the tier progress is shown (RUL-P1-001, 003)', async ({
  page,
}) => {
  const errors: string[] = [];
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));
  page.on('pageerror', (e) => errors.push(e.message));
  const run = Date.now().toString(36).toUpperCase().slice(-6);
  const account = `R${run}`;

  await signIn(page, '/#/limits');
  await expect(page.getByTestId('limits-saved')).toBeVisible();
  const basedOn = await page.evaluate(
    async () => (await (await fetch('/api/rules')).json()).limits?.id ?? null,
  );
  const names = [
    'riskPerTrade', 'newTradesPerDay', 'openPositions', 'positionsPerSector', 'totalOpenRisk',
    'stopDistance', 'positionSize', 'lossPerDay', 'lossPerWeek', 'lossPerMonth',
  ]; // prettier-ignore
  const blank = Object.fromEntries(names.map((name) => [name, null]));
  const drawdown = { ...blank, newTradesPerDay: '1', openPositions: '50' };
  expect(
    await send(page, 'POST', '/api/rules/limits', {
      basedOn,
      active: 'drawdown',
      drawdown,
      normal: blank,
    }),
  ).toBe(201);

  // the progress sits by the tier choice while the drawdown tier is active
  await page.reload();
  await expect(page.getByTestId('progress-days')).toContainText('Days without a break');
  await expect(page.getByTestId('progress-results')).toContainText('closed trades');
  await accessible(page, 'limits with progress');

  await page.goto('/#/trades');
  const panel = page.getByTestId('room-today');
  await expect(panel).toBeVisible();
  await accessible(page, 'room today');

  expect(
    await send(page, 'POST', '/api/fills', {
      broker: 'e2e',
      account,
      symbol: `R${run}`,
      side: 'buy',
      quantity: '10',
      price: '50',
      executedAt: new Date(Date.now() - 1000).toISOString(),
    }),
  ).toBe(201);
  await page.reload();
  const mine = page.getByTestId('room-account').filter({ hasText: account });
  await expect(mine.getByTestId('room-state')).toContainText(
    'A new trade now breaks: New trades today',
  );
  await expect(mine.locator('[data-id="newTradesPerDay"]')).toContainText('0 left');
  await expect(mine.locator('[data-id="newTradesPerDay"]')).toContainText('1 of 1 used');
  await expect(mine.locator('[data-id="totalOpenRisk"]')).toContainText('No limit set');
  await expect(page.getByTestId('room-basis')).toContainText('typed in');

  await page.setViewportSize({ width: 375, height: 800 });
  await accessible(page, 'room narrow');
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
  expect(errors).toEqual([]);
});
