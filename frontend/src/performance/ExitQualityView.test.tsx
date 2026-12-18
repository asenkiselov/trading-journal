// Phase 10c: the Exit quality view (PERF-P1-002)
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { csvLines, downloads } from '@/test/downloads';
import { server } from '@/test/server';
import { StatisticsPage } from './StatisticsPage';
import type { ExitFigure, ExitQuality, ExitTrade } from './types';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

// all figures made up
const NOTHING = { provisional: false, reasons: [] };
const ok = (price: string, move: string, percent: string, r: string | null): ExitFigure => ({
  state: 'ok',
  price,
  move,
  percent,
  r,
});
const trade = (over: Partial<ExitTrade> = {}): ExitTrade => ({
  id: 't1',
  symbol: 'AAA',
  direction: 'long',
  entryDate: '2024-03-04',
  exitDate: '2024-03-05',
  afterDate: '2024-03-19',
  countsForR: true,
  best: ok('112', '12', '0.12', '2.4'),
  worst: ok('98', '-2', '-0.02', '-0.4'),
  after: ok('115', '5', '0.0455', '1'),
  splitCheck: false,
  ...over,
});
const block = (percent: string | null, r: string | null, trades = 1) => ({
  percent,
  r,
  trades,
  withR: trades,
  noData: 0,
  notYet: 0,
});
const quality = (trades: ExitTrade[]): ExitQuality => ({
  filter: { from: null, to: null, setupId: null, direction: null },
  trades,
  best: block('0.12', '2.4'),
  worst: block('-0.02', '-0.4'),
  after: block('0.0455', '1'),
  counts: { trades: 1, withData: 1, noData: 1, notYet: 1 },
  provisional: NOTHING,
});

function open(shown: ExitQuality) {
  server({
    'GET /api/statistics': [200, { provisional: NOTHING }],
    'GET /api/setups': [200, { items: [] }],
    'GET /api/statistics/exit-quality': [200, shown],
  });
  render(<StatisticsPage />);
  fireEvent.click(screen.getByTestId('statistics-view-exits'));
}

test('each trade with its best, worst and after-exit figures, and the averages', async () => {
  open(quality([trade()]));
  const row = await screen.findByTestId('exit-row');
  expect(row.dataset.id).toBe('t1');
  expect(within(row).getAllByRole('cell').map((c) => c.textContent)).toEqual([
    'AAA', 'Long', '2024-03-05',
    '112 (+12%, 2.4R)', '98 (-2%, -0.4R)', '115 (+4.55%, 1R)',
  ]); // prettier-ignore
  expect(screen.getByTestId('exit-averages').textContent).toContain('Best while open: +12% (2.4R');
  expect(screen.getByTestId('exit-counts').textContent).toBe(
    '1 trade with prices while open. 1 with prices missing. 1 still waiting for its 10th day.',
  );
});

test('states are words, and a split is asked about', async () => {
  open(
    quality([
      trade({
        countsForR: false,
        best: { state: 'no_data' },
        worst: { state: 'no_data' },
        after: { state: 'not_yet' },
        splitCheck: true,
      }),
    ]),
  );
  const cells = within(await screen.findByTestId('exit-row')).getAllByRole('cell');
  expect(cells.slice(3).map((c) => c.textContent)).toEqual([
    'No data',
    'No data',
    'Not yet (2024-03-19)',
  ]);
  expect(within(cells[0]).getByText('Check: split?')).toBeTruthy();
});

test('a figure without R shows price and percent only', async () => {
  open(quality([trade({ countsForR: false, best: ok('112', '12', '0.12', null) })]));
  const cells = within(await screen.findByTestId('exit-row')).getAllByRole('cell');
  expect(cells[3].textContent).toBe('112 (+12%)');
});

test('no closed trades', async () => {
  open({ ...quality([]), counts: { trades: 0, withData: 0, noData: 0, notYet: 0 } });
  expect((await screen.findByTestId('exit-empty')).textContent).toContain('No closed trades');
});

test('the exit quality table downloads as CSV', async () => {
  const saved = downloads();
  open(quality([trade()]));
  await screen.findByTestId('exit-row');
  fireEvent.click(screen.getByTestId('exit-quality-csv'));
  expect(saved[0].name).toMatch(/^exit-quality-\d{4}-\d{2}-\d{2}\.csv$/);
  const [head, row] = await csvLines(saved[0]);
  expect(head).toBe(
    'Symbol,Direction,Entry,Exit,Best price,Best (%),Best R,Worst price,Worst (%),Worst R,' +
      'After 10 days to,After price,After (%),After R,Note',
  );
  expect(row).toBe('AAA,Long,2024-03-04,2024-03-05,112,12,2.4,98,-2,-0.4,2024-03-19,115,4.55,1,');
});

test('a symbol typed like a formula is saved as text', async () => {
  const saved = downloads();
  open(quality([trade({ symbol: '=CMD' })]));
  await screen.findByTestId('exit-row');
  fireEvent.click(screen.getByTestId('exit-quality-csv'));
  const [, row] = await csvLines(saved[0]);
  expect(row.startsWith("'=CMD,Long,")).toBe(true);
});
