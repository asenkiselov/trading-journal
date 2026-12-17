import { expect, test } from '@playwright/test';
import { accessible, signIn } from './helpers';
import { madeUpWorkbook } from './made-up-workbook';

// the same made-up workbook as the import test, uploaded again: its state stays the same
test('the switch-over check: readiness, month by month, accepting (Phase 10a)', async ({
  page,
}) => {
  const errors: string[] = [];
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));
  page.on('pageerror', (e) => errors.push(e.message));

  await signIn(page, '/#/import');
  await expect(page.getByTestId('import-file')).toBeVisible();
  await page.getByTestId('import-file').setInputFiles(madeUpWorkbook);
  await expect(page.getByTestId('import-preview')).toBeVisible();

  await page.getByRole('link', { name: 'Switch-over' }).click();
  await expect(page.getByRole('heading', { name: 'Switch-over' })).toBeVisible();
  const checks = page.getByTestId('switchover-check');
  await expect(checks).toHaveCount(8);
  await expect(checks.first()).toContainText(/^(Ready|Look at this|Not yet): /);

  const march = page.getByTestId('switchover-month').filter({
    has: page.getByRole('rowheader', { name: '2024-03' }),
  });
  await expect(march).toBeVisible();
  await expect(page.getByRole('rowheader', { name: 'All' })).toBeVisible();
  await accessible(page, 'switch-over');

  const form = page.getByTestId('switchover-accept');
  await form.getByLabel('Note (optional)').fill('made-up note: checked by hand');
  await form.getByRole('button', { name: 'Accept' }).click();
  await expect(page.getByTestId('switchover-accepted')).toContainText(
    'This is for this file and these figures.',
  );
  await expect(page.getByTestId('switchover-accepted')).toContainText('checked by hand');
  await expect(checks.first()).toHaveText('Ready: Accepted for this file and these figures.');

  await page.setViewportSize({ width: 375, height: 800 });
  await page.reload();
  await expect(page.getByTestId('switchover-accept')).toBeVisible();
  await accessible(page, 'switch-over narrow');
  expect(errors).toEqual([]);
});
