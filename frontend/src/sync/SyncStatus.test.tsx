import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { listed, server, status, trade } from '@/test/server';
import { TradeList } from '@/trades/TradeList';
import { SyncStatus } from './SyncStatus';

beforeEach(() => {
  location.hash = '';
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const ok = (over = {}) => [200, status(over)] as [number, unknown];
const troubled = status({
  lastError: 'IBKR refused the request: 1012 Token has expired. <img src=x>',
  warnings: {
    positions: [{ account: 'A1', symbol: 'AAA', app: '10', broker: '8', date: '2024-03-04' }],
    unassignedFees: [{ account: 'A1', symbol: 'CCC', date: '2024-03-04', amount: '1.50' }],
    possibleDuplicates: [
      {
        manualFillId: 'f2',
        syncedFillIds: ['f1'],
        symbol: 'DDD',
        side: 'buy',
        quantity: '10',
        price: '5',
        executedAt: '2024-03-04T15:00:00+00:00',
      },
    ],
    hiddenTrades: [
      {
        symbol: 'EEE',
        account: 'A1',
        notes: 'keep me',
        setup: 'Breakout',
        stops: ['45'],
        lesson: 'wait',
        exitReason: 'sell rule',
        mistakeTags: ['oversized'],
        screenshots: 1,
      },
    ],
    skipped: ['FFF 2024-03-04: not stored'],
    token: { daysLeft: 9 },
  },
});

test('shows the last sync: time, period and counts (SYNC-P0-011)', async () => {
  server({ 'GET /api/sync/status': ok() });
  render(<SyncStatus />);
  const summary = (await screen.findByTestId('sync-summary')).textContent!;
  expect(summary).toContain('2024-03-05 03:00 ET');
  expect(summary).toContain('2024-03-01 to 2024-03-04');
  expect(summary).toContain('2 new executions');
  expect(screen.getByTestId('sync-clear')).toBeTruthy();
});

test('each kind of warning has its own section (SYNC-P0-008, 010, 012)', async () => {
  server({ 'GET /api/sync/status': [200, troubled] });
  render(<SyncStatus />);
  const text = async (id: string) => (await screen.findByTestId(id)).textContent!;
  expect(await text('sync-positions')).toMatch(/AAA.*app 10.*IBKR 8/);
  expect(await text('sync-fees')).toContain('1.50');
  expect(await text('sync-duplicates')).toContain('Buy 10 at 5');
  expect(await text('sync-hidden')).toMatch(/EEE.*Breakout.*45.*keep me/);
  expect(await text('sync-skipped')).toContain('not stored');
  expect(await text('sync-token')).toContain('9 days');
  expect(await text('sync-last-error')).toContain('1012');
  expect(screen.queryByTestId('sync-clear')).toBeNull();
  expect(document.querySelector('img')).toBeNull();
});

test('a typed duplicate can be voided from here', async () => {
  const api = server({
    'GET /api/sync/status': [[200, troubled], ok()],
    'POST /api/fills/f2/void': [200, {}],
  });
  render(<SyncStatus />);
  fireEvent.click(await screen.findByTestId('sync-duplicate-void'));
  fireEvent.change(screen.getByTestId('void-reason'), { target: { value: 'twice' } });
  fireEvent.click(screen.getByTestId('void-save'));
  await waitFor(() => expect(screen.queryByTestId('sync-duplicates')).toBeNull());
  expect(api.sent('POST')[0].body).toEqual({ reason: 'twice' });
});

test('"Sync now" waits for a sync that started after the press (SYNC-P0-004)', async () => {
  vi.useFakeTimers();
  // one already running when pressed finishes first: not the answer
  const earlier = status({
    lastStarted: '2024-03-06T07:59:00+00:00',
    lastFinished: '2024-03-06T08:00:00+00:00',
  });
  const after = status({
    lastStarted: '2024-03-06T08:00:00+00:00',
    lastFinished: '2024-03-06T08:00:30+00:00',
    counts: { newFills: 7 },
  });
  const api = server({
    'GET /api/sync/status': [ok(), [200, earlier], [200, after]],
    'POST /api/sync': [202, { requested: true, at: '2024-03-06T07:59:30+00:00' }],
  });
  render(<SyncStatus />);
  await act(() => vi.advanceTimersByTimeAsync(0));
  fireEvent.click(screen.getByTestId('sync-now'));
  await act(() => vi.advanceTimersByTimeAsync(4000));
  expect(screen.getByTestId('sync-progress').textContent).toContain('Syncing');
  await act(() => vi.advanceTimersByTimeAsync(3000));
  expect(screen.getByTestId('sync-progress').textContent).toContain('finished');
  expect(screen.getByTestId('sync-summary').textContent).toContain('7 new executions');
  expect(api.sent('POST')).toHaveLength(1);
});

test('gives up after two minutes, and stops when the screen is left', async () => {
  vi.useFakeTimers();
  const api = server({
    'GET /api/sync/status': ok(),
    'POST /api/sync': [202, { requested: true, at: '2024-03-06T07:59:30+00:00' }],
  });
  const view = render(<SyncStatus />);
  await act(() => vi.advanceTimersByTimeAsync(0));
  fireEvent.click(screen.getByTestId('sync-now'));
  await act(() => vi.advanceTimersByTimeAsync(125_000));
  expect(screen.getByTestId('sync-progress').textContent).toContain('may still be running');
  const asked = api.calls.length;
  await act(() => vi.advanceTimersByTimeAsync(30_000));
  expect(api.calls.length).toBe(asked);

  fireEvent.click(screen.getByTestId('sync-now'));
  await act(() => vi.advanceTimersByTimeAsync(0));
  view.unmount();
  const left = api.calls.length;
  await act(() => vi.advanceTimersByTimeAsync(30_000));
  expect(api.calls.length).toBe(left);
});

test('without a connection says how to set one up, never asking for the token', async () => {
  server({ 'GET /api/sync/status': ok({ connected: false, lastSuccess: null, counts: null }) });
  render(<SyncStatus />);
  expect((await screen.findByTestId('sync-empty')).textContent).toContain('scripts/sync.sh');
  expect(screen.queryByTestId('sync-now')).toBeNull();
  expect(document.querySelector('input')).toBeNull();
});

test('the trade list says when something needs a look', async () => {
  server({
    'GET /api/trades': listed([trade()]),
    'GET /api/setups': [200, { items: [] }],
    'GET /api/sync/status': [200, troubled],
  });
  render(<TradeList filters={{}} />);
  const notice = await screen.findByTestId('trade-sync-notice');
  expect(notice.querySelector('a')!.getAttribute('href')).toBe('#/sync');
  expect(await screen.findByTestId('sync-now')).toBeTruthy();
});

test('after a void that cannot be refreshed, voiding is blocked', async () => {
  server({
    'GET /api/sync/status': [
      [200, troubled],
      [500, {}],
    ],
    'POST /api/fills/f2/void': [200, {}],
  });
  render(<SyncStatus />);
  fireEvent.click(await screen.findByTestId('sync-duplicate-void'));
  expect(screen.getByTestId('void-modal').textContent).toContain('buy of 10 DDD at 5');
  fireEvent.change(screen.getByTestId('void-reason'), { target: { value: 'twice' } });
  fireEvent.click(screen.getByTestId('void-save'));
  await screen.findByTestId('sync-error');
  expect((screen.getByTestId('sync-duplicate-void') as HTMLButtonElement).disabled).toBe(true);
});

test('a stock split is a side task, so its button is outlined', async () => {
  server({ 'GET /api/sync/status': ok() });
  render(<SyncStatus />);
  expect((await screen.findByTestId('sync-split')).className).toContain('border');
});
