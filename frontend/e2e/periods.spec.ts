import { expect, test } from '@playwright/test';
import { accessible, send, signIn } from './helpers';

// made-up trades in January 1999, in an account no other test uses
const FILLS: [string, string, string, string][] = [
  ['P9A', 'buy', '10', '04'],
  ['P9A', 'sell', '13', '05'], // +30, week of 4 January
  ['P9B', 'buy', '10', '07'],
  ['P9B', 'sell', '9', '10'], // -10, Sunday: still the week of 4 January
  ['P9C', 'buy', '10', '11'],
  ['P9C', 'sell', '12', '12'], // +20, week of 11 January
];

test('weeks and months of one account, and its equity view', async ({ page }) => {
  const errors: string[] = [];
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));
  page.on('pageerror', (e) => errors.push(e.message));

  await signIn(page, '/#/statistics');
  await expect(page.getByRole('heading', { name: 'Statistics' })).toBeVisible();
  for (const [symbol, side, price, day] of FILLS)
    expect(
      await send(page, 'POST', '/api/fills', {
        broker: 'e2e',
        account: 'P1',
        symbol,
        side,
        quantity: '10',
        price,
        executedAt: `1999-01-${day}T15:00:00Z`,
      }),
    ).toBe(201);

  const pick = async () => {
    // other tests' accounts may be there too
    const picker = page.getByTestId('statistics-account-pick');
    if (await picker.isVisible()) await picker.selectOption({ label: 'e2e P1' });
  };
  const row = (name: string) => page.getByTestId('period-row').filter({ hasText: name });
  const cells = (name: string) => row(name).getByRole('cell').allTextContents();

  await page.getByTestId('statistics-view-weekly').click();
  await expect(page.getByTestId('period-row').first()).toBeVisible();
  await accessible(page, 'statistics weeks');
  await pick();
  await page.getByTestId('period-show-all').click();
  await expect.poll(() => cells('1999-01-04')).toEqual([
    '1999-01-04', '2', '1', '1', '0', '20.00', '50%',
  ]); // prettier-ignore
  expect(await cells('1999-01-11')).toEqual(['1999-01-11', '1', '1', '0', '0', '20.00', '100%']);

  await page.getByTestId('statistics-view-monthly').click();
  await expect(page.getByTestId('period-row').first()).toBeVisible();
  await accessible(page, 'statistics months');
  await pick();
  await page.getByTestId('period-show-all').click();
  await expect.poll(async () => (await cells('1999-01')).slice(0, 8)).toEqual([
    '1999-01', '3', '2', '1', '0', '40.00', '66.67%', 'n/a (0 of 3)',
  ]); // prettier-ignore

  // phone width: the table scrolls inside its box, the page never does
  await page.setViewportSize({ width: 375, height: 800 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1)).toBe(
    false,
  );

  await page.getByTestId('statistics-view-equity').click();
  await expect(
    page.getByTestId('equity-empty').or(page.getByRole('heading', { name: 'e2e P1' })),
  ).toBeVisible();
  await accessible(page, 'statistics periods');
  expect(errors).toEqual([]);
});
