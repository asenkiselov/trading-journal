import { expect, test } from '@playwright/test';
import { accessible, send, signIn } from './helpers';

test('watchlist, a plan, its trade and the plan rules (spec 5)', async ({ page }) => {
  const errors: string[] = [];
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));
  page.on('pageerror', (e) => errors.push(e.message));
  const run = Date.now().toString(36).toUpperCase().slice(-6);
  const symbol = `P${run}`;
  const account = `P${run}`;

  await signIn(page, '/#/watchlist');
  await page.getByTestId('watchlist-add').click();
  const watch = page.getByTestId('watch-modal');
  await watch.getByTestId('watch-symbol').fill(symbol);
  await watch.getByTestId('watch-pivot').fill('20');
  await accessible(page, 'watchlist form');
  await watch.getByTestId('watch-save').click();
  const row = page.getByTestId('watchlist-list-row').filter({ hasText: symbol });
  await row.getByTestId('watchlist-status').selectOption('NOT YET');
  await row.getByTestId('watchlist-history').click();
  await expect(page.getByTestId('watchlist-change').first()).toContainText('WATCH → NOT YET');
  await accessible(page, 'watchlist');

  await page.goto('/#/plans');
  await page.getByTestId('plan-add').click();
  const form = page.getByTestId('plan-modal');
  await form.getByTestId('plan-symbol').fill(symbol);
  await form.getByTestId('plan-broker').fill('e2e');
  await form.getByTestId('plan-account').fill(account);
  await form.getByTestId('plan-entry').fill('20');
  await form.getByTestId('plan-stop').fill('19');
  await expect(form.getByTestId('plan-preview')).toBeVisible();
  await accessible(page, 'plan form');
  await form.getByTestId('plan-save').click();
  await expect(page.getByTestId('plan-modal')).toHaveCount(0);
  const listed = page.getByTestId('plan-list-row').filter({ hasText: symbol });
  await expect(listed).toContainText('Open');
  await accessible(page, 'plans');
  await listed.getByRole('link', { name: symbol }).click();
  await expect(page.getByTestId('plan-version')).toHaveCount(1);
  await accessible(page, 'plan');

  // a fill under 24 hours after the plan: linked, and entered too soon
  expect(
    await send(page, 'POST', '/api/fills', {
      broker: 'e2e',
      account,
      symbol,
      side: 'buy',
      quantity: '5',
      price: '20',
      executedAt: new Date(Date.now() + 60 * 60_000).toISOString(),
    }),
  ).toBe(201);
  await page.goto(`/#/trades?symbol=${symbol}`);
  await page.getByTestId('trade-list-row').getByRole('link').first().click();
  const panel = page.getByTestId('trade-plan');
  await expect(panel).toContainText('linked by the app');
  await expect(panel).toContainText('Suggested by the plan: stop 19');
  await accessible(page, 'trade with a plan');
  await panel.getByTestId('trade-plan-confirm-stop').click();
  await expect(panel.getByTestId('trade-plan-confirm-stop')).toHaveCount(0);

  const breaks = async () =>
    page.evaluate(async (s) => {
      const found = await (await fetch('/api/breaks')).json();
      return found.items
        .filter((b: { symbol: string; state: string }) => b.symbol === s && b.state !== 'cleared')
        .map((b: { rule: string }) => b.rule)
        .sort();
    }, symbol);
  expect(await breaks()).toContain('planTooSoon');
  expect(await breaks()).not.toContain('noPlan');

  await panel.getByTestId('trade-plan-unlink').click();
  await expect(panel).toContainText('No plan is linked');
  await expect.poll(breaks).toContain('noPlan');
  expect(errors).toEqual([]);
});
