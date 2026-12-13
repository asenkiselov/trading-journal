import { expect, test } from '@playwright/test';

test('page loads with status and no errors or outside requests', async ({ page, baseURL }) => {
  const errors: string[] = [];
  const outside: string[] = [];
  page.on('console', (message) => message.type() === 'error' && errors.push(message.text()));
  page.on('pageerror', (error) => errors.push(error.message));
  page.on('request', (request) => {
    const url = request.url();
    if (!url.startsWith(baseURL!) && !url.startsWith('data:')) outside.push(url);
  });

  await page.goto('/');
  await expect(page.getByTestId('health-status')).toContainText('Database: ok');
  await page.getByTestId('theme-select').selectOption('dark');
  await expect(page.locator('html')).toHaveClass(/dark/);
  expect(errors).toEqual([]);
  expect(outside).toEqual([]);
});
