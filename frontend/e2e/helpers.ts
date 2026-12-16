import AxeBuilder from '@axe-core/playwright';
import { expect, type Page } from '@playwright/test';

// a made-up account, created for the run by whoever starts the test
export const username = process.env.E2E_USERNAME;
export const password = process.env.E2E_PASSWORD;

// a second made-up account, for what one user shares with another
export const otherUsername = process.env.E2E_OTHER_USERNAME;
export const otherPassword = process.env.E2E_OTHER_PASSWORD;

export async function signIn(page: Page, path: string, as = { username, password }) {
  expect(as.username && as.password, 'set E2E_USERNAME and E2E_PASSWORD').toBeTruthy();
  await page.goto(path);
  await page.getByTestId('signin-username').fill(as.username!);
  await page.getByTestId('signin-password').fill(as.password!);
  await page.getByTestId('signin-password').press('Enter');
}

/** A request from the page itself, so it carries the session and origin. */
export const send = (page: Page, method: string, path: string, body: unknown) =>
  page.evaluate(
    async ([m, p, b]) =>
      (
        await fetch(p as string, {
          method: m as string,
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(b),
        })
      ).status,
    [method, path, body],
  );

export async function accessible(page: Page, where: string) {
  for (const theme of ['light', 'dark']) {
    // the theme switch is behind an open dialog, so set the class directly there
    if (await page.getByRole('dialog').count())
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
