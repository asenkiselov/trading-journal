import { execSync } from 'node:child_process';
import { expect, request, test } from '@playwright/test';
import { accessible, otherPassword, otherUsername, signIn, username } from './helpers';

const readKeyCommand = process.env.E2E_KEY_COMMAND;

test('a weekly market update drawn, shared with another user, and taken back', async ({
  page,
  browser,
  baseURL,
}) => {
  test.skip(!readKeyCommand, 'set E2E_KEY_COMMAND to read keys from the app secret store');
  test.skip(!otherUsername, 'set E2E_OTHER_USERNAME and E2E_OTHER_PASSWORD for a second account');
  const errors: string[] = [];
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));
  page.on('pageerror', (e) => errors.push(e.message));
  const run = Date.now().toString(36).slice(-6);
  const name = `m2e-${run}`;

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
  const agent = await request.newContext({
    baseURL,
    extraHTTPHeaders: { Authorization: `Bearer ${key}` },
  });

  // made-up figures only; the latest date in the run, so it opens first
  const sent = await agent.post('/api/analyses', {
    data: {
      subject: 'market',
      period: 'weekly',
      date: '2099-01-09',
      title: `Made-up week ${run}`,
      markdown: '## What happened\n\nMade-up text.\n\n<script>alert(1)</script>',
      shareWithEveryone: true,
      blocks: {
        gate: { status: 'RED', weeks: 3, toYellow: 'Made-up', toGreen: 'Made-up' },
        indexes: [{ symbol: 'IDX', close: '99', average50: '100', slope: 'falling' }],
        state: { distribution: 'SEVERE', distributionDays: 6, rallyDay: 1, exposure: '0-25%' },
        days: [{ date: '2099-01-05', note: 'made-up', moves: [{ symbol: 'IDX', change: '-1.3' }] }],
        sectors: [
          { name: 'Made-up one', change: '6.2', mark: 'long' },
          { name: 'Made-up two', change: '-5.8', mark: 'short' },
        ],
        events: [{ date: '2099-01-12', what: 'Made-up event', importance: 'high' }],
      },
    },
  });
  expect(sent.status()).toBe(201);
  const id = (await sent.json()).id as string;

  await page.goto('/#/market');
  const update = page.getByTestId('market-update');
  await expect(update.getByRole('heading', { name: `Made-up week ${run}` })).toBeVisible();
  await expect(page.getByTestId('market-gate')).toContainText('RED');
  await expect(page.getByTestId('market-index-card')).toContainText('−1.00% vs 50-day');
  await expect(page.getByTestId('market-days').getByRole('table')).toContainText('−1.3%');
  await expect(page.getByTestId('market-sector-row')).toHaveCount(2);
  await expect(page.getByTestId('market-event')).toContainText('Made-up event');
  await expect(update.locator('script')).toHaveCount(0);
  await expect(page.getByTestId('market-share-proposed')).toBeVisible();
  await accessible(page, 'market');
  await page.getByTestId('market-share').click();
  await expect(page.getByTestId('market-unshare')).toBeVisible();

  // a second user sees it read-only, beside their own positions
  const other = await browser.newContext();
  const theirs = await other.newPage();
  await signIn(theirs, '/#/market', { username: otherUsername, password: otherPassword });
  await expect(theirs.getByTestId('market-shared-by')).toContainText(`shared by ${username}`);
  await expect(theirs.getByTestId('market-gate')).toContainText('RED');
  await expect(theirs.getByTestId('market-share')).toHaveCount(0);
  await expect(theirs.getByTestId('market-unshare')).toHaveCount(0);
  await expect(theirs.getByText('No open positions.')).toBeVisible();
  expect(
    await theirs.evaluate(
      (i) => fetch(`/api/analyses/${i}/unshare`, { method: 'POST' }).then((r) => r.status),
      id,
    ),
  ).toBe(404);

  await page.getByTestId('market-unshare').click();
  await expect(page.getByTestId('market-share')).toBeVisible();
  await theirs.reload();
  await expect(theirs.getByTestId('market-empty')).toBeVisible();
  expect(await theirs.evaluate((i) => fetch(`/api/analyses/${i}`).then((r) => r.status), id)).toBe(
    404,
  );

  // phone width: nothing pushes the page sideways
  await page.setViewportSize({ width: 375, height: 800 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1)).toBe(
    false,
  );

  await other.close();
  await agent.dispose();
  expect(errors).toEqual([]);
});
