import { expect, test } from '@playwright/test';
import { accessible, send, signIn } from './helpers';
import { madeUpWorkbook } from './made-up-workbook';

test('import the trade log: map, skip, apply and read the report (SYNC-P0-014 to 017)', async ({
  page,
}) => {
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await signIn(page, '/#/import');
  await expect(page.getByTestId('import-file')).toBeVisible();
  for (const [side, price, day] of [
    ['buy', '50', '04'],
    ['sell', '60', '06'],
  ])
    expect(
      await send(page, 'POST', '/api/fills', {
        broker: 'e2e',
        account: 'I1',
        symbol: 'ZZIMP',
        side,
        quantity: '10',
        price,
        commission: '1',
        executedAt: `2024-03-${day}T15:00:00Z`,
      }),
    ).toBe(201);

  await page.getByTestId('import-file').setInputFiles(madeUpWorkbook);
  await expect(page.getByTestId('import-preview')).toContainText('ZZIMP');
  await expect(page.getByTestId('import-apply')).toBeDisabled();
  await page.getByRole('combobox', { name: 'Meaning of “made-up setup”' }).selectOption('new');
  await page.getByRole('combobox', { name: 'Meaning of “breakout”' }).selectOption('none');
  const open = page.getByTestId('import-unmatched');
  await open.getByTestId('import-skip-note').fill('never traded');
  await open.getByTestId('import-skip').click();
  await expect(page.getByTestId('import-decided')).toContainText('never traded');
  // the row matched by itself can be looked at and changed
  await page.getByTestId('import-matched').getByText('Check or change').click();
  await expect(page.getByTestId('import-preview')).toContainText('1 stop at 45');
  await accessible(page, 'import preview');

  await page.getByTestId('import-apply').click();
  await page.getByTestId('import-confirm-save').click();
  await expect(page.getByTestId('import-nothing')).toBeVisible();
  await expect(page.getByTestId('import-report')).toContainText('1 row matched');
  const stored = await page.evaluate(
    async () => (await (await fetch('/api/trades?symbol=ZZIMP')).json()).items[0],
  );
  expect([stored.setup.name, stored.notes, stored.needsReview]).toEqual([
    'made-up setup',
    'a made-up note from the workbook',
    false,
  ]);
  await page.goto(`/#/trades/${stored.id}`);
  await expect(page.getByTestId('trade-detail-summary')).toBeVisible();

  await page.setViewportSize({ width: 375, height: 800 });
  await page.goto('/#/import');
  await expect(page.getByTestId('import-report')).toBeVisible();
  await accessible(page, 'import narrow');
  expect(errors).toEqual([]);
});
