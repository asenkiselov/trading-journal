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
