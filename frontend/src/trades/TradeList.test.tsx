import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { fill, listed, server, setup, totals, trade } from '@/test/server';
import { TradeList } from './TradeList';

beforeEach(() => {
  location.hash = '';
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const setups = { 'GET /api/setups': [200, { items: [setup()] }] as [number, unknown] };

test('lists trades with their figures, and says which need review', async () => {
  server({
    ...setups,
    'GET /api/trades': listed([
      trade(),
      trade({
        id: 't2',
        symbol: 'BBB',
        needsReview: false,
        r: '0.68',
        setup: { id: 's1', name: 'Breakout', author: 'ann', confirmed: true },
      }),
    ]),
  });
  render(<TradeList filters={{}} />);
  const [first, second] = await screen.findAllByTestId('trade-list-row');
  expect(first.getAttribute('data-id')).toBe('t1');
  expect(first.textContent).toContain('AAA');
  expect(first.textContent).toContain('18.00');
  expect(first.textContent).toContain('Needs review');
  expect(first.querySelector('a')!.getAttribute('href')).toBe('#/trades/t1');
  expect(second.textContent).toContain('0.68');
  expect(second.textContent).toContain('Breakout');
  expect(second.textContent).not.toContain('Needs review');
});

test('asks the server for what the address says', async () => {
  const api = server({
    ...setups,
    'GET /api/trades?status=open&symbol=AAA&setupId=s1': listed(),
  });
  render(<TradeList filters={{ status: 'open', symbol: 'AAA', setupId: 's1' }} />);
  expect((await screen.findByTestId('trade-list-empty')).textContent).toContain('match');
  expect(api.calls.map((c) => c.path)).toContain('/api/trades?status=open&symbol=AAA&setupId=s1');
});

test('choosing filters changes the address', async () => {
  server({ ...setups, 'GET /api/trades': listed() });
  render(<TradeList filters={{}} />);
  expect((await screen.findByTestId('trade-list-empty')).textContent).toContain('No trades yet');
  fireEvent.change(screen.getByTestId('trade-filter-status'), {
    target: { value: 'needs-review' },
  });
  await waitFor(() => expect(location.hash).toBe('#/trades?status=needs-review'));
  fireEvent.change(screen.getByTestId('trade-filter-symbol'), { target: { value: 'bbb' } });
  fireEvent.submit(screen.getByTestId('trade-filter-form'));
  await waitFor(() => expect(location.hash).toBe('#/trades?symbol=BBB'));
});

test('other instruments are listed apart as not scored', async () => {
  server({
    ...setups,
    'GET /api/trades': listed([], {
      notScored: [fill({ id: 'o1', symbol: 'OPT1', instrumentType: 'OPT' })],
    }),
  });
  render(<TradeList filters={{}} />);
  expect((await screen.findByTestId('trade-unscored')).textContent).toContain('OPT1');
});

test('says when the list cannot be loaded', async () => {
  server({ ...setups, 'GET /api/trades': [500, {}] });
  render(<TradeList filters={{}} />);
  expect((await screen.findByTestId('trade-list-error')).getAttribute('role')).toBe('alert');
});

test('a date being typed is not applied until its year is whole', async () => {
  server({ ...setups, 'GET /api/trades': listed() });
  render(<TradeList filters={{}} />);
  const from = screen.getByTestId('trade-filter-from') as HTMLInputElement;
  fireEvent.change(from, { target: { value: '0002-04-03' } });
  expect(from.value).toBe('0002-04-03');
  expect(location.hash).toBe('');
  fireEvent.change(from, { target: { value: '2024-04-03' } });
  await waitFor(() => expect(location.hash).toBe('#/trades?from=2024-04-03'));
});

test('says when the setups cannot be loaded, and keeps the chosen filter', async () => {
  server({
    'GET /api/setups': [500, {}],
    'GET /api/trades?setupId=s1': listed(),
  });
  render(<TradeList filters={{ setupId: 's1' }} />);
  expect(await screen.findByTestId('trade-filter-error')).toBeTruthy();
  expect((screen.getByTestId('trade-filter-setup') as HTMLSelectElement).value).toBe('s1');
});

test('a date box emptied by keyboard also clears the filter', async () => {
  server({ ...setups, 'GET /api/trades?from=2024-04-03': listed() });
  location.hash = '#/trades?from=2024-04-03';
  render(<TradeList filters={{ from: '2024-04-03' }} />);
  const from = screen.getByTestId('trade-filter-from') as HTMLInputElement;
  let badInput = true; // segments are being deleted one at a time
  Object.defineProperty(from, 'validity', { get: () => ({ badInput }) });
  fireEvent.change(from, { target: { value: '' } });
  expect(location.hash).toBe('#/trades?from=2024-04-03');
  badInput = false; // the last one is gone, with no further change event
  fireEvent.blur(from);
  await waitFor(() => expect(location.hash).toBe('#/trades'));
});

test('each row has result, side, prices, cost, net percent and note', async () => {
  server({
    ...setups,
    'GET /api/trades': listed([
      trade({ cost: '12500.00', net: '-1234.50', netPercent: '-0.0988', result: 'loss' }),
      trade({ id: 't2', direction: 'short', status: 'open', result: 'open', avgExit: null }),
      trade({ id: 't3', status: 'voided', notes: 'a long note' }),
    ]),
  });
  render(<TradeList filters={{}} />);
  const [loss, open, voided] = await screen.findAllByTestId('trade-list-row');
  const headings = screen.getAllByRole('columnheader').map((h) => h.textContent);
  expect(headings).toEqual([
    'Result',
    'Side',
    'Ticker',
    'Entered',
    'Entry',
    'Shares',
    'Exited',
    'Exit',
    'Cost',
    'Net',
    'Net %',
    'R',
    'Setup',
    'Mistakes',
    'Note',
  ]);
  const cells = [...loss.querySelectorAll('td')].map((c) => c.textContent);
  expect(cells[0]).toContain('Loss');
  expect(cells.slice(1, 2)).toEqual(['Long']);
  expect(cells.slice(8, 11)).toEqual(['12,500.00', '-1,234.50', '-9.88%']);
  expect(open.textContent).toContain('Open');
  expect(open.textContent).toContain('Short');
  expect(voided.textContent).toContain('Voided');
  expect(voided.querySelector('[title="a long note"]')).toBeTruthy();
});

test('the totals of the list are shown, with a dash for what cannot be worked out', async () => {
  server({
    ...setups,
    'GET /api/trades': listed([trade()], {
      totals: totals({ closed: 4, net: '12345.60', winRate: '0.6667', winLossRatio: '2' }),
    }),
  });
  render(<TradeList filters={{}} />);
  const found = (await screen.findByTestId('trade-totals')).textContent!;
  expect(found).toContain('Net profit12,345.60');
  expect(found).toContain('Win rate66.67%');
  expect(found).toContain('Win/loss ratio2 : 1');
  expect(found).toContain('4 closed trades in this list');
  cleanup();
  server({
    ...setups,
    'GET /api/trades': listed([trade()], { totals: totals({ closed: 1, net: '-5.00' }) }),
  });
  render(<TradeList filters={{}} />);
  const none = (await screen.findByTestId('trade-totals')).textContent!;
  expect(none).toContain('Win rate—');
  expect(none).toContain('Win/loss ratio—');
  expect(none).toContain('1 closed trade in this list');
});
