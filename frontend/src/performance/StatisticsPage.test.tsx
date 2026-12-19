import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { server, setup } from '@/test/server';
import { StatisticsPage } from './StatisticsPage';
import type { Statistics, TradeFigures } from './types';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

// all figures made up
const trades = (over: Partial<TradeFigures> = {}): TradeFigures => ({
  counts: { closed: 4, open: 1, wins: 2, losses: 1, breakEven: 1 },
  net: '30.00',
  winRate: '0.6667',
  averageWinner: '20.00',
  averageLoser: '-10.00',
  biggestWinner: '30.00',
  biggestLoser: '-10.00',
  winLossRatio: '2',
  holdDaysWinners: '1',
  holdDaysLosers: '2.5',
  expectancy: '7.50',
  profitability: '1.3334',
  r: {
    all: { average: '0.75', counted: 3, of: 4 },
    winners: { average: '1.5', counted: 2, of: 2 },
    losers: { average: '-0.75', counted: 1, of: 1 },
    leftOut: { needsReview: 1, estimatedStop: 0 },
  },
  ...over,
});

const answer = (over: Partial<Statistics> = {}): Statistics => ({
  filter: { from: null, to: null, setupId: null, direction: null },
  trades: trades(),
  accounts: [
    {
      broker: 'test',
      account: 'A1',
      asOf: '2024-03-15',
      value: '1330.00',
      initialCapital: { date: '2024-03-01', amount: '1000.00' },
      deposits: '1500.00',
      withdrawals: '-200.00',
      netPutIn: '1300.00',
      result: '30.00',
      return: '0.0231',
      firstTradeDate: '2024-03-04',
      lastTradeDate: '2024-03-13',
      approximate: false,
      problems: [],
      unfiltered: true,
    },
  ],
  provisional: { provisional: false, reasons: [] },
  ...over,
});

const SETUPS = 'GET /api/setups';

function figure(name: string) {
  const card = screen
    .getAllByTestId('statistics-figure')
    .find((c) => within(c).queryByText(name, { exact: true }));
  if (!card) throw new Error(`no figure ${name}`);
  return card.textContent ?? '';
}

test('every figure shows with the trades it rests on', async () => {
  server({ 'GET /api/statistics': [200, answer()], [SETUPS]: [200, { items: [setup()] }] });
  render(<StatisticsPage />);
  await screen.findByTestId('statistics-account');
  expect(figure('Closed trades')).toContain('4');
  expect(figure('Win rate')).toContain('66.67%');
  expect(figure('Win rate')).toContain('2 wins, 1 loss');
  expect(figure('Net P&L')).toContain('30.00');
  expect(figure('Average loser')).toContain('-10.00');
  expect(figure('Win/loss ratio')).toContain('2 : 1');
  expect(figure('Average R')).toContain('0.75');
  expect(figure('Average R')).toContain('3 of 4 trades');
  expect(screen.getByText(/1 needs review/)).toBeTruthy();
  const account = screen.getByTestId('statistics-account');
  expect(account.textContent).toContain('Filters do not apply');
  expect(account.textContent).toContain('1,500.00');
  expect(account.textContent).toContain('2024-03-04');
  expect(account.textContent).not.toContain('-200.00');
  expect(account.textContent).toContain('200.00');
});

test('figures with nothing to divide by say n/a', async () => {
  const empty = trades({
    counts: { closed: 0, open: 0, wins: 0, losses: 0, breakEven: 0 },
    net: '0.00',
    winRate: null,
    averageWinner: null,
    averageLoser: null,
    biggestWinner: null,
    biggestLoser: null,
    winLossRatio: null,
    holdDaysWinners: null,
    holdDaysLosers: null,
    expectancy: null,
    profitability: null,
    r: {
      all: { average: null, counted: 0, of: 0 },
      winners: { average: null, counted: 0, of: 0 },
      losers: { average: null, counted: 0, of: 0 },
      leftOut: { needsReview: 0, estimatedStop: 0 },
    },
  });
  server({
    'GET /api/statistics': [200, answer({ trades: empty, accounts: [] })],
    [SETUPS]: [200, { items: [] }],
  });
  render(<StatisticsPage />);
  expect(await screen.findByTestId('statistics-empty')).toBeTruthy();
  expect(figure('Win rate')).toContain('n/a');
  expect(figure('Average R')).toContain('n/a');
  expect(figure('Expectancy')).toContain('n/a');
});

