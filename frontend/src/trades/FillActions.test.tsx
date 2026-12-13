import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { fill, server, trade, tranche } from '@/test/server';
import { clearDrafts } from './drafts';
import { TradeDetail } from './TradeDetail';

afterEach(() => {
  cleanup();
  clearDrafts();
  vi.unstubAllGlobals();
});

const type = (id: string, text: string) =>
  fireEvent.change(screen.getByTestId(id), { target: { value: text } });
const value = (id: string) => (screen.getByTestId(id) as HTMLInputElement).value;

const typed = fill({ id: 'f2', source: 'manual', side: 'sell' });

function show(replies: Record<string, unknown> = {}, first = trade({ fills: [fill(), typed] })) {
  const api = server({
    'GET /api/trades/t1': [200, first],
    'GET /api/setups': [200, { items: [] }],
    'POST /api/fills/f1/adjustments': [201, {}],
    'POST /api/fills/f2/void': [200, {}],
    ...(replies as Record<string, [number, unknown]>),
  });
  render(<TradeDetail id="t1" />);
  return api;
}

const correct = async () => fireEvent.click((await screen.findAllByTestId('fill-correct'))[0]);

test('a correction sends only what changed, with its reason (TRD-P0-011)', async () => {
  const api = show();
  await correct();
  expect([value('adjust-quantity'), value('adjust-price'), value('adjust-commission')]).toEqual([
    '10',
    '50',
    '1',
  ]);
  expect(value('adjust-time')).toBe('2024-03-04T10:00');
  type('adjust-price', '51');
  type('adjust-reason', 'typed wrong');
  fireEvent.click(screen.getByTestId('adjust-save'));
  await waitFor(() => expect(screen.queryByTestId('adjust-modal')).toBeNull());
  expect(api.sent('POST')[0].body).toEqual({ price: '51', reason: 'typed wrong' });
});

test('a corrected time is sent as an instant', async () => {
  const api = show();
  await correct();
  type('adjust-time', '2024-03-04T11:30');
  type('adjust-reason', 'wrong hour');
  fireEvent.click(screen.getByTestId('adjust-save'));
  await waitFor(() => expect(api.sent('POST')).toHaveLength(1));
  expect(api.sent('POST')[0].body).toEqual({
    executedAt: '2024-03-04T16:30:00.000Z',
    reason: 'wrong hour',
  });
});

test('a correction needs a change and a reason', async () => {
  const api = show();
  await correct();
  fireEvent.click(screen.getByTestId('adjust-save'));
  expect(screen.getByTestId('adjust-error').textContent).toContain('Change');
  type('adjust-price', '51');
  fireEvent.click(screen.getByTestId('adjust-save'));
  expect(screen.getByTestId('adjust-error').textContent).toContain('reason');
  type('adjust-price', 'abc');
  type('adjust-reason', 'x');
  fireEvent.click(screen.getByTestId('adjust-save'));
  expect(screen.getByTestId('adjust-error').textContent).toContain('price');
  expect(api.sent('POST')).toHaveLength(0);
});

test('only a typed execution can be voided, with a reason and a warning', async () => {
  const api = show();
  const buttons = await screen.findAllByTestId('fill-void');
  expect(buttons).toHaveLength(1);
  fireEvent.click(buttons[0]);
  expect(screen.getByTestId('void-modal').textContent).toContain('cannot be undone');
  fireEvent.click(screen.getByTestId('void-save'));
  expect(screen.getByTestId('void-error').textContent).toContain('reason');
  type('void-reason', 'twice');
  fireEvent.click(screen.getByTestId('void-save'));
  await waitFor(() => expect(screen.queryByTestId('void-modal')).toBeNull());
  expect(api.sent('POST')[0]).toMatchObject({
    path: '/api/fills/f2/void',
    body: { reason: 'twice' },
  });
});

