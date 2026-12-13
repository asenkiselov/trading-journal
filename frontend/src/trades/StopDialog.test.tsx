import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { server, trade, tranche } from '@/test/server';
import { clearDrafts } from './drafts';
import { TradeDetail } from './TradeDetail';

afterEach(() => {
  cleanup();
  clearDrafts();
  vi.unstubAllGlobals();
});

const stopped = tranche({
  originalStop: '45',
  currentStop: '47',
  stopConfirmed: true,
  openQuantity: '10',
  stops: [
    {
      id: 'e1',
      kind: 'original',
      price: '45',
      effectiveAt: '2024-03-04T16:00:00+00:00',
      author: 'ann',
      confirmed: true,
      estimated: false,
      reason: null,
    },
    {
      id: 'e2',
      kind: 'move',
      price: '47',
      effectiveAt: '2024-03-05T16:00:00+00:00',
      author: 'ann',
      confirmed: true,
      estimated: false,
      reason: null,
    },
  ],
});

function show(value = trade(), extra: Record<string, [number, unknown]> = {}) {
  const api = server({
    'GET /api/trades/t1': [200, value],
    'GET /api/setups': [200, { items: [] }],
    'POST /api/tranches/tr1/stops': [201, {}],
    'POST /api/tranches/tr1/stop-corrections': [201, {}],
    ...extra,
  });
  render(<TradeDetail id="t1" />);
  return api;
}

const type = (id: string, text: string) =>
  fireEvent.change(screen.getByTestId(id), { target: { value: text } });
const save = () => fireEvent.click(screen.getByTestId('stop-save'));
const button = (id: string) => screen.getByTestId(id) as HTMLButtonElement;

test('records the first stop, at a typed US Eastern time', async () => {
  const api = show();
  fireEvent.click(await screen.findByTestId('tranche-stop-set'));
  expect(screen.getByTestId('stop-modal').textContent).toContain('US Eastern');
  type('stop-price', '45.50');
  type('stop-time', '2024-03-04T10:00');
  save();
  await waitFor(() => expect(screen.queryByTestId('stop-modal')).toBeNull());
  expect(api.sent('POST')[0].body).toEqual({ price: '45.50', at: '2024-03-04T15:00:00.000Z' });
});

test('lists the history, and offers a move and a separate correction', async () => {
  const api = show(trade({ tranches: [stopped] }));
  const history = (await screen.findByTestId('stop-history')).textContent!;
  expect(history).toContain('Original');
  expect(history).toContain('2024-03-05 11:00 ET');
  expect(screen.queryByTestId('tranche-stop-set')).toBeNull();
  expect(screen.getByTestId('tranche-stop-move')).toBeTruthy();
  fireEvent.click(screen.getByTestId('tranche-stop-correct'));
  type('correction-price', '44');
  fireEvent.click(screen.getByTestId('correction-save'));
  expect((await screen.findByTestId('correction-error')).textContent).toContain('reason');
  expect(api.sent('POST')).toHaveLength(0);
  type('correction-reason', 'typed wrong');
  fireEvent.click(screen.getByTestId('correction-save'));
  await waitFor(() => expect(api.sent('POST')).toHaveLength(1));
  expect(api.sent('POST')[0]).toMatchObject({
    path: '/api/tranches/tr1/stop-corrections',
    body: { price: '44', reason: 'typed wrong' },
  });
});

test('a refused stop shows the reason and keeps the price', async () => {
  show(trade(), {
    'POST /api/tranches/tr1/stops': [422, { detail: 'The stop must be below the entry price.' }],
  });
  fireEvent.click(await screen.findByTestId('tranche-stop-set'));
  type('stop-price', '55');
  save();
  expect((await screen.findByTestId('stop-error')).textContent).toContain('must be below');
  expect((screen.getByTestId('stop-price') as HTMLInputElement).value).toBe('55');
});

test('something that is not a price is refused before sending', async () => {
  const api = show();
  fireEvent.click(await screen.findByTestId('tranche-stop-set'));
  for (const bad of ['', 'abc', '-1', '0', '1,5']) {
    type('stop-price', bad);
    save();
    expect(screen.getByTestId('stop-error').textContent).toContain('price');
  }
  expect(api.sent('POST')).toHaveLength(0);
});

test('a double click records one stop', async () => {
  const api = show();
  fireEvent.click(await screen.findByTestId('tranche-stop-set'));
  type('stop-price', '45');
  save();
  save();
  await waitFor(() => expect(screen.queryByTestId('stop-modal')).toBeNull());
  expect(api.sent('POST')).toHaveLength(1);
});

