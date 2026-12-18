import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { server } from '@/test/server';
import { StatisticsPage } from './StatisticsPage';
import type { EquityAccount } from './types';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

// all figures made up
const NOTHING = { provisional: false, reasons: [] };
const point = (
  date: string,
  value: string,
  flow = '0.00',
  drawdown = '0',
  ret = '0',
  spReturn: string | null = null,
) => ({
  date,
  value,
  flow,
  return: ret,
  drawdown,
  approximate: false,
  spReturn,
});
const account = (over: Partial<EquityAccount> = {}): EquityAccount => ({
  broker: 'test',
  account: 'A1',
  approximate: false,
  points: [
    point('2024-03-01', '1000.00', '1000.00'),
    point('2024-03-04', '1100.00', '0.00', '0', '0.1'),
    point('2024-03-05', '990.00', '0.00', '-0.1', '-0.01'),
    point('2024-03-06', '6210.00', '5000.00', '0', '0.04'),
  ],
  deepest: { drawdown: '-0.1', peak: '2024-03-04', low: '2024-03-05' },
  brokenOn: null,
  benchmark: { symbol: 'SPY', label: 'S&P 500 (SPY)', missingDays: 0 },
  ...over,
});

const withSp = (missingDays = 0) =>
  account({
    points: [
      point('2024-03-01', '1000.00', '1000.00', '0', '0', '0'),
      point('2024-03-04', '1100.00', '0.00', '0', '0.1', '0.02'),
      point('2024-03-05', '990.00', '0.00', '-0.1', '-0.01', '0.015'),
    ],
    benchmark: { symbol: 'SPY', label: 'S&P 500 (SPY)', missingDays },
  });

function open(accounts: EquityAccount[]) {
  server({
    'GET /api/statistics': [200, { provisional: NOTHING }],
    'GET /api/setups': [200, { items: [] }],
    'GET /api/statistics/equity': [200, { accounts, provisional: NOTHING }],
  });
  render(<StatisticsPage />);
  fireEvent.click(screen.getByTestId('statistics-view-equity'));
}

test('the equity view draws value, money in and out, and drawdown', async () => {
  open([account()]);
  const chart = await screen.findByTestId('equity-chart');
  expect(chart.getAttribute('role')).toBe('img');
  expect(chart.getAttribute('aria-label')).toContain('test A1');
  expect(chart.querySelectorAll('[data-flow]')).toHaveLength(2);
  expect(screen.getByTestId('equity-deepest').textContent).toBe(
    'Deepest drawdown: -10% from 2024-03-04 to 2024-03-05.',
  );
  const table = screen.getByRole('table', { name: /daily values of test A1/i });
  const rows = within(table).getAllByRole('row').slice(1);
  expect(rows).toHaveLength(4);
  // newest first
  expect(within(rows[0]).getAllByRole('cell').map((c) => c.textContent)).toEqual([
    '2024-03-06', '6,210.00', '+5,000.00', '4%', '—', '0%',
  ]); // prettier-ignore
});

test('no values, nothing lost, and a broken return are said in words', async () => {
  open([
    account({ account: 'B2', points: [], deepest: null }),
    account({ account: 'C3', deepest: null, brokenOn: '2024-03-07' }),
  ]);
  expect((await screen.findByTestId('equity-no-values')).textContent).toContain(
    'No daily values from the broker yet for test B2',
  );
  expect(screen.getAllByTestId('equity-deepest')[0].textContent).toBe('No drawdown so far.');
  expect(screen.getByTestId('equity-broken').textContent).toContain('2024-03-07');
});

test('a curve that breaks on its first day says so, not that values are missing', async () => {
  open([account({ points: [], deepest: null, brokenOn: '2024-03-01' })]);
  expect((await screen.findByTestId('equity-broken')).textContent).toContain('2024-03-01');
  expect(screen.queryByTestId('equity-no-values')).toBeNull();
});

test('an approximate account says so', async () => {
  open([account({ approximate: true })]);
  expect((await screen.findByTestId('equity-approximate')).textContent).toContain('approximate');
});

test('no accounts at all', async () => {
  open([]);
  expect((await screen.findByTestId('equity-empty')).textContent).toContain('No account');
});

test('the return panel puts the account beside the S&P 500, in words as well (PERF-P1-001)', async () => {
  open([withSp(1)]);
  const panel = await screen.findByTestId('equity-vs-sp');
  expect(panel.getAttribute('role')).toBe('img');
  expect(panel.getAttribute('aria-label')).toBe(
    'Return of test A1 since 2024-03-01: -1% on 2024-03-05, against 1.5% for S&P 500 (SPY).',
  );
  expect(within(panel).getByTestId('equity-line-account')).toBeTruthy();
  expect(within(panel).getByTestId('equity-line-sp')).toBeTruthy();
  expect(screen.getByTestId('equity-sp-legend').textContent).toBe(
    'Solid line: this account. Dashed line: S&P 500 (SPY). Both from 2024-03-01.',
  );
  expect(screen.getByTestId('equity-sp-missing').textContent).toContain('1 trading day');
  // the figures are the server's, shown in the daily table too
  const table = screen.getByRole('region', { name: 'Daily values of test A1' });
  expect(
    within(table)
      .getAllByRole('columnheader')
      .map((h) => h.textContent),
  ).toContain('S&P 500 (SPY)');
  expect(within(table).getAllByRole('row')[1].textContent).toContain('1.5%');
});

test('no S&P 500 bars says so and still draws the account', async () => {
  open([account()]);
  expect((await screen.findByTestId('equity-sp-no-data')).textContent).toContain(
    'No S&P 500 (SPY) prices yet',
  );
  expect(screen.queryByTestId('equity-line-sp')).toBeNull();
  expect(screen.getByTestId('equity-chart')).toBeTruthy();
});
