import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { fill, listed, server, trade } from '@/test/server';
import { clearDrafts } from './drafts';
import { TradeDetail } from './TradeDetail';
import { TradeList } from './TradeList';

beforeEach(() => {
  location.hash = '';
});
afterEach(() => {
  cleanup();
  clearDrafts();
  vi.unstubAllGlobals();
});

const type = (id: string, text: string) =>
  fireEvent.change(screen.getByTestId(id), { target: { value: text } });
const value = (id: string) => (screen.getByTestId(id) as HTMLInputElement).value;
const button = (id: string) => screen.getByTestId(id) as HTMLButtonElement;
const save = () => fireEvent.click(screen.getByTestId('fill-save'));
const added: [number, unknown] = [201, { id: 'f9', tradeId: 't9' }];

/** The list page with the dialog open and the account list loaded. */
async function open(replies: Record<string, unknown> = {}, items: unknown[] = [trade()]) {
  const api = server({
    'GET /api/trades': listed(items),
    'GET /api/trades?status=voided': listed(),
    'GET /api/setups': [200, { items: [] }],
    'POST /api/fills': added,
    ...(replies as Record<string, [number, unknown]>),
  });
  render(<TradeList filters={{}} />);
  fireEvent.click(await screen.findByTestId('fill-add'));
  await waitFor(() => expect(button('fill-save').disabled).toBe(false));
  return api;
}

function complete() {
  type('fill-symbol', 'bbb');
  type('fill-quantity', '10');
  type('fill-price', '5.25');
  type('fill-time', '2024-03-04T10:00');
}

const sent = {
  broker: 'test',
  account: 'A1',
  symbol: 'BBB',
  side: 'buy',
  instrumentType: 'STK',
  quantity: '10',
  price: '5.25',
  commission: '0',
  executedAt: '2024-03-04T15:00:00.000Z',
};

test('records an execution and goes to its trade (TRD-P0-012)', async () => {
  const api = await open();
  complete();
  save();
  await waitFor(() => expect(location.hash).toBe('#/trades/t9'));
  expect(api.sent('POST')[0].body).toEqual(sent);
  expect(screen.queryByTestId('fill-modal')).toBeNull();
});

test('an order number is sent only when given', async () => {
  const api = await open();
  complete();
  type('fill-order', 'o-7');
  type('fill-commission', '1.5');
  fireEvent.change(screen.getByTestId('fill-side'), { target: { value: 'sell' } });
  save();
  await waitFor(() => expect(api.sent('POST')).toHaveLength(1));
  expect(api.sent('POST')[0].body).toEqual({
    ...sent,
    side: 'sell',
    commission: '1.5',
    orderRef: 'o-7',
  });
});

test('with no trades yet the account is typed', async () => {
  const api = await open({}, []);
  complete();
  type('fill-account', 'U123');
  save();
  await waitFor(() => expect(api.sent('POST')).toHaveLength(1));
  expect(api.sent('POST')[0].body).toMatchObject({ broker: 'ibkr', account: 'U123' });
});

test('with two accounts one is chosen', async () => {
  const api = await open({}, [trade(), trade({ id: 't2', account: 'A2' }), trade({ id: 't3' })]);
  const choices = screen.getByTestId('fill-account').querySelectorAll('option');
  expect([...choices].map((o) => o.textContent)).toEqual([
    'test A1',
    'test A2',
    'Another account…',
  ]);
  complete();
  fireEvent.change(screen.getByTestId('fill-account'), { target: { value: 'test A2' } });
  save();
  await waitFor(() => expect(api.sent('POST')).toHaveLength(1));
  expect(api.sent('POST')[0].body).toMatchObject({ account: 'A2' });
});

test('unusable values and half-typed times are refused before sending', async () => {
  const api = await open();
  for (const [field, bad, words] of [
    ['fill-symbol', 'A$', 'ticker'],
    ['fill-quantity', '0', 'shares'],
    ['fill-price', '1,5', 'price'],
    ['fill-commission', 'x', 'commission'],
    ['fill-time', '', 'time'],
    ['fill-time', '2099-01-01T10:00', 'future'],
    ['fill-order', 'has space', 'order number'],
  ]) {
    complete();
    type('fill-commission', '0');
    type('fill-order', '');
    type(field, bad);
    save();
    expect(screen.getByTestId('fill-error').textContent!.toLowerCase()).toContain(words);
  }
  complete();
  type('fill-order', '');
  Object.defineProperty(screen.getByTestId('fill-time'), 'validity', {
    value: { badInput: true },
  });
  save();
  expect(screen.getByTestId('fill-error').textContent).toContain('time');
  expect(api.sent('POST')).toHaveLength(0);
});

const duplicate: [number, unknown] = [
  409,
  { detail: { code: 'duplicate', message: 'A synced fill looks the same. Save it anyway?' } },
];
const split: [number, unknown] = [
  409,
  {
    detail: {
      code: 'split',
      message: 'This closes a position and opens the opposite one.',
      parts: [
        { direction: 'long', quantity: '5' },
        { direction: 'short', quantity: '3' },
      ],
    },
  },
];