test('when a change removes the trade, says so and links to the ticker', async () => {
  show({
    'GET /api/trades/t1': [
      [200, trade({ fills: [typed] })],
      [404, {}],
    ],
  });
  fireEvent.click(await screen.findByTestId('fill-void'));
  type('void-reason', 'twice');
  fireEvent.click(screen.getByTestId('void-save'));
  const gone = await screen.findByTestId('trade-detail-empty');
  expect(gone.textContent).toContain('replaced or removed');
  expect(gone.querySelector('a[href="#/trades?symbol=AAA"]')).toBeTruthy();
});

test('voiding a whole trade keeps it on screen as voided (TRD-P0-013)', async () => {
  const api = show({
    'POST /api/trades/t1/void': [200, trade({ status: 'voided', voidReason: 'not mine' })],
  });
  fireEvent.click(await screen.findByTestId('trade-void'));
  expect(screen.getByTestId('void-modal').textContent).toContain('cannot be undone');
  type('void-reason', 'not mine');
  fireEvent.click(screen.getByTestId('void-save'));
  expect((await screen.findByTestId('trade-voided')).textContent).toContain('not mine');
  expect(api.sent('POST')[0].body).toEqual({ reason: 'not mine' });
  for (const id of ['fill-correct', 'fill-void', 'fill-add', 'trade-void'])
    expect(screen.queryByTestId(id)).toBeNull();
});

test('a refused void says why and changes nothing', async () => {
  show({
    'POST /api/trades/t1/void': [
      409,
      { detail: 'One of its fills also belongs to another trade.' },
    ],
  });
  fireEvent.click(await screen.findByTestId('trade-void'));
  type('void-reason', 'x');
  fireEvent.click(screen.getByTestId('void-save'));
  expect((await screen.findByTestId('void-error')).textContent).toContain('another trade');
  expect(screen.queryByTestId('trade-voided')).toBeNull();
});

test('if the page cannot refresh, no further changes are offered', async () => {
  show({
    'GET /api/trades/t1': [
      [200, trade({ fills: [fill(), typed] })],
      [500, {}],
    ],
  });
  await correct();
  type('adjust-price', '51');
  type('adjust-reason', 'x');
  fireEvent.click(screen.getByTestId('adjust-save'));
  await screen.findByTestId('trade-detail-error');
  for (const id of ['fill-correct', 'fill-void', 'fill-add', 'trade-void'])
    expect((screen.getAllByTestId(id)[0] as HTMLButtonElement).disabled).toBe(true);
});

test('the void pop-up names the execution (TRD-P0-012)', async () => {
  show();
  fireEvent.click(await screen.findByTestId('fill-void'));
  expect(screen.getByTestId('void-modal').textContent).toContain(
    'sell of 10 AAA at 50, 2024-03-04 10:00 ET',
  );
});

test('prices and commissions get thousands separators', async () => {
  show({}, trade({ avgEntry: '1234.5', fills: [fill({ price: '1234.5', commission: '1000' })] }));
  const row = (await screen.findByTestId('fill-row')).textContent!;
  expect(row).toContain('1,234.5');
  expect(row).toContain('1,000');
  expect(screen.getByTestId('trade-detail-summary').textContent).toContain('Average entry1,234.5');
});

test('a stale page offers no way to keep a disagreeing value', async () => {
  show({
    'GET /api/trades/t1': [
      [200, trade({ fills: [typed], conflict: { notes: ['a', 'b'] } })],
      [500, {}],
    ],
  });
  fireEvent.click(await screen.findByTestId('fill-void'));
  type('void-reason', 'x');
  fireEvent.click(screen.getByTestId('void-save'));
  await screen.findByTestId('trade-detail-error');
  expect((screen.getByTestId('complete-keep-notes') as HTMLButtonElement).disabled).toBe(true);
});

test('entry averages and stops get thousands separators too', async () => {
  show(
    {},
    trade({
      tranches: [tranche({ avgEntry: '1500.5', originalStop: '1400', currentStop: '1450' })],
    }),
  );
  const card = (await screen.findByTestId('tranche-card')).textContent!;
  for (const shown of ['1,500.5', '1,400', '1,450']) expect(card).toContain(shown);
});
