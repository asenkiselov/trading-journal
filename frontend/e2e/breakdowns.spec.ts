import { expect, test } from '@playwright/test';
import { accessible, send, signIn } from './helpers';

// made-up trades in June 2003, a range no other test uses
const FILLS: [string, string, string, string][] = [
  ['B3A', 'buy', '10', '02'],
  ['B3A', 'sell', '12', '03'], // long, +20, entered Monday
  ['B3B', 'sell', '20', '05'],
  ['B3B', 'buy', '21', '06'], // short, -10, entered Thursday
];

test('breakdowns and the cost of mistakes for a range', async ({ page }) => {
  const errors: string[] = [];
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));
  page.on('pageerror', (e) => errors.push(e.message));

  await signIn(page, '/#/statistics');
  await expect(page.getByRole('heading', { name: 'Statistics' })).toBeVisible();
  for (const [symbol, side, price, day] of FILLS)
    expect(
      await send(page, 'POST', '/api/fills', {
        broker: 'e2e',
        account: 'B3',
        symbol,
        side,
        quantity: '10',
        price,
        executedAt: `2003-06-${day}T15:00:00Z`,
      }),
    ).toBe(201);

  const range = async () => {
    await page.getByTestId('statistics-filter-from').fill('2003-06-01');
    await page.getByTestId('statistics-filter-to').fill('2003-06-30');
  };
  const table = (title: string) =>
    page.getByTestId('breakdown-table').filter({ has: page.getByRole('heading', { name: title }) });
  const cells = (title: string, label: string) =>
    table(title)
      .getByTestId('breakdown-row')
      .filter({ hasText: label })
      .getByRole('cell')
      .allTextContents();

  await page.getByTestId('statistics-view-breakdowns').click();
  await range();
  await expect.poll(async () => (await cells('By direction', 'Long')).slice(0, 5)).toEqual([
    'Longsmall sample', '1', '1 / 0', '100%', '20.00',
  ]); // prettier-ignore
  expect((await cells('By direction', 'Short')).slice(0, 5)).toEqual([
    'Shortsmall sample', '1', '0 / 1', '0%', '-10.00',
  ]); // prettier-ignore
  expect((await cells('By weekday of entry', 'Thursday')).slice(1, 2)).toEqual(['1']);
  await accessible(page, 'statistics breakdowns');

  await page.getByTestId('statistics-view-mistakes').click();
  await range();
  const overall = page
    .getByRole('region', { name: 'Clean against with a break table', exact: true })
    .getByTestId('mistakes-row');
  await expect(overall).toHaveCount(2);
  // whatever breaks the rules found, the two rows are the two trades
  await expect
    .poll(async () => {
      const counts = await overall.evaluateAll((rows) =>
        rows.map((r) => Number(r.querySelectorAll('td')[1].textContent)),
      );
      return counts.reduce((a, b) => a + b, 0);
    })
    .toBe(2);
  await accessible(page, 'statistics mistakes');

  await page.setViewportSize({ width: 375, height: 800 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1)).toBe(
    false,
  );
  expect(errors).toEqual([]);
});
