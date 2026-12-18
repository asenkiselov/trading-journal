import { expect, test } from '@playwright/test';
import { accessible, send, signIn } from './helpers';

// a made-up Flex report: a made-up account, in May 2001, a range no other test uses
const ACCOUNT = 'UE2E00001';
const el = (tag: string, attrs: Record<string, string>) =>
  `<${tag} ${Object.entries(attrs)
    .map(([k, v]) => `${k}="${v}"`)
    .join(' ')} />`;

function statement(day: string, content: Record<string, string[]>) {
  const tags: Record<string, string> = {
    trades: 'Trades',
    positions: 'OpenPositions',
    cash: 'CashTransactions',
    borrow: 'HardToBorrowDetails',
    values: 'EquitySummaryInBase',
    rates: 'ConversionRates',
  };
  const sections = Object.entries(tags)
    .map(([name, tag]) => `<${tag}>${(content[name] ?? []).join('')}</${tag}>`)
    .join('');
  return (
    `<FlexStatement accountId="${ACCOUNT}" fromDate="${day}" toDate="${day}" ` +
    `whenGenerated="${day};235959">${sections}</FlexStatement>`
  );
}

const value = (day: string, total: string) =>
  el('EquitySummaryByReportDateInBase', {
    accountId: ACCOUNT,
    currency: 'USD',
    reportDate: day,
    cash: '100',
    stock: '0',
    total,
    dividendAccruals: '0',
    interestAccruals: '0',
  });

function report(symbol: string) {
  const first = statement('20010502', {
    cash: [
      el('CashTransaction', {
        accountId: ACCOUNT,
        transactionID: 'e2e-c1',
        type: 'Deposits/Withdrawals',
        amount: '1000',
        currency: 'USD',
        fxRateToBase: '1',
        dateTime: '20010502',
        reportDate: '20010502',
        symbol: '',
        description: 'made up',
        levelOfDetail: 'DETAIL',
      }),
    ],
    trades: [
      el('Trade', {
        accountId: ACCOUNT,
        symbol,
        assetCategory: 'STK',
        subCategory: 'COMMON',
        currency: 'USD',
        dateTime: '20010502;100000',
        reportDate: '20010502',
        buySell: 'BUY',
        quantity: '10',
        tradePrice: '50',
        ibCommission: '-1',
        ibCommissionCurrency: 'USD',
        ibExecID: `e2e-${symbol}`,
        ibOrderID: '1',
        multiplier: '1',
        levelOfDetail: 'EXECUTION',
        transactionType: 'ExchTrade',
      }),
    ],
    values: [value('20010502', '1049')],
  });
  const second = statement('20010503', { values: [value('20010503', '1063')] });
  return (
    '<FlexQueryResponse queryName="made-up" type="AF">' +
    `<FlexStatements count="2">${first}${second}</FlexStatements></FlexQueryResponse>`
  );
}

test('load a Flex file, see it in the history, a period return and a split preview (SYNC-P1-001..003, CAP-P1-001)', async ({
  page,
}) => {
  const errors: string[] = [];
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));
  page.on('pageerror', (e) => errors.push(e.message));
  const symbol = `SF${Date.now().toString(36).toUpperCase().slice(-4)}`;

  await signIn(page, '/#/sync');
  await expect(page.getByRole('heading', { name: 'Sync', exact: true })).toBeVisible();
  const connection = { queryId: '55', historyStart: '2001-05-01' };
  expect(await send(page, 'PUT', '/api/connections/ibkr', connection)).toBe(200);
  await page.reload();

  await page.getByTestId('sync-file-input').setInputFiles({
    name: 'made-up.xml',
    mimeType: 'text/xml',
    buffer: Buffer.from(report(symbol)),
  });
  await page.getByTestId('sync-file-load').click();
  await expect(page.getByTestId('sync-file-result')).toHaveText(
    /^Loaded: 1 new executions?, 1 cash items?\.$/,
  );
  const row = page.getByTestId('sync-history-row').first();
  await expect(row).toContainText('Downloaded file');
  await expect(row).toContainText('2001-05-02 to 2001-05-03');
  await accessible(page, 'sync with history');

  // a split preview: the trade is open across the 10th
  await page.getByTestId('sync-split').click();
  const dialog = page.getByTestId('split-modal');
  await dialog.getByLabel('Ticker').fill(symbol);
  await dialog.getByLabel('Account').fill(ACCOUNT);
  await dialog.getByLabel('Split day').fill('2001-05-10');
  await dialog.getByLabel('New shares').fill('2');
  await dialog.getByLabel('For old shares').fill('1');
  await dialog.getByTestId('split-preview').click();
  await expect(dialog.getByTestId('split-row')).toHaveText('10 → 2050 → 25');
  await accessible(page, 'split preview');
  await dialog.getByTestId('split-cancel').click();

  // the account's return for days of my choice: 1063 / 1049 - 1
  await page.goto('/#/account');
  const panel = page
    .locator(`[data-testid="account-row"][data-id="ibkr/${ACCOUNT}"]`)
    .getByTestId('period-return');
  await panel.getByLabel('Period').selectOption('custom');
  await panel.getByLabel('From').fill('2001-05-03');
  await panel.getByLabel('To').fill('2001-05-31');
  await expect(panel.getByTestId('period-return-value')).toHaveText('1.3346%');
  await expect(panel.getByTestId('period-return-days')).toHaveText(
    'From the close of 2001-05-02 to 2001-05-03.',
  );
  await accessible(page, 'account with a period');
  expect(errors).toEqual([]);
});
