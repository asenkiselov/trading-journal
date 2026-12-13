import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { fill, server, setup, trade } from '@/test/server';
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
    'GET /api/trades': [
      200,
      {
        items: [
          trade(),
          trade({
            id: 't2',
            symbol: 'BBB',
            needsReview: false,
            r: '0.68',
            setup: { id: 's1', name: 'Breakout', author: 'ann', confirmed: true },
          }),
        ],
        notScored: [],
      },
    ],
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
    'GET /api/trades?status=open&symbol=AAA&setupId=s1': [200, { items: [], notScored: [] }],
  });
  render(<TradeList filters={{ status: 'open', symbol: 'AAA', setupId: 's1' }} />);
  expect((await screen.findByTestId('trade-list-empty')).textContent).toContain('match');
  expect(api.calls.map((c) => c.path)).toContain('/api/trades?status=open&symbol=AAA&setupId=s1');
});

test('choosing filters changes the address', async () => {
  server({ ...setups, 'GET /api/trades': [200, { items: [], notScored: [] }] });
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
    'GET /api/trades': [
      200,
      { items: [], notScored: [fill({ id: 'o1', symbol: 'OPT1', instrumentType: 'OPT' })] },
    ],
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
  server({ ...setups, 'GET /api/trades': [200, { items: [], notScored: [] }] });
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
    'GET /api/trades?setupId=s1': [200, { items: [], notScored: [] }],
  });
  render(<TradeList filters={{ setupId: 's1' }} />);
  expect(await screen.findByTestId('trade-filter-error')).toBeTruthy();
  expect((screen.getByTestId('trade-filter-setup') as HTMLSelectElement).value).toBe('s1');
});

test('a date box emptied by keyboard also clears the filter', async () => {
  server({ ...setups, 'GET /api/trades?from=2024-04-03': [200, { items: [], notScored: [] }] });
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
