import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { downloads } from '@/test/downloads';
import { server } from '@/test/server';
import { StatisticsPage } from './StatisticsPage';
import type { MonthRow, Monthly, Weekly } from './types';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

// all figures made up
const A1 = { broker: 'test', account: 'A1' };
const B2 = { broker: 'test', account: 'B2' };
const NOTHING = { provisional: false, reasons: [] };
const FILTER = { setupId: null, direction: null, broker: null, account: null };

const weekly = (over: Partial<Weekly> = {}): Weekly => ({
  filter: FILTER,
  accounts: [A1],
  weeks: [
    { week: '2024-03-11', trades: 0, wins: 0, losses: 0, breakEven: 0, net: '0.00', winRate: null },
    {
      week: '2024-03-04',
      trades: 3,
      wins: 2,
      losses: 1,
      breakEven: 0,
      net: '30.00',
      winRate: '0.6667',
    },
  ],
  provisional: NOTHING,
  ...over,
});

const month = (over: Partial<MonthRow> = {}): MonthRow => ({
  month: '2024-03',
  trades: 4,
  wins: 2,
  losses: 1,
  breakEven: 1,
  net: '30.00',
  winRate: '0.6667',
  averageR: { average: '0.75', counted: 3, of: 4 },
  balance: {
    start: '10000.00',
    end: '11100.40',
    endDate: '2024-03-29',
    tradeNet: '30.00',
    deposits: '1000.00',
    withdrawals: '-200.00',
    other: '270.40',
    notYetValued: null,
  },
  ...over,
});

const monthly = (over: Partial<Monthly> = {}): Monthly => ({
  filter: FILTER,
  balancesFor: A1,
  accounts: [A1],
  months: [month()],
  provisional: NOTHING,
  ...over,
});

const base: Record<string, [number, unknown]> = {
  'GET /api/statistics': [200, { provisional: NOTHING }],
  'GET /api/setups': [200, { items: [] }],
};

const cells = (row: HTMLElement) =>
  within(row)
    .getAllByRole('cell')
    .map((c) => c.textContent);

test('the weekly view lists every week with its figures', async () => {
  server({ ...base, 'GET /api/statistics/weekly': [200, weekly()] });
  render(<StatisticsPage />);
  fireEvent.click(screen.getByTestId('statistics-view-weekly'));
  const rows = await screen.findAllByTestId('period-row');
  expect(rows).toHaveLength(2);
  expect(cells(rows[1])).toEqual(['2024-03-04', '3', '2', '1', '0', '30.00', '66.67%']);
  expect(cells(rows[0])).toEqual(['2024-03-11', '0', '0', '0', '0', '0.00', 'n/a']);
  expect(screen.getByTestId('statistics-view-weekly').getAttribute('aria-pressed')).toBe('true');
  // one account: nothing to pick
  expect(screen.queryByTestId('statistics-account-pick')).toBeNull();
});

test('the monthly view adds R and balances that add up', async () => {
  server({ ...base, 'GET /api/statistics/monthly': [200, monthly()] });
  render(<StatisticsPage />);
  fireEvent.click(screen.getByTestId('statistics-view-monthly'));
  const [row] = await screen.findAllByTestId('period-row');
  expect(cells(row)).toEqual([
    '2024-03', '4', '2', '1', '1', '30.00', '66.67%', '0.75 (3 of 4)',
    '10,000.00', '1,000.00', '200.00', '30.00', '270.40', '11,100.40',
  ]); // prettier-ignore
  expect(screen.getByTestId('period-balances-note').textContent).toContain('test A1');
  expect(screen.getByTestId('period-balances-note').textContent).toContain('open trades');
  expect(screen.queryByTestId('period-not-yet-valued')).toBeNull();
});

test("money that moved after the broker's latest value is named", async () => {
  const waiting = month({
    balance: { ...month().balance!, endDate: '2024-03-19', notYetValued: '260.00' },
  });
  server({ ...base, 'GET /api/statistics/monthly': [200, monthly({ months: [waiting] })] });
  render(<StatisticsPage />);
  fireEvent.click(screen.getByTestId('statistics-view-monthly'));
  expect((await screen.findByTestId('period-not-yet-valued')).textContent).toBe(
    "2024-03: 260.00 moved after the broker's latest value, on 2024-03-19; it counts once the broker reports again.",
  );
});

test('with several accounts, balances wait for one to be picked', async () => {
  const api = server({
    ...base,
    'GET /api/statistics/monthly': [
      200,
      monthly({ balancesFor: null, accounts: [A1, B2], months: [month({ balance: null })] }),
    ],
    'GET /api/statistics/monthly?broker=test&account=B2': [
      200,
      monthly({ balancesFor: B2, accounts: [A1, B2] }),
    ],
  });
  render(<StatisticsPage />);
  fireEvent.click(screen.getByTestId('statistics-view-monthly'));
  const [row] = await screen.findAllByTestId('period-row');
  expect(cells(row)).toHaveLength(8);
  expect(screen.getByTestId('period-balances-note').textContent).toContain('Pick an account');
  fireEvent.change(screen.getByTestId('statistics-account-pick'), { target: { value: '1' } });
  await waitFor(() =>
    expect(api.calls.some((c) => c.path === '/api/statistics/monthly?broker=test&account=B2')).toBe(
      true,
    ),
  );
  await waitFor(() => expect(cells(screen.getAllByTestId('period-row')[0])).toHaveLength(14));
});

