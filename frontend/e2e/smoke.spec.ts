import { expect, test } from '@playwright/test';

// a made-up account, created for the run by whoever starts the test
const username = process.env.E2E_USERNAME;
const password = process.env.E2E_PASSWORD;

test('sign in, see the status page and sign out', async ({ page, baseURL }) => {
  expect(username && password, 'set E2E_USERNAME and E2E_PASSWORD').toBeTruthy();
  const errors: string[] = [];
  const outside: string[] = [];
  page.on('console', (message) => {
    // the browser logs the refused sign-in below; that one is expected
    if (message.type() === 'error' && !message.text().includes('401')) errors.push(message.text());
  });
  page.on('pageerror', (error) => errors.push(error.message));
  page.on('request', (request) => {
    const url = request.url();
    if (!url.startsWith(baseURL!) && !url.startsWith('data:')) outside.push(url);
  });
  const signIn = async (with_: string) => {
    await page.getByTestId('signin-username').fill(username!);
    await page.getByTestId('signin-password').fill(with_);
    await page.getByTestId('signin-password').press('Enter');
  };

  await page.goto('/');
  await expect(page.getByTestId('signin-submit')).toBeVisible();
  await expect(page.getByTestId('health-status')).toHaveCount(0);

  await signIn('not-the-password');
  await expect(page.getByTestId('signin-error')).toBeVisible();

  await signIn(password!);
  await expect(page.getByTestId('health-status')).toContainText('Database: ok');
  await page.reload();
  await expect(page.getByTestId('health-status')).toBeVisible();
  await page.getByTestId('theme-select').selectOption('dark');
  await expect(page.locator('html')).toHaveClass(/dark/);

  await page.getByTestId('account-signout').click();
  await expect(page.getByTestId('signin-submit')).toBeVisible();
  await page.reload();
  await expect(page.getByTestId('signin-submit')).toBeVisible();
  await expect(page.getByTestId('health-status')).toHaveCount(0);

  expect(errors).toEqual([]);
  expect(outside).toEqual([]);
});
