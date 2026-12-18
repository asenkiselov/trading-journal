// Phase 10da: merge and split entries on the trade screen (TRD-P1-001)
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { fill, server, trade, tranche } from '@/test/server';
import { clearDrafts } from './drafts';
import { TradeDetail } from './TradeDetail';

afterEach(() => {
  cleanup();
  clearDrafts();
  vi.unstubAllGlobals();
});

// made up: an entry of two fills and an add of one
const twoEntries = () =>
  trade({
    tranches: [
      tranche({
        id: 'tr1',
        key: 'o1',
        quantity: '15',
        fillIds: ['f1', 'f2'],
        entries: [
          { fillId: 'f1', quantity: '10' },
          { fillId: 'f2', quantity: '5' },
        ],
      }),
      tranche({
        id: 'tr2',
        key: 'o2',
        quantity: '5',
        fillIds: ['f3'],
        entries: [{ fillId: 'f3', quantity: '5' }],
      }),
    ],
    fills: [
      fill({ id: 'f1', quantity: '10', price: '50', executedAt: '2024-03-04T15:00:00+00:00' }),
      fill({ id: 'f2', quantity: '5', price: '51', executedAt: '2024-03-05T15:00:00+00:00' }),
      fill({ id: 'f3', quantity: '5', price: '52', executedAt: '2024-03-06T15:00:00+00:00' }),
    ],
  });

function open(replies: Record<string, unknown> = {}) {
  const sent = server({
    'GET /api/trades/t1': [200, twoEntries()],
    'GET /api/setups': [200, { items: [] }],
    ...replies,
  } as never);
  render(<TradeDetail id="t1" />);
  return sent;
}

test('merge two entries: the dialog says what happens, then the trade reloads', async () => {
  const sent = open({ 'POST /api/trades/t1/merge': [200, twoEntries()] });
  fireEvent.click(await screen.findByTestId('trade-detail-merge'));
  const dialog = screen.getByTestId('regroup-modal');
  fireEvent.click(within(dialog).getByLabelText(/Entry: 15 shares/));
  fireEvent.click(within(dialog).getByLabelText(/Add 1: 5 shares/));
  expect(within(dialog).getByTestId('regroup-effect').textContent).toBe(
    'Entry and Add 1 become one entry of 20 shares. Fills do not change.',
  );
  fireEvent.click(within(dialog).getByTestId('regroup-save'));
  await vi.waitFor(() => expect(screen.queryByTestId('regroup-modal')).toBeNull());
  expect(sent.sent('POST')).toEqual([
    { method: 'POST', path: '/api/trades/t1/merge', body: { trancheIds: ['tr1', 'tr2'] } },
  ]);
  expect(sent.calls.filter((c) => c.path === '/api/trades/t1').length).toBeGreaterThan(1);
});

test('split an entry: pick its fills, and a refusal shows the server message', async () => {
  const sent = open({
    'POST /api/tranches/tr1/split': [422, { detail: 'The trade is voided.' }],
  });
  const [split] = await screen.findAllByTestId('trade-detail-split');
  fireEvent.click(split);
  const dialog = screen.getByTestId('regroup-modal');
  fireEvent.click(within(dialog).getByLabelText(/5 shares at 51/));
  expect(within(dialog).getByTestId('regroup-effect').textContent).toBe(
    '5 shares become a new add without a stop; 10 shares stay in Entry. Fills do not change.',
  );
  fireEvent.click(within(dialog).getByTestId('regroup-save'));
  expect((await within(dialog).findByTestId('regroup-error')).textContent).toContain(
    'The trade is voided.',
  );
  expect(sent.sent('POST')[0].body).toEqual({ fillIds: ['f2'] });
});

test('nothing to merge or split, and a voided trade, show no buttons', async () => {
  server({
    'GET /api/trades/t1': [200, trade({ tranches: [tranche({ fillIds: ['f1'] })] })],
    'GET /api/setups': [200, { items: [] }],
  });
  render(<TradeDetail id="t1" />);
  await screen.findByTestId('tranche-card');
  expect(screen.queryByTestId('trade-detail-merge')).toBeNull();
  expect(screen.queryByTestId('trade-detail-split')).toBeNull();
  cleanup();
  server({
    'GET /api/trades/t1': [200, { ...twoEntries(), status: 'voided' }],
    'GET /api/setups': [200, { items: [] }],
  });
  render(<TradeDetail id="t1" />);
  await screen.findAllByTestId('tranche-card');
  expect(screen.queryByTestId('trade-detail-merge')).toBeNull();
  expect(screen.queryByTestId('trade-detail-split')).toBeNull();
});

test('undo grouping appears once the trader has merged or split', async () => {
  const merged = twoEntries();
  merged.tranches[0].key = 'group:abc';
  const sent = open({
    'GET /api/trades/t1': [200, merged],
    'POST /api/trades/t1/grouping/reset': [200, twoEntries()],
  });
  fireEvent.click(await screen.findByTestId('trade-detail-grouping-reset'));
  await vi.waitFor(() =>
    expect(sent.sent('POST').map((c) => c.path)).toEqual(['/api/trades/t1/grouping/reset']),
  );
});

test('a reversing fill counts only the shares it put into the entry, exactly', async () => {
  const flipped = trade({
    tranches: [
      tranche({
        id: 'tr1',
        quantity: '5.3',
        fillIds: ['f1', 'f2'],
        entries: [
          { fillId: 'f1', quantity: '5.1' },
          { fillId: 'f2', quantity: '0.2' },
        ],
      }),
    ],
    // f1 sold 15.1: 10 closed the long before, 5.1 opened this short
    fills: [
      fill({ id: 'f1', side: 'sell', quantity: '15.1', price: '55' }),
      fill({ id: 'f2', side: 'sell', quantity: '0.2', price: '56' }),
    ],
  });
  server({ 'GET /api/trades/t1': [200, flipped], 'GET /api/setups': [200, { items: [] }] });
  render(<TradeDetail id="t1" />);
  fireEvent.click(await screen.findByTestId('trade-detail-split'));
  const dialog = screen.getByTestId('regroup-modal');
  fireEvent.click(within(dialog).getByLabelText(/5.1 of 15.1 shares at 55/));
  expect(within(dialog).getByTestId('regroup-effect').textContent).toBe(
    '5.1 shares become a new add without a stop; 0.2 shares stay in Entry. Fills do not change.',
  );
});
