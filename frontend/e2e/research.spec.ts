import { execSync } from 'node:child_process';
import { expect, request, test } from '@playwright/test';
import { accessible, send, signIn } from './helpers';

const readKeyCommand = process.env.E2E_KEY_COMMAND;

// the smallest PNG: one see-through pixel
const PIXEL =
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==';

test('an agent uploads research on a trade; it is shown safely, with versions (spec 7)', async ({
  page,
  baseURL,
}) => {
  test.skip(!readKeyCommand, 'set E2E_KEY_COMMAND to read keys from the app secret store');
  const errors: string[] = [];
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));
  page.on('pageerror', (e) => errors.push(e.message));
  const dialogs: string[] = [];
  page.on('dialog', (d) => {
    dialogs.push(d.message());
    void d.dismiss();
  });
  const run = Date.now().toString(36).slice(-6);
  const name = `r2e-${run}`;
  const symbol = `R${run.toUpperCase()}`;

  await signIn(page, '/#/agent-keys');
  await page.getByTestId('agent-key-name').fill(name);
  await page.getByTestId('agent-key-add').click();
  await expect(page.getByTestId('agent-key-made')).toContainText(name);
  const item = await page.evaluate(
    async (n) =>
      (await (await fetch('/api/agent-keys')).json()).items.find(
        (k: { name: string }) => k.name === n,
      ).item as string,
    name,
  );
  const key = execSync(readKeyCommand!.replace('{file}', item.replace(/^trading-journal-/, '')))
    .toString()
    .trim();

  expect(
    await send(page, 'POST', '/api/fills', {
      broker: 'e2e',
      account: `R${run}`,
      symbol,
      side: 'buy',
      quantity: '10',
      price: '20',
      executedAt: new Date().toISOString(),
    }),
  ).toBe(201);
  const tradeId = await page.evaluate(
    async (s) => (await (await fetch(`/api/trades?symbol=${s}`)).json()).items[0].id,
    symbol,
  );

  const agent = await request.newContext({
    baseURL,
    extraHTTPHeaders: { Authorization: `Bearer ${key}` },
  });
  const body = {
    symbol,
    type: 'setup',
    date: '2024-01-02',
    verdict: 'CONDITIONAL_PASS',
    title: 'Made-up setup',
    key: `e2e-${run}`,
    tradeId,
    markdown:
      '## Made-up\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n<script>alert("x")</script>\n\n' +
      '<img src=x onerror="alert(1)">\n\n[bad](javascript:alert(1))',
    files: [{ name: 'pixel.png', data: PIXEL }],
  };
  const first = await agent.post('/api/analyses', { data: body });
  expect(first.status()).toBe(201);
  const again = await agent.post('/api/analyses', { data: body });
  expect(again.status()).toBe(200); // the same upload is saved once

  await page.goto(`/#/trades/${tradeId}`);
  const row = page.getByTestId('research-list-row');
  await expect(row).toContainText('Made-up setup');
  await expect(row).toContainText('on this trade');
  await row.getByTestId('research-open').click();
  const version = page.getByTestId('research-version');
  await expect(version.getByRole('table')).toBeVisible();
  const picture = version.getByRole('img', { name: 'pixel.png' });
  await expect(picture).toBeVisible();
  // pictures load lazily, so wait until this one has
  await expect.poll(() => picture.evaluate((i: HTMLImageElement) => i.naturalWidth)).toBe(1);
  await expect(version.locator('script, [onerror]')).toHaveCount(0);
  await expect(version.locator('a[href^="javascript"]')).toHaveCount(0);
  await accessible(page, 'research on a trade');

  // a second version with the same key
  expect(
    (await agent.post('/api/analyses', { data: { ...body, markdown: 'newer' } })).status(),
  ).toBe(201);
  await page.reload();
  await page.getByTestId('research-open').click();
  await expect(page.getByTestId('research-version')).toContainText('newer');
  await page.getByRole('button', { name: 'Version 1' }).click();
  await expect(page.getByTestId('research-version').getByRole('table')).toBeVisible();

  // phone width: nothing pushes the page sideways
  await page.setViewportSize({ width: 375, height: 800 });
  const wide = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1);
  expect(wide).toBe(false);

  await agent.dispose();
  expect(dialogs).toEqual([]);
  expect(errors).toEqual([]);
});
