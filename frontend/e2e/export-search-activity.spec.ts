import { execSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { expect, request, test } from '@playwright/test';
import { accessible, send, signIn } from './helpers';

const readKeyCommand = process.env.E2E_KEY_COMMAND;

test('a weekly CSV, a research search and what an agent sent (PERF-P1-003, API-P1-002, API-P1-003)', async ({
  page,
  baseURL,
}) => {
  test.skip(!readKeyCommand, 'set E2E_KEY_COMMAND to read keys from the app secret store');
  const errors: string[] = [];
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));
  page.on('pageerror', (e) => errors.push(e.message));
  const run = Date.now().toString(36).slice(-6);
  const name = `x2e-${run}`;
  const word = `zq${run}`; // a made-up word no other test writes

  // a closed trade, so the weekly table has a row
  await signIn(page, '/#/agent-keys');
  // signed in once the screen is there
  await expect(page.getByTestId('agent-key-name')).toBeVisible();
  const fill = (side: string, price: string, at: string) =>
    send(page, 'POST', '/api/fills', {
      broker: 'e2e', account: `X${run}`, symbol: `X${run.toUpperCase()}`, side,
      quantity: '10', price, executedAt: at,
    }); // prettier-ignore
  expect(await fill('buy', '20', '2001-06-04T14:00:00Z')).toBe(201);
  expect(await fill('sell', '21', '2001-06-05T14:00:00Z')).toBe(201);

  // an agent key, an update with the word, one without, and one refused change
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
  const update = (date: string, title: string, markdown: string) =>
    agent.post('/api/analyses', {
      data: { subject: 'market', period: 'daily', date, title, markdown },
    });
  expect((await update('2001-06-06', 'Made-up day one', `breadth ${word} made up`)).status()).toBe(
    201,
  );
  expect((await update('2001-06-07', 'Made-up day two', 'nothing to find')).status()).toBe(201);
  expect((await agent.post('/api/setups', { data: { name: 'made-up' } })).status()).toBe(403);

  // what the agent sent, in words, the refused one marked
  await page.reload();
  const activity = page.getByTestId('agent-activity-row').filter({ hasText: name });
  await expect(activity).toHaveCount(3);
  await expect(activity.nth(0)).toContainText('Refused: agents cannot do this');
  await expect(activity.nth(1)).toContainText('Uploaded research');
  await accessible(page, 'agents with activity');

  // the Market tab finds the update with the word
  await page.goto('/#/market');
  await page.getByRole('button', { name: 'Daily' }).click();
  const box = page.getByRole('searchbox', { name: 'Search market updates' });
  await box.fill(word);
  await box.press('Enter');
  await expect(page.getByTestId('market-update')).toContainText('Made-up day one');
  await expect(page.getByTestId('market-list-row')).toHaveCount(0);
  await accessible(page, 'market search');

  // the weekly table as CSV
  await page.goto('/#/statistics');
  await page.getByTestId('statistics-view-weekly').click();
  await expect(page.getByTestId('period-row').first()).toBeVisible();
  const waiting = page.waitForEvent('download');
  await page.getByTestId('statistics-weekly-csv').click();
  const download = await waiting;
  expect(download.suggestedFilename()).toMatch(/^weekly-\d{4}-\d{2}-\d{2}\.csv$/);
  const text = readFileSync(await download.path())
    .toString('utf8')
    .replace('﻿', '');
  expect(text.split('\r\n')[0]).toBe('Week of,Trades,Wins,Losses,Break-even,Net P&L,Win rate (%)');
  await accessible(page, 'weekly table with its download');
  expect(errors).toEqual([]);
});
