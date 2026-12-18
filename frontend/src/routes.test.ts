import { expect, test } from 'vitest';
import { parseRoute, planHref, reviewHref, tradeHref, tradesHref } from './routes';

test('addresses for the list, one trade and the setups', () => {
  expect(parseRoute('')).toEqual({ page: 'trades', filters: {} });
  expect(parseRoute('#/nonsense')).toEqual({ page: 'trades', filters: {} });
  expect(parseRoute('#/lists')).toEqual({ page: 'lists' });
  expect(parseRoute('#/setups')).toEqual({ page: 'lists' });
  expect(parseRoute('#/sync')).toEqual({ page: 'sync' });
  expect(parseRoute('#/limits')).toEqual({ page: 'limits' });
  expect(parseRoute('#/breaks')).toEqual({ page: 'breaks' });
  expect(parseRoute(tradeHref('abc'))).toEqual({ page: 'trade', id: 'abc' });
  expect(parseRoute('#/watchlist')).toEqual({ page: 'watchlist' });
  expect(parseRoute('#/market')).toEqual({ page: 'market' });
  expect(parseRoute('#/statistics')).toEqual({ page: 'statistics' });
  expect(parseRoute('#/switchover')).toEqual({ page: 'switchover' });
  expect(parseRoute('#/plans')).toEqual({ page: 'plans' });
  expect(parseRoute(planHref('p 1'))).toEqual({ page: 'plan', id: 'p 1' });
});

test('filters are kept in the address, unknown ones dropped', () => {
  const href = tradesHref({ status: 'needs-review', symbol: 'AAA', from: '2024-03-01' });
  expect(parseRoute(href)).toEqual({
    page: 'trades',
    filters: { status: 'needs-review', symbol: 'AAA', from: '2024-03-01' },
  });
  expect(parseRoute('#/trades?evil=1&direction=short')).toEqual({
    page: 'trades',
    filters: { direction: 'short' },
  });
  expect(tradesHref({ symbol: '' })).toBe('#/trades');
});

test('agent screens', () => {
  expect(parseRoute('#/agent-entries')).toEqual({ page: 'agent-entries' });
  expect(parseRoute('#/agent-keys')).toEqual({ page: 'agent-keys' });
});

test('the needs-review queue (TRD-P1-003)', () => {
  expect(parseRoute('#/review')).toEqual({ page: 'review' });
  expect(parseRoute('#/trades/t1?queue=review')).toEqual({ page: 'trade', id: 't1', queue: true });
  expect(parseRoute('#/trades/t1')).toEqual({ page: 'trade', id: 't1' });
  expect(reviewHref('t 1')).toBe('#/trades/t%201?queue=review');
});
