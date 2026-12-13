import AxeBuilder from '@axe-core/playwright';
import { expect, type Page, test } from '@playwright/test';

// a made-up account, created for the run by whoever starts the test
const username = process.env.E2E_USERNAME;
const password = process.env.E2E_PASSWORD;

async function accessible(page: Page, where: string) {
  for (const theme of ['light', 'dark']) {
    const dialog = await page.getByRole('dialog').count();
    // the theme switch is behind an open dialog, so set the class directly there
    if (dialog)
      await page.evaluate(
        (dark) => document.documentElement.classList.toggle('dark', dark),
        theme === 'dark',
      );
    else await page.getByTestId('theme-select').selectOption(theme);
    const { violations } = await new AxeBuilder({ page }).analyze();
    const serious = violations
      .filter((v) => v.impact === 'serious' || v.impact === 'critical')
      .map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`);
    expect(serious, `${where}, ${theme}`).toEqual([]);
  }
}

test('find a trade that needs review and complete it (TRD-P0-005, 008, 009, 015)', async ({
  page,
  baseURL,
}) => {
  expect(username && password, 'set E2E_USERNAME and E2E_PASSWORD').toBeTruthy();
  const errors: string[] = [];
  const outside: string[] = [];
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));
  page.on('pageerror', (e) => errors.push(e.message));
  page.on('request', (r) => {
    if (!r.url().startsWith(baseURL!) && !r.url().startsWith('data:')) outside.push(r.url());
  });
  const run = Date.now().toString(36).toUpperCase().slice(-6);
  const symbol = `E2E${run}`;
  const setupName = `Made up ${run}`;

  await page.goto('/#/setups');
  await page.getByTestId('signin-username').fill(username!);
  await page.getByTestId('signin-password').fill(password!);
  await page.getByTestId('signin-password').press('Enter');

  await page.getByTestId('setup-add-name').fill(setupName);
  await page.getByTestId('setup-add-save').click();
  await expect(page.getByTestId('setup-list-row').filter({ hasText: setupName })).toBeVisible();
  await accessible(page, 'setups');

  const statuses = await page.evaluate(async (ticker) => {
    const send = (side: string, price: string, executedAt: string) =>
      fetch('/api/fills', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          broker: 'e2e',
          account: 'E2E',
          symbol: ticker,
          side,
          quantity: '10',
          price,
          commission: '1',
          executedAt,
        }),
      }).then((r) => r.status);
    return [
      await send('buy', '50', '2024-03-04T15:00:00Z'),
      await send('sell', '55', '2024-03-06T15:00:00Z'),
    ];
  }, symbol);
  expect(statuses).toEqual([201, 201]);

  await page.getByTestId('nav-trades').click();
  await page.getByTestId('trade-filter-status').selectOption('needs-review');
  await page.getByTestId('trade-filter-symbol').fill(symbol);
  await page.getByTestId('trade-filter-symbol').press('Enter');
  const row = page.getByTestId('trade-list-row');
  await expect(row).toHaveCount(1);
  await expect(row).toContainText('Needs review');
  await accessible(page, 'list');

  const from = page.getByTestId('trade-filter-from');
  await from.click({ position: { x: 14, y: 14 } });
  await from.pressSequentially('03012024');
  await expect(page).toHaveURL(/from=2024-/);
  await expect(row).toHaveCount(1);

  await row.getByTestId('trade-list-open').click();
  await expect(page.getByTestId('trade-review-reasons')).toContainText('No setup');
  const address = page.url();

  await page.getByTestId('complete-setup').selectOption({ label: setupName });
  await page.getByTestId('complete-notes').fill('made-up note');
  await page.getByTestId('complete-save').click();
  await expect(page.getByTestId('trade-review-reasons')).not.toContainText('No setup');

  await page.getByTestId('tranche-stop-set').click();
  await accessible(page, 'stop dialog');
  await page.keyboard.press('Escape');
  await expect(page.getByTestId('tranche-stop-set')).toBeFocused();
  await page.keyboard.press('Enter');
  await page.getByTestId('stop-price').fill('45');
  await page.getByTestId('stop-time').fill('2024-03-04T10:00');
  await page.getByTestId('stop-save').click();

  await expect(page.getByTestId('trade-review-reasons')).toHaveCount(0);
  await expect(page.getByTestId('trade-detail-summary')).toContainText('0.96');
  await expect(page.getByTestId('stop-history')).toContainText('2024-03-04 10:00 ET');
  await expect(page.getByTestId('tranche-stop-move')).toBeFocused();

  await page.reload();
  expect(page.url()).toBe(address);
  await expect(page.getByTestId('complete-notes')).toHaveValue('made-up note');
  await accessible(page, 'detail');

  await page.setViewportSize({ width: 380, height: 700 });
  for (const where of [address, `${baseURL}/#/trades`]) {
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