test('both questions are asked in turn and their answers sent', async () => {
  const api = await open({ 'POST /api/fills': [duplicate, split, added] });
  complete();
  save();
  expect((await screen.findByTestId('fill-question')).textContent).toContain('looks the same');
  fireEvent.click(screen.getByTestId('fill-confirm'));
  await waitFor(() =>
    expect(screen.getByTestId('fill-question').textContent).toContain('opposite'),
  );
  expect(screen.getByTestId('fill-question').textContent).toContain('5 shares close the long');
  expect(screen.getByTestId('fill-question').textContent).toContain('3 shares open a short');
  fireEvent.click(screen.getByTestId('fill-confirm'));
  await waitFor(() => expect(location.hash).toBe('#/trades/t9'));
  expect(api.sent('POST').map((c) => c.body)).toEqual([
    sent,
    { ...sent, confirmDuplicate: true },
    { ...sent, confirmDuplicate: true, confirmSplit: true },
  ]);
});

test('changing a field withdraws the earlier yes', async () => {
  const api = await open({ 'POST /api/fills': [duplicate, split, added] });
  complete();
  save();
  fireEvent.click(await screen.findByTestId('fill-confirm'));
  await waitFor(() =>
    expect(screen.getByTestId('fill-question').textContent).toContain('opposite'),
  );
  type('fill-quantity', '9');
  expect(screen.queryByTestId('fill-question')).toBeNull();
  save();
  await waitFor(() => expect(api.sent('POST')).toHaveLength(3));
  expect(api.sent('POST')[2].body).toEqual({ ...sent, quantity: '9' });
});

test('a failed save keeps what was typed, and a double press sends once', async () => {
  const api = await open({ 'POST /api/fills': [500, {}] });
  complete();
  save();
  save();
  expect((await screen.findByTestId('fill-error')).textContent).toContain('went wrong');
  expect(value('fill-price')).toBe('5.25');
  expect(api.sent('POST')).toHaveLength(1);
});

test('from a trade, account and ticker are filled in and the trade is refreshed', async () => {
  const after = trade({ fills: [fill(), fill({ id: 'f9', source: 'manual' })] });
  const api = server({
    'GET /api/trades/t1': [
      [200, trade()],
      [200, after],
    ],
    'GET /api/trades': listed([trade()]),
    'GET /api/setups': [200, { items: [] }],
    'POST /api/fills': [201, { id: 'f9', tradeId: 't1' }],
  });
  render(<TradeDetail id="t1" />);
  fireEvent.click(await screen.findByTestId('fill-add'));
  await waitFor(() => expect(button('fill-save').disabled).toBe(false));
  expect(value('fill-symbol')).toBe('AAA');
  type('fill-quantity', '10');
  type('fill-price', '5.25');
  type('fill-time', '2024-03-04T10:00');
  save();
  await waitFor(() => expect(screen.queryByTestId('fill-modal')).toBeNull());
  expect(screen.getAllByTestId('fill-row')).toHaveLength(2);
  expect(api.sent('POST')[0].body).toMatchObject({ symbol: 'AAA', account: 'A1' });
});

test('nothing can be changed while a save is on its way', async () => {
  await open();
  complete();
  vi.stubGlobal('fetch', () => new Promise<Response>(() => {}));
  save();
  expect(screen.getByTestId('fill-quantity').closest('fieldset')!.disabled).toBe(true);
});

test('an account that only has voided trades is still offered', async () => {
  await open({
    'GET /api/trades?status=voided': listed([trade({ account: 'A2', status: 'voided' })]),
  });
  const choices = screen.getByTestId('fill-account').querySelectorAll('option');
  expect([...choices].map((o) => o.textContent)).toEqual([
    'test A1',
    'test A2',
    'Another account…',
  ]);
});

test('a voided account is never preselected, and another can always be typed', async () => {
  const api = await open(
    { 'GET /api/trades?status=voided': listed([trade({ account: 'WRONG', status: 'voided' })]) },
    [],
  );
  expect(value('fill-account')).toBe('other');
  complete();
  type('fill-account-new', 'U123');
  save();
  await waitFor(() => expect(api.sent('POST')).toHaveLength(1));
  expect(api.sent('POST')[0].body).toMatchObject({ broker: 'ibkr', account: 'U123' });
});

test('after a confirmed save fails, the question is asked again', async () => {
  const api = await open({ 'POST /api/fills': [duplicate, [500, {}], duplicate] });
  complete();
  save();
  fireEvent.click(await screen.findByTestId('fill-confirm'));
  await screen.findByTestId('fill-error');
  await waitFor(() => expect(button('fill-save').disabled).toBe(false));
  save();
  await screen.findByTestId('fill-question');
  expect(api.sent('POST')[2].body).toEqual(sent);
});
