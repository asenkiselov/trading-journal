import { expect, test } from '@playwright/test';
import { accessible, send, signIn } from './helpers';

test('add, correct, split and void by hand, and see the sync screen (TRD-P0-011 to 013)', async ({
  page,
  baseURL,
}) => {
  const errors: string[] = [];
  const outside: string[] = [];
  // the two refusals below are expected, and the browser logs them
  page.on(
    'console',
    (m) => m.type() === 'error' && !m.text().includes('409') && errors.push(m.text()),
  );
  page.on('pageerror', (e) => errors.push(e.message));
  page.on('request', (r) => {
    if (!r.url().startsWith(baseURL!) && !r.url().startsWith('data:')) outside.push(r.url());
  });
  const symbol = `F${Date.now().toString(36).toUpperCase().slice(-6)}`;

  await signIn(page, '/#/trades');
  await expect(page.getByTestId('trade-filter-form')).toBeVisible();
  for (const [side, price, day] of [
    ['buy', '50', '04'],
    ['sell', '55', '05'],
  ])
    expect(
      await send(page, 'POST', '/api/fills', {
        broker: 'e2e',
        account: 'F1',
        symbol,
        side,
        quantity: '10',
        price,
        executedAt: `2024-03-${day}T15:00:00Z`,
      }),
    ).toBe(201);

  await page.goto(`/#/trades?symbol=${symbol}`);
  const totals = page.getByTestId('trade-totals');
  await expect(totals).toContainText('50.00');
  await expect(totals).toContainText('100%');
  await expect(page.getByTestId('trade-list-row')).toContainText('10%');
  await accessible(page, 'list with totals');

  await page.getByTestId('fill-add').click();
  await page.getByTestId('fill-account').selectOption('e2e F1');
  await page.getByTestId('fill-symbol').fill(symbol);
  await page.getByTestId('fill-quantity').fill('10');
  await page.getByTestId('fill-price').fill('60');
  // day and month are equal: the box's order depends on the machine's language
  const time = page.getByTestId('fill-time');
  await time.click({ position: { x: 14, y: 14 } });
  await time.pressSequentially('05052024');
  await time.press('ArrowRight');
  await time.pressSequentially('1000a');
  await expect(time).toHaveValue('2024-05-05T10:00');
  await accessible(page, 'add dialog');
  await page.getByTestId('fill-save').click();

  const rows = page.getByTestId('fill-row');
  await expect(rows).toHaveCount(1);
  await expect(rows).toContainText('2024-05-05 10:00 ET');
  await expect(rows).toContainText('Manual');
  const second = page.url();

  await page.getByTestId('fill-correct').click();
  await page.getByTestId('adjust-price').fill('61');
  await page.getByTestId('adjust-reason').fill('typed wrong');
  await accessible(page, 'correct dialog');
  await page.getByTestId('adjust-save').click();
  await expect(rows).toContainText('61 (was 60)');

  await page.getByTestId('fill-add').click();
  await page.getByTestId('fill-side').selectOption('sell');
  await page.getByTestId('fill-quantity').fill('15');
  await page.getByTestId('fill-price').fill('62');
  await page.getByTestId('fill-time').fill('2024-05-12T10:00');
  await page.getByTestId('fill-save').click();
  await expect(page.getByTestId('fill-question')).toContainText('5 shares open a short');
  await accessible(page, 'split question');
  await page.getByTestId('fill-confirm').click();
  await expect(page.locator('#trade-heading')).toContainText('Short');
  expect(page.url()).not.toBe(second);

  // the new short shares an execution with the trade it closed, so it cannot be voided
  await page.getByTestId('trade-void').click();
  await page.getByTestId('void-reason').fill('try');
  await page.getByTestId('void-save').click();
  await expect(page.getByTestId('void-error')).toContainText('another trade');
  await accessible(page, 'void dialog');
  await page.getByTestId('void-cancel').click();

  await page.goto(`/#/trades?symbol=${symbol}`);
  await page.getByTestId('trade-list-row').last().getByTestId('trade-list-open').click();
  await page.getByTestId('trade-void').click();
  await page.getByTestId('void-reason').fill('made up');
  await page.getByTestId('void-save').click();
  await expect(page.getByTestId('trade-voided')).toContainText('made up');
  await page.goto(`/#/trades?symbol=${symbol}&status=voided`);
  await expect(page.getByTestId('trade-list-row')).toContainText('Voided');

  await page.getByTestId('nav-sync').click();
  await expect(page.getByTestId('sync-empty')).toContainText('scripts/sync.sh');
  expect(
    await send(page, 'PUT', '/api/connections/ibkr', {
      queryId: '1',
      historyStart: '2024-03-01',
    }),
  ).toBe(200);
  await page.reload();
  await expect(page.getByTestId('sync-summary')).toContainText('No sync has succeeded yet');
  await accessible(page, 'sync');
  await page.getByTestId('sync-now').click();
  await expect(page.getByTestId('sync-progress')).toContainText('Syncing');

  await page.setViewportSize({ width: 380, height: 700 });
  for (const where of ['/#/trades', second, '/#/sync']) {
    await page.goto(where);
    await expect(page.locator('main h2')).toBeVisible();
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow, `sideways scroll at ${where}`).toBeLessThanOrEqual(0);
  }

  expect(errors).toEqual([]);
  expect(outside).toEqual([]);
});
