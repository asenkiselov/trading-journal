import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { server } from '@/test/server';
import { WatchlistPage } from './WatchlistPage';
import type { WatchEntry } from './types';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const entry = (over: Partial<WatchEntry> = {}): WatchEntry => ({
  id: 'w1',
  symbol: 'AAA',
  direction: 'long',
  status: 'WATCH',
  pivot: '12.5',
  alertPrice: null,
  note: '<img src=x>',
  entryDate: '2026-12-01',
  updatedAt: '2026-12-01T15:00:00+00:00',
  ...over,
});

test('lists the entries, with notes as plain text', async () => {
  server({
    'GET /api/watchlist': [200, [entry(), entry({ id: 'w2', symbol: 'BBB', status: 'NO' })]],
  });
  render(<WatchlistPage />);
  const rows = await screen.findAllByTestId('watchlist-list-row');
  expect(rows.map((r) => r.getAttribute('data-id'))).toEqual(['w1', 'w2']);
  expect(rows[0].textContent).toContain('12.5');
  expect(rows[0].textContent).toContain('<img src=x>');
  expect(rows[1].textContent).toContain('NO');
});

test('says when the list is empty', async () => {
  server({ 'GET /api/watchlist': [200, []] });
  render(<WatchlistPage />);
  expect(await screen.findByTestId('watchlist-empty')).toBeTruthy();
});

test('adds an entry and shows a refusal', async () => {
  const calls = server({
    'GET /api/watchlist': [200, []],
    'POST /api/watchlist': [
      [422, { detail: [] }],
      [201, entry()],
    ],
  });
  render(<WatchlistPage />);
  fireEvent.click(await screen.findByTestId('watchlist-add'));
  const modal = screen.getByTestId('watch-modal');
  fireEvent.change(within(modal).getByTestId('watch-symbol'), { target: { value: 'aaa' } });
  fireEvent.change(within(modal).getByTestId('watch-pivot'), { target: { value: '12.5' } });
  fireEvent.click(within(modal).getByTestId('watch-save'));
  expect((await within(modal).findByTestId('watchlist-error')).textContent).toContain(
    'Check the values',
  );
  fireEvent.click(within(modal).getByTestId('watch-save'));
  await waitFor(() => expect(screen.queryByTestId('watch-modal')).toBeNull());
  expect(calls.sent('POST')[1].body).toMatchObject({
    symbol: 'aaa',
    direction: 'long',
    status: 'WATCH',
    pivot: '12.5',
    alertPrice: null,
  });
});

test('changes the status of an entry', async () => {
  const calls = server({
    'GET /api/watchlist': [200, [entry()]],
    'PATCH /api/watchlist/w1': [200, entry({ status: 'NOT YET' })],
  });
  render(<WatchlistPage />);
  const row = (await screen.findAllByTestId('watchlist-list-row'))[0];
  fireEvent.change(within(row).getByTestId('watchlist-status'), { target: { value: 'NOT YET' } });
  await waitFor(() => expect(calls.sent('PATCH')[0].body).toEqual({ status: 'NOT YET' }));
});

test('shows the history of an entry', async () => {
  server({
    'GET /api/watchlist': [200, [entry()]],
    'GET /api/watchlist/w1/history': [
      200,
      [
        {
          old: { status: 'WATCH' },
          new: { status: 'NOT YET' },
          author: 'ann',
          at: '2026-12-02T15:00:00+00:00',
        },
        { old: null, new: { status: 'WATCH' }, author: 'ann', at: '2026-12-01T15:00:00+00:00' },
      ],
    ],
  });
  render(<WatchlistPage />);
  const row = (await screen.findAllByTestId('watchlist-list-row'))[0];
  fireEvent.click(within(row).getByTestId('watchlist-history'));
  const changes = await screen.findAllByTestId('watchlist-change');
  expect(changes[0].textContent).toContain('status: WATCH → NOT YET');
  expect(changes[1].textContent).toContain('Added');
});

test('the watchlist is a table on a sheet, its row actions outlined', async () => {
  server({ 'GET /api/watchlist': [200, [entry()]] });
  render(<WatchlistPage />);
  const row = await screen.findByTestId('watchlist-list-row');
  expect(screen.getByRole('region', { name: 'Watched tickers' })).toBeTruthy();
  for (const button of within(row).getAllByRole('button'))
    expect(button.className).toContain('border');
});
