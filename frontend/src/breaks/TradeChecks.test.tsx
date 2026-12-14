import { cleanup, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { request } from '@/api';
import { server } from '@/test/server';
import { TradeChecks } from './TradeChecks';
import type { Check } from './types';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const check = (over: Partial<Check> = {}): Check => ({
  rule: 'noStop',
  status: 'ok',
  at: '2024-03-04T15:00:00+00:00',
  unit: null,
  limit: null,
  actual: null,
  missing: [],
  tranche: 0,
  enteredLate: false,
  retrospective: false,
  ...over,
});

const answers = (checks: Check[], items: unknown[] = [], over = {}) => ({
  'GET /api/rules/checks?tradeId=t1': [
    200,
    { judged: true, limitsSet: true, retrospective: false, checks, ...over },
  ] as [number, unknown],
  'GET /api/breaks?tradeId=t1': [
    200,
    { items, counts: {}, checkedAt: 'x', failedAt: null, unknown: [] },
  ] as [number, unknown],
});

const oneBreak = {
  id: 'b1', tradeId: 't1', symbol: 'AAA', rule: 'riskPerTrade', unit: 'percent', limit: '1',
  actual: '2', tranche: 1, at: '2024-03-04T15:00:00+00:00', state: 'unexplained', reason: null,
  explainedAt: null, explainedActual: null, foundAt: '2024-03-05T08:00:00+00:00', clearedAt: null,
}; // prettier-ignore

test('breaks come first, then what is missing, then the rest folded', async () => {
  server(
    answers(
      [
        check({ enteredLate: true }),
        check({ rule: 'riskPerTrade', status: 'break', unit: 'percent', limit: '1', actual: '2' }),
        check({ rule: 'positionsPerSector', status: 'cannot_evaluate', tranche: null, missing: ['the sector of AAA'] }), // prettier-ignore
        check({ rule: 'openPositions', status: 'not_checked', tranche: null }),
      ],
      [oneBreak],
    ),
  );
  render(<TradeChecks tradeId="t1" />);
  const row = await screen.findByTestId('break-row');
  expect(row.textContent).toContain('Add 1');
  const unknown = await screen.findByTestId('trade-checks-unknown');
  expect(unknown.textContent).toContain('the sector of AAA');
  expect(row.compareDocumentPosition(unknown) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  const passed = screen.getByTestId('trade-checks-passed') as HTMLDetailsElement;
  expect(passed.open).toBe(false);
  expect(passed.textContent).toContain('Passed (1)');
  expect(passed.textContent).toContain('entered late');
  expect(screen.getByTestId('trade-checks-no-limit').textContent).toContain('Open positions');
});

test('a trade from before the first limits says so', async () => {
  server(answers([check()], [], { retrospective: true }));
  render(<TradeChecks tradeId="t1" />);
  expect((await screen.findByTestId('trade-checks-retrospective')).textContent).toContain(
    'current limits',
  );
});

test('a change anywhere on the page loads the checks again', async () => {
  const calls = server({ ...answers([check()]), 'POST /api/fills': [201, {}] });
  render(<TradeChecks tradeId="t1" />);
  await screen.findByTestId('trade-checks-passed');
  const before = calls.sent('GET').length;
  await request('/api/fills', 'POST', {});
  await waitFor(() => expect(calls.sent('GET').length).toBe(before + 2));
});

test('a trade that is not judged, such as a voided one, shows no results', async () => {
  server(answers([], [], { judged: false }));
  render(<TradeChecks tradeId="t1" />);
  expect((await screen.findByTestId('trade-checks-none')).textContent).toContain('not checked');
});

test('a failure is said, and nothing is shown as passed', async () => {
  server({});
  render(<TradeChecks tradeId="t1" />);
  expect(await screen.findByTestId('trade-checks-error')).toBeTruthy();
  expect(screen.queryByTestId('trade-checks-passed')).toBeNull();
});
