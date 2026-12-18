import { expect, test } from '@playwright/test';
import { accessible, send, signIn } from './helpers';

// made-up trades in February 2001, a range no other test uses
const FILLS: [string, string, string, string][] = [
  ['S2A', 'buy', '10', '05'],
  ['S2A', 'sell', '13', '06'], // +30
  ['S2B', 'buy', '10', '06'],
  ['S2B', 'sell', '9', '07'], // -10
  ['S2C', 'buy', '10', '07'],
  ['S2C', 'sell', '10', '08'], // break even
  ['S2D', 'sell', '20', '08'],
  ['S2D', 'buy', '18', '09'], // a short, +20
];

test('statistics for a range, filtered by direction, with the account left as it is', async ({
  page,
}) => {
  const errors: string[] = [];
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));
  page.on('pageerror', (e) => errors.push(e.message));

  await signIn(page, '/#/statistics');
  await expect(page.getByRole('heading', { name: 'Statistics' })).toBeVisible();
  for (const [symbol, side, price, day] of FILLS)
    expect(
      await send(page, 'POST', '/api/fills', {
        broker: 'e2e',
        account: 'S1',
        symbol,
        side,
        quantity: '10',
        price,
        executedAt: `2001-02-${day}T15:00:00Z`,
      }),
    ).toBe(201);

  const figure = (label: string) =>
    page.getByTestId('statistics-figure').filter({ has: page.getByText(label, { exact: true }) });
  await page.getByTestId('statistics-filter-from').fill('2001-02-01');
  await page.getByTestId('statistics-filter-to').fill('2001-02-28');
  await expect(figure('Closed trades')).toHaveText(/^Closed trades4$/);
  await expect(figure('Wins and losses')).toContainText('2 / 1');
  await expect(figure('Wins and losses')).toContainText('1 break-even trade');
  await expect(figure('Net P&L')).toHaveText(/^Net P&L40\.00From/);
  // typed trades are not reviewed yet, so none is scored for R
  await expect(figure('Average R')).toContainText('n/a');
  await expect(figure('Average R')).toContainText('0 of 4 trades');
  await accessible(page, 'statistics');

  const accounts = page.getByRole('region', { name: 'Accounts' });
  const before = await accounts.textContent();
  await page.getByTestId('statistics-filter-direction').selectOption('short');
  await expect(figure('Closed trades')).toHaveText(/^Closed trades1$/);
  await expect(figure('Net P&L')).toHaveText(/^Net P&L20\.00From/);
  expect(await accounts.textContent()).toBe(before);

  await page.getByTestId('statistics-filter-clear').click();
  await expect(page.getByTestId('statistics-filter-from')).toHaveValue('');

  // phone width: nothing pushes the page sideways
  await page.setViewportSize({ width: 375, height: 800 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1)).toBe(
    false,
  );
  expect(errors).toEqual([]);
});

test('exit quality reads uploaded daily bars, and the page stays accessible (PERF-P1-002)', async ({
  page,
}) => {
  const errors: string[] = [];
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));
  page.on('pageerror', (e) => errors.push(e.message));

  await signIn(page, '/#/statistics');
  await expect(page.getByRole('heading', { name: 'Statistics' })).toBeVisible();
  // made-up long in March 2001: in at 10 on the 5th, out at 11 on the 6th
  for (const [side, price, day] of [
    ['buy', '10', '05'],
    ['sell', '11', '06'],
  ])
    expect(
      await send(page, 'POST', '/api/fills', {
        broker: 'e2e',
        account: 'S1',
        symbol: 'S3E',
        side,
        quantity: '10',
        price,
        executedAt: `2001-03-${day}T15:00:00Z`,
      }),
    ).toBe(201);
  // every weekday from the entry to the 10th trading day after the exit (the 20th)
  const days = [5, 6, 7, 8, 9, 12, 13, 14, 15, 16, 19, 20];
  const bars = days.map((d) => ({
    symbol: 'S3E',
    day: `2001-03-${String(d).padStart(2, '0')}`,
    open: '10',
    high: d === 20 ? '13' : '12', // the 20th is after the exit: not part of best
    low: '9',
    close: d === 20 ? '13' : '10',
  }));
  expect(await send(page, 'POST', '/api/bars', { bars })).toBe(200);

  await page.getByTestId('statistics-view-exits').click();
  await page.getByTestId('statistics-filter-from').fill('2001-03-01');
  await page.getByTestId('statistics-filter-to').fill('2001-03-31');
  const row = page.getByTestId('exit-row').filter({ hasText: 'S3E' });
  // best 12 is +20% on 10; worst 9 is -10%; 13 after selling at 11 is +18.18%
  await expect(row).toContainText('12 (+20%)');
  await expect(row).toContainText('9 (-10%)');
  await expect(row).toContainText('13 (+18.18%)');
  await accessible(page, 'exit quality');

  await page.getByTestId('statistics-view-equity').click();
  await accessible(page, 'equity with the S&P 500');
  expect(errors).toEqual([]);
});