test('filters and the provisional banner apply to the period views', async () => {
  const api = server({
    ...base,
    'GET /api/statistics/weekly': [
      200,
      weekly({ provisional: { provisional: true, reasons: ['2 broker lines were skipped.'] } }),
    ],
    'GET /api/statistics/weekly?direction=short': [200, weekly()],
  });
  render(<StatisticsPage />);
  fireEvent.click(screen.getByTestId('statistics-view-weekly'));
  expect((await screen.findByTestId('statistics-provisional')).textContent).toContain(
    '2 broker lines were skipped.',
  );
  // dates belong to the summary only; periods are every week
  expect(screen.queryByTestId('statistics-filter-from')).toBeNull();
  fireEvent.change(screen.getByTestId('statistics-filter-direction'), {
    target: { value: 'short' },
  });
  await waitFor(() =>
    expect(api.calls.some((c) => c.path === '/api/statistics/weekly?direction=short')).toBe(true),
  );
});

test('a long history shows the latest weeks first, and all on request', async () => {
  const many = Array.from({ length: 30 }, (_, i) => ({
    ...weekly().weeks[0],
    week: `2024-W${String(30 - i).padStart(2, '0')}`,
  }));
  server({ ...base, 'GET /api/statistics/weekly': [200, weekly({ weeks: many })] });
  render(<StatisticsPage />);
  fireEvent.click(screen.getByTestId('statistics-view-weekly'));
  expect(await screen.findAllByTestId('period-row')).toHaveLength(26);
  expect(screen.getAllByTestId('period-row')[0].textContent).toContain('2024-W30');
  fireEvent.click(screen.getByTestId('period-show-all'));
  expect(screen.getAllByTestId('period-row')).toHaveLength(30);
  expect(screen.queryByTestId('period-show-all')).toBeNull();
});

test('the weekly table downloads as CSV with the figures shown', async () => {
  server({ ...base, 'GET /api/statistics/weekly': [200, weekly()] });
  const saved = downloads();
  render(<StatisticsPage />);
  fireEvent.click(screen.getByTestId('statistics-view-weekly'));
  await screen.findAllByTestId('period-row');
  fireEvent.click(screen.getByTestId('statistics-weekly-csv'));
  expect(saved).toHaveLength(1);
  expect(saved[0].name).toMatch(/^weekly-\d{4}-\d{2}-\d{2}\.csv$/);
  const text = (await saved[0].text).replace('﻿', '');
  expect(text.split('\r\n').slice(0, 3)).toEqual([
    'Week of,Trades,Wins,Losses,Break-even,Net P&L,Win rate (%)',
    '2024-03-11,0,0,0,0,0.00,',
    '2024-03-04,3,2,1,0,30.00,66.67',
  ]);
});

test('the monthly table downloads with its balances', async () => {
  server({ ...base, 'GET /api/statistics/monthly': [200, monthly()] });
  const saved = downloads();
  render(<StatisticsPage />);
  fireEvent.click(screen.getByTestId('statistics-view-monthly'));
  await screen.findAllByTestId('period-row');
  fireEvent.click(screen.getByTestId('statistics-monthly-csv'));
  expect(saved[0].name).toMatch(/^monthly-\d{4}-\d{2}-\d{2}\.csv$/);
  const [, row] = (await saved[0].text).replace('﻿', '').split('\r\n');
  expect(row).toBe(
    '2024-03,4,2,1,1,30.00,66.67,0.75,3,4,10000.00,1000.00,200.00,30.00,270.40,11100.40',
  );
});

test('every week is saved, also those not shown yet, and the link lives through the click', async () => {
  const many = Array.from({ length: 30 }, (_, i) => ({
    week: `2024-0${1 + Math.floor(i / 5)}-${String(10 + (i % 5)).padStart(2, '0')}`,
    trades: 1, wins: 1, losses: 0, breakEven: 0, net: '1.00', winRate: '1',
  })); // prettier-ignore
  server({ ...base, 'GET /api/statistics/weekly': [200, weekly({ weeks: many })] });
  const saved = downloads();
  render(<StatisticsPage />);
  fireEvent.click(screen.getByTestId('statistics-view-weekly'));
  expect(await screen.findAllByTestId('period-row')).toHaveLength(26);
  fireEvent.click(screen.getByTestId('statistics-weekly-csv'));
  const text = (await saved[0].text).replace('\uFEFF', '');
  expect(text.split('\r\n').filter(Boolean)).toHaveLength(31);
  expect(saved[0].revokedAtClick).toBe(false);
  expect(saved[0].inPage).toBe(true);
  // freed a moment later
  expect(saved.revoked()).toBe(false);
  await waitFor(() => expect(saved.revoked()).toBe(true), { timeout: 2000 });
});
