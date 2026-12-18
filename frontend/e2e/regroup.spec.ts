import { expect, type Page, test } from '@playwright/test';
import { accessible, send, signIn } from './helpers';

// made-up fills in April 2001, a range no other test uses
const fill = (
  page: Page,
  symbol: string,
  quantity: string,
  price: string,
  day: string,
  orderRef: string,
) =>
  send(page, 'POST', '/api/fills', {
    broker: 'e2e',
    account: 'S1',
    symbol,
    side: 'buy',
    quantity,
    price,
    executedAt: `2001-04-${day}T15:00:00Z`,
    orderRef,
  });

function watch(page: Page) {
  const errors: string[] = [];
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));
  page.on('pageerror', (e) => errors.push(e.message));
  return errors;
}

test('merge two entries, undo it, and walk the review queue (TRD-P1-001, TRD-P1-003)', async ({
  page,
}) => {
  const errors = watch(page);
  const run = Date.now().toString(36).toUpperCase().slice(-5);
  await signIn(page, '/#/trades');
  await expect(page.getByRole('heading', { name: 'Trades' })).toBeVisible();
  for (const [symbol, quantity, price, day, order] of [
    [`RG${run}`, '10', '50', '02', 'o1'],
    [`RG${run}`, '5', '52', '03', 'o2'],
    [`RQ${run}`, '3', '20', '04', 'o3'],
  ])
    expect(await fill(page, symbol, quantity, price, day, order)).toBe(201);

  await page.goto(`/#/trades?symbol=RG${run}`);
  await page.getByTestId('trade-list-row').first().getByRole('link').first().click();
  await expect(page.getByTestId('tranche-card')).toHaveCount(2);
  await page.getByTestId('trade-detail-merge').click();
  const dialog = page.getByTestId('regroup-modal');
  await dialog.getByLabel(/Entry: 10 shares/).check();
  await dialog.getByLabel(/Add 1: 5 shares/).check();
  await expect(dialog.getByTestId('regroup-effect')).toHaveText(
    'Entry and Add 1 become one entry of 15 shares. Fills do not change.',
  );
  await accessible(page, 'merge dialog');
  await dialog.getByTestId('regroup-save').click();
  await expect(page.getByTestId('tranche-card')).toHaveCount(1);
  await page.getByTestId('trade-detail-grouping-reset').click();
  await expect(page.getByTestId('tranche-card')).toHaveCount(2);

  // the queue: both trades need review (no setup, no stop)
  const here = page.url();
  await page.goto(`${here.split('#')[0]}#/review`);
  await expect(page).toHaveURL(/queue=review/);
  await expect(page.getByTestId('review-queue-position')).toHaveText(/^1 of \d+$/);
  await accessible(page, 'review queue');
  await page.getByTestId('review-queue-next').click();
  await expect(page.getByTestId('review-queue-position')).toHaveText(/^2 of \d+$/);
  await page.getByTestId('review-queue-previous').click();
  await expect(page.getByTestId('review-queue-position')).toHaveText(/^1 of \d+$/);
  expect(errors).toEqual([]);
});

test('the ready list of plans (PLAN-P1-002)', async ({ page }) => {
  const errors = watch(page);
  await signIn(page, '/#/plans');
  await expect(page.getByRole('heading', { name: 'Plans' })).toBeVisible();
  const ready = page.waitForResponse((r) => r.url().includes('/api/plans?ready=true'));
  await page.getByTestId('plan-filter').selectOption('ready');
  expect((await ready).status()).toBe(200);
  // a plan saved now waits 24 hours, so every plan listed here is marked ready
  const rows = page.getByTestId('plan-list-row');
  const marked = page.getByTestId('plan-ready');
  await expect(marked).toHaveCount(await rows.count());
  await accessible(page, 'ready plans');
  expect(errors).toEqual([]);
});
