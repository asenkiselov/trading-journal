import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { csvLines, downloads } from '@/test/downloads';
import { server } from '@/test/server';
import { StatisticsPage } from './StatisticsPage';
import { group } from './fixtures';
import type { Breakdowns } from './types';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

// all figures made up
const NOTHING = { provisional: false, reasons: [] };
const FILTER = { from: null, to: null, setupId: null, direction: null };

const answer = (): Breakdowns => ({
  filter: FILTER,
  groups: {
    setup: [
      group({ key: 's1', label: 'Breakout' }),
      group({ key: null, label: 'No setup', trades: 3, small: true }),
    ],
    sector: [group({ key: null, label: 'Unassigned' })],
    direction: [
      group(),
      group({
        key: 'short',
        label: 'Short',
        trades: 0,
        wins: 0,
        losses: 0,
        breakEven: 0,
        winRate: null,
        net: '0.00',
        expectancy: null,
        averageR: { average: null, counted: 0, of: 0 },
        small: true,
      }),
    ],
    weekday: [group({ key: 0, label: 'Monday' })],
    holding: [group({ key: 'same', label: 'Same day' })],
  },
  provisional: NOTHING,
});

function open(replies: Record<string, [number, unknown]>) {
  const api = server({
    'GET /api/statistics': [200, { provisional: NOTHING }],
    'GET /api/setups': [200, { items: [] }],
    ...replies,
  });
  render(<StatisticsPage />);
  fireEvent.click(screen.getByTestId('statistics-view-breakdowns'));
  return api;
}

const cells = (row: HTMLElement) =>
  within(row)
    .getAllByRole('cell')
    .map((c) => c.textContent);

test('one table per breakdown, every group with its figures', async () => {
  open({ 'GET /api/statistics/breakdowns': [200, answer()] });
  const tables = await screen.findAllByTestId('breakdown-table');
  expect(tables.map((t) => within(t).getByRole('heading').textContent)).toEqual([
    'By setup', 'By sector', 'By direction', 'By weekday of entry', 'By holding time',
  ]); // prettier-ignore
  const [long, short] = within(tables[2]).getAllByTestId('breakdown-row');
  expect(cells(long)).toEqual([
    'Long',
    '12',
    '7 / 4',
    '63.64%',
    '120.50',
    '10.04',
    '0.8 (10 of 12)',
  ]);
  expect(cells(short)).toEqual([
    'Shortsmall sample',
    '0',
    '0 / 0',
    'n/a',
    '0.00',
    'n/a',
    'n/a (0 of 0)',
  ]);
  expect(within(tables[0]).getAllByTestId('group-small')).toHaveLength(1);
  expect(screen.getByTestId('breakdown-note').textContent).toContain('under 10 trades');
});

test('the summary filters apply, a backwards range is held back', async () => {
  const api = open({
    'GET /api/statistics/breakdowns': [200, answer()],
    'GET /api/statistics/breakdowns?direction=short': [200, answer()],
  });
  await screen.findAllByTestId('breakdown-table');
  fireEvent.change(screen.getByTestId('statistics-filter-direction'), {
    target: { value: 'short' },
  });
  await waitFor(() =>
    expect(api.calls.some((c) => c.path === '/api/statistics/breakdowns?direction=short')).toBe(
      true,
    ),
  );
  fireEvent.change(screen.getByTestId('statistics-filter-to'), { target: { value: '2024-03-01' } });
  fireEvent.change(screen.getByTestId('statistics-filter-from'), {
    target: { value: '2024-03-09' },
  });
  expect(await screen.findByTestId('statistics-filter-problem')).toBeTruthy();
  expect(api.calls.some((c) => c.path.includes('from=2024-03-09'))).toBe(false);
});

test('each breakdown downloads as its own CSV', async () => {
  const saved = downloads();
  open({ 'GET /api/statistics/breakdowns': [200, answer()] });
  await screen.findAllByTestId('breakdown-row');
  const buttons = screen.getAllByTestId('breakdown-csv');
  expect(buttons.map((b) => b.getAttribute('data-id'))).toEqual([
    'setup',
    'sector',
    'direction',
    'weekday',
    'holding',
  ]);
  fireEvent.click(buttons[3]);
  expect(saved[0].name).toMatch(/^breakdown-weekday-\d{4}-\d{2}-\d{2}\.csv$/);
  const [, row] = await csvLines(saved[0]);
  expect(row.startsWith('Monday,12,7,4,63.64,120.50,')).toBe(true);
});
