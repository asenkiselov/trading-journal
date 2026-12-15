import { execSync } from 'node:child_process';
import { expect, request, test } from '@playwright/test';
import { accessible, send, signIn } from './helpers';

// how to read a key the app stored, e.g. "cat /some/folder/{file}"; set by whoever runs the
// test, as the app writes keys to its own secret store and never shows them
const readKeyCommand = process.env.E2E_KEY_COMMAND;

test('an agent key, a value offered for a blank stop, and its confirmation (spec 7)', async ({
  page,
  baseURL,
}) => {
  test.skip(!readKeyCommand, 'set E2E_KEY_COMMAND to read keys from the app secret store');
  const errors: string[] = [];
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));
  page.on('pageerror', (e) => errors.push(e.message));
  const run = Date.now().toString(36).slice(-6);
  const name = `e2e-${run}`;
  const symbol = `G${run.toUpperCase()}`;

  await signIn(page, '/#/agent-keys');
  await page.getByTestId('agent-key-name').fill(name);
  await page.getByTestId('agent-key-add').click();
  await expect(page.getByTestId('agent-key-made')).toContainText(name);
  await accessible(page, 'agent keys');
  const item = await page.evaluate(
    async (n) =>
      (await (await fetch('/api/agent-keys')).json()).items.find(
        (k: { name: string }) => k.name === n,
      ).item as string,
    name,
  );
  const file = item.replace(/^trading-journal-/, '');
  expect(file).toMatch(/^agent-[0-9a-f]{12}-e2e-/);
  const key = execSync(readKeyCommand!.replace('{file}', file)).toString().trim();
  expect(key).toMatch(/^tj_/);
  expect(await page.content()).not.toContain(key);

  expect(
    await send(page, 'POST', '/api/fills', {
      broker: 'e2e',
      account: `G${run}`,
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

  // the agent is a program, not a page: no cookie, no Origin, only its key
  const agent = await request.newContext({
    baseURL,
    extraHTTPHeaders: { Authorization: `Bearer ${key}` },
  });
  const offered = await agent.post(`/api/trades/${tradeId}/agent-entries`, {
    data: { field: 'stop', value: { price: '19' } },
  });
  expect(offered.status()).toBe(201);
  expect((await agent.post('/api/fills', { data: {} })).status()).toBe(403);

  // an agent's offer arrives in the background; the menu shows it on the next load
  await page.goto('/#/agent-entries');
  await page.reload();
  await expect(page.getByTestId('nav-agent-entries-count')).toBeVisible();
  const row = page.getByTestId('agent-entry-list-row').filter({ hasText: symbol });
  await expect(row).toContainText('Original stop');
  await expect(row).toContainText(`agent:${name}`);
  await accessible(page, 'from agents');
  await row.getByTestId('agent-entry-confirm').click();
  await expect(row).toHaveCount(0);

  await page.goto(`/#/trades/${tradeId}`);
  await expect(page.getByTestId('stop-history')).toContainText(`by agent:${name}`);
  await accessible(page, 'trade with an agent stop');

  // revoked: the agent is refused at once
  await page.goto('/#/agent-keys');
  const keyRow = page.getByTestId('agent-key-list-row').filter({ hasText: name });
  await keyRow.getByTestId('agent-key-revoke').click();
  await keyRow.getByTestId('agent-key-revoke-name').fill(name);
  await keyRow.getByTestId('agent-key-revoke-confirm').click();
  await expect(keyRow).toContainText('revoked');
  expect((await agent.get('/api/trades')).status()).toBe(401);

  await page.setViewportSize({ width: 375, height: 800 });
  await accessible(page, 'agent keys narrow');
  const wide = await page.evaluate(() => document.documentElement.scrollWidth);
  expect(wide).toBeLessThanOrEqual(375);
  expect(errors).toEqual([]);
  await agent.dispose();
});