test('filters reload the figures and clear puts them back', async () => {
  const api = server({
    'GET /api/statistics': [200, answer()],
    'GET /api/statistics?direction=short': [200, answer({ trades: trades({ net: '-5.00' }) })],
    'GET /api/statistics?setupId=s1': [200, answer()],
    [SETUPS]: [200, { items: [setup()] }],
  });
  render(<StatisticsPage />);
  await screen.findByTestId('statistics-account');
  fireEvent.change(screen.getByTestId('statistics-filter-direction'), {
    target: { value: 'short' },
  });
  await waitFor(() => expect(figure('Net P&L')).toContain('-5.00'));
  fireEvent.click(screen.getByTestId('statistics-filter-clear'));
  await waitFor(() => expect(figure('Net P&L')).toContain('30.00'));
  fireEvent.change(screen.getByTestId('statistics-filter-setup'), { target: { value: 's1' } });
  await waitFor(() =>
    expect(api.calls.some((c) => c.path === '/api/statistics?setupId=s1')).toBe(true),
  );
});

test('a date range goes to the server as from and to', async () => {
  const api = server({
    'GET /api/statistics': [200, answer()],
    'GET /api/statistics?from=2024-03-01': [200, answer()],
    [SETUPS]: [200, { items: [] }],
  });
  render(<StatisticsPage />);
  await screen.findByTestId('statistics-account');
  fireEvent.change(screen.getByTestId('statistics-filter-from'), {
    target: { value: '2024-03-01' },
  });
  await waitFor(() =>
    expect(api.calls.some((c) => c.path === '/api/statistics?from=2024-03-01')).toBe(true),
  );
});

test('provisional figures say why', async () => {
  server({
    'GET /api/statistics': [
      200,
      answer({
        provisional: { provisional: true, reasons: ['1 position differs from the broker.'] },
      }),
    ],
    [SETUPS]: [200, { items: [] }],
  });
  render(<StatisticsPage />);
  const banner = await screen.findByTestId('statistics-provisional');
  expect(banner.textContent).toContain('1 position differs from the broker.');
});

test('a failed load says so', async () => {
  server({
    'GET /api/statistics': [500, { detail: 'Made-up failure.' }],
    [SETUPS]: [200, { items: [] }],
  });
  render(<StatisticsPage />);
  expect((await screen.findByTestId('statistics-error')).textContent).toContain(
    'Something went wrong',
  );
});

test('a range that ends before it starts is named and not sent', async () => {
  const api = server({
    'GET /api/statistics': [200, answer()],
    'GET /api/statistics?to=2024-03-01': [200, answer()],
    [SETUPS]: [200, { items: [] }],
  });
  render(<StatisticsPage />);
  await screen.findByTestId('statistics-account');
  fireEvent.change(screen.getByTestId('statistics-filter-to'), { target: { value: '2024-03-01' } });
  fireEvent.change(screen.getByTestId('statistics-filter-from'), {
    target: { value: '2024-03-09' },
  });
  expect(await screen.findByTestId('statistics-filter-problem')).toBeTruthy();
  expect(api.calls.some((c) => c.path.includes('from=2024-03-09'))).toBe(false);
  // the figures for the last range that made sense stay
  expect(screen.getByTestId('statistics-account')).toBeTruthy();
  // other filters still apply meanwhile
  fireEvent.change(screen.getByTestId('statistics-filter-direction'), {
    target: { value: 'short' },
  });
  await waitFor(() =>
    expect(api.calls.some((c) => c.path === '/api/statistics?to=2024-03-01&direction=short')).toBe(
      true,
    ),
  );
});

test('leads with the net result of the closed trades, with win rate and expectancy beside it', async () => {
  server({ 'GET /api/statistics': [200, answer()], [SETUPS]: [200, { items: [setup()] }] });
  render(<StatisticsPage />);
  const headline = await screen.findByTestId('statistics-headline');
  const t = answer().trades;
  expect(headline.textContent).toContain(`net from ${t.counts.closed} closed trades`);
  expect(headline.textContent).toContain('win rate');
  expect(headline.textContent).toContain('expectancy');
});

test('the view switch marks the open view with an ink rule', async () => {
  server({ 'GET /api/statistics': [200, answer()], [SETUPS]: [200, { items: [setup()] }] });
  render(<StatisticsPage />);
  const summary = screen.getByTestId('statistics-view-summary');
  expect(summary.getAttribute('aria-pressed')).toBe('true');
  expect(summary.className).toContain('border-accent');
  expect(screen.getByTestId('statistics-view-weekly').className).not.toContain('border-accent');
});