test('one stop for all open entries, reporting any that failed', async () => {
  const api = show(
    trade({
      status: 'open',
      tranches: [stopped, tranche({ id: 'tr2', key: 'o2', openQuantity: '5' })],
    }),
    { 'POST /api/tranches/tr2/stops': [422, { detail: 'The stop must be below.' }] },
  );
  fireEvent.click(await screen.findByTestId('trade-stop-all'));
  type('stop-price', '48');
  save();
  expect((await screen.findByTestId('stop-error')).textContent).toContain('Add 1');
  expect(api.sent('POST').map((c) => c.path)).toEqual([
    '/api/tranches/tr1/stops',
    '/api/tranches/tr2/stops',
  ]);
});

test('trying again does not record the saved entries twice', async () => {
  const api = show(
    trade({
      status: 'open',
      tranches: [stopped, tranche({ id: 'tr2', key: 'o2', openQuantity: '5' })],
    }),
    { 'POST /api/tranches/tr2/stops': [422, { detail: 'The stop must be below.' }] },
  );
  fireEvent.click(await screen.findByTestId('trade-stop-all'));
  type('stop-price', '48');
  save();
  await screen.findByTestId('stop-error');
  await waitFor(() =>
    expect((screen.getByTestId('stop-save') as HTMLButtonElement).disabled).toBe(false),
  );
  save();
  await waitFor(() => expect(api.sent('POST')).toHaveLength(3));
  expect(api.sent('POST')[2].path).toBe('/api/tranches/tr2/stops');
});

test('a voided trade offers no stop changes', async () => {
  show(trade({ status: 'voided', voidReason: 'entered twice' }));
  expect((await screen.findByTestId('trade-voided')).textContent).toContain('entered twice');
  expect(screen.queryByTestId('tranche-stop-set')).toBeNull();
});

test('a half-typed time is refused, never taken to mean now', async () => {
  const api = show();
  fireEvent.click(await screen.findByTestId('tranche-stop-set'));
  type('stop-price', '45');
  Object.defineProperty(screen.getByTestId('stop-time'), 'validity', {
    value: { badInput: true },
  });
  save();
  expect(screen.getByTestId('stop-error').textContent).toContain('time');
  expect(api.sent('POST')).toHaveLength(0);
});

test('after a partial failure the saved entries are named and never sent again', async () => {
  const api = show(
    trade({
      status: 'open',
      tranches: [stopped, tranche({ id: 'tr2', key: 'o2', openQuantity: '5' })],
    }),
    { 'POST /api/tranches/tr2/stops': [422, { detail: 'The stop must be below.' }] },
  );
  fireEvent.click(await screen.findByTestId('trade-stop-all'));
  type('stop-price', '48');
  save();
  expect((await screen.findByTestId('stop-error')).textContent).toContain('Saved for Entry');
  await waitFor(() => expect(button('stop-save').disabled).toBe(false));
  type('stop-price', '46');
  save();
  await waitFor(() => expect(api.sent('POST')).toHaveLength(3));
  expect(api.sent('POST')[2].path).toBe('/api/tranches/tr2/stops');
});

test('the dialog cannot be dismissed while a stop is being saved', async () => {
  show();
  fireEvent.click(await screen.findByTestId('tranche-stop-set'));
  vi.stubGlobal('fetch', () => new Promise<Response>(() => {}));
  type('stop-price', '45');
  save();
  fireEvent.click(screen.getByTestId('stop-cancel'));
  fireEvent.keyDown(screen.getByTestId('stop-modal'), { key: 'Escape' });
  expect(screen.getByTestId('stop-modal')).toBeTruthy();
});

test('the dialog stays until the saved stop is on screen', async () => {
  const api = show(trade(), {
    'GET /api/trades/t1': [200, trade()],
  });
  fireEvent.click(await screen.findByTestId('tranche-stop-set'));
  let finish = () => {};
  const real = globalThis.fetch;
  vi.stubGlobal('fetch', (path: string, init?: RequestInit) =>
    path === '/api/trades/t1'
      ? new Promise<Response>((resolve) => {
          finish = () => resolve(new Response(JSON.stringify(trade({ tranches: [stopped] }))));
        })
      : real(path, init),
  );
  type('stop-price', '45');
  save();
  await waitFor(() => expect(api.sent('POST')).toHaveLength(1));
  await new Promise((r) => setTimeout(r, 0));
  expect(screen.getByTestId('stop-modal')).toBeTruthy();
  finish();
  await waitFor(() => expect(screen.queryByTestId('stop-modal')).toBeNull());
  expect(screen.getByTestId('tranche-stop-move')).toBeTruthy();
});

test('if the page cannot refresh after a save, stops cannot be entered again', async () => {
  show(trade(), {
    'GET /api/trades/t1': [
      [200, trade()],
      [500, {}],
    ] as never,
  });
  fireEvent.click(await screen.findByTestId('tranche-stop-set'));
  type('stop-price', '45');
  save();
  await waitFor(() => expect(screen.queryByTestId('stop-modal')).toBeNull());
  expect(screen.getByTestId('trade-detail-error').textContent).toContain('Reload');
  expect(button('tranche-stop-set').disabled).toBe(true);
});
