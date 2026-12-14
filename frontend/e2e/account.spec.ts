import { expect, test } from '@playwright/test';
import { accessible, signIn } from './helpers';

test('see the account: add a deposit, read the figures, void it (CAP-P0-001, 003)', async ({
  page,
}) => {
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await signIn(page, '/#/account');
  await page.getByTestId('account-add').click();
  await page.getByTestId('account-cash-account').fill('ACC1');
  await page.getByTestId('account-cash-day').fill('2024-03-04');
  await page.getByTestId('account-cash-amount').fill('1234');
  await page.getByTestId('account-cash-note').fill('made-up deposit');
  await accessible(page, 'cash item form');
  await page.getByTestId('account-cash-save').click();

  // other tests add their own made-up accounts, so look for this one
  const figures = page.getByTestId('account-figures').filter({ hasText: 'ACC1' });
  await expect(figures).toContainText('1,234.00');
  await expect(figures).toContainText('not available');
  await accessible(page, 'account');

  const row = page.getByTestId('account-cash-row').filter({ hasText: 'made-up deposit' });
  await row.getByTestId('account-cash-void').click();
  await expect(row).toContainText('voided');

  await page.setViewportSize({ width: 375, height: 800 });
  await accessible(page, 'account narrow');
  const wide = await page.evaluate(() => document.documentElement.scrollWidth);
  expect(wide).toBeLessThanOrEqual(375);
  expect(errors).toEqual([]);
});
