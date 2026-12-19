import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { server } from '@/test/server';
import { SyncHistory } from './SyncHistory';
import type { SyncRunRow } from './types';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const run = (over: Partial<SyncRunRow> = {}): SyncRunRow => ({
  id: 'r1',
  startedAt: '2024-03-04T15:00:00+00:00',
  finishedAt: '2024-03-04T15:01:00+00:00',
  source: 'service',
  status: 'ok',
  periodFrom: '2024-03-01',
  periodTo: '2024-03-04',
  counts: { newFills: 2, cashItems: 0 },
  skipped: [],
  error: null,
  ...over,
});

test('every sync, newest first, with how, result, period, counts and errors (SYNC-P1-002)', async () => {
  server({
    'GET /api/sync/runs?page=1': [
      200,
      {
        items: [
          run({
            id: 'r2',
            source: 'file',
            status: 'failed',
            counts: null,
            error: 'The report holds no statements.',
          }),
          run({ skipped: ['A made-up line'] }),
        ],
        next: null,
      },
    ],
  });
  render(<SyncHistory />);
  const rows = await screen.findAllByTestId('sync-history-row');
  expect(rows.map((r) => r.getAttribute('data-id'))).toEqual(['r2', 'r1']);
  expect(rows[0].textContent).toContain('Downloaded file');
  expect(rows[0].textContent).toContain('Failed');
  expect(rows[0].textContent).toContain('The report holds no statements.');
  expect(rows[1].textContent).toContain('IBKR');
  expect(rows[1].textContent).toContain('2024-03-01 to 2024-03-04');
  expect(rows[1].textContent).toContain('2 new executions');
  expect(rows[1].textContent).not.toContain('cash items');
  expect(within(rows[1]).getByText('A made-up line')).toBeTruthy();
  expect(screen.queryByTestId('sync-history-more')).toBeNull();
});

test('more than one page', async () => {
  server({
    'GET /api/sync/runs?page=1': [200, { items: [run()], next: 2 }],
    'GET /api/sync/runs?page=2': [200, { items: [run({ id: 'r0' })], next: null }],
  });
  render(<SyncHistory />);
  await screen.findByTestId('sync-history-row');
  fireEvent.click(screen.getByTestId('sync-history-more'));
  const rows = await screen.findAllByTestId('sync-history-row');
  expect(rows.map((r) => r.getAttribute('data-id'))).toEqual(['r0']);
  expect(screen.getByTestId('sync-history-newer')).toBeTruthy();
});

test('no syncs yet', async () => {
  server({ 'GET /api/sync/runs?page=1': [200, { items: [], next: null }] });
  render(<SyncHistory />);
  expect((await screen.findByTestId('sync-history-empty')).textContent).toBe('No syncs yet.');
});

test('the history is a table on a sheet', async () => {
  server({ 'GET /api/sync/runs?page=1': [200, { items: [run()], next: null }] });
  render(<SyncHistory />);
  await screen.findByTestId('sync-history-row');
  expect(screen.getByRole('region', { name: 'Sync history table' }).className).toContain('bg-card');
});
