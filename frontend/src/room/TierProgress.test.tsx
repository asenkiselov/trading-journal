import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { server } from '@/test/server';
import { TierProgress } from './TierProgress';
import type { Progress } from './types';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

type Over = { days?: Partial<Progress['days']>; results?: Partial<Progress['results']> };
function show({ days, results }: Over = {}) {
  const body: Progress = {
    days: { days: 12, goal: 30, since: '2024-03-04', state: 'not_met', missing: [], ...days },
    results: {
      trades: 20,
      goalTrades: 20,
      winRate: '0.45',
      ratio: '2.5',
      result: '1.125',
      goal: '1',
      state: 'met',
      missing: [],
      ...results,
    },
  };
  server({ 'GET /api/rules/progress': [200, body] });
  render(<TierProgress />);
}
const text = async (id: string) => (await screen.findByTestId(id)).textContent!;

test('shows both goals with their figures', async () => {
  show();
  const days = await text('progress-days');
  for (const part of ['12 of 30', '2024-03-04', 'Not met yet']) expect(days).toContain(part);
  const results = await text('progress-results');
  for (const part of ['1.125', '45%', '2.5', 'last 20', 'above 1', 'Met'])
    expect(results).toContain(part);
  expect(screen.queryByTestId('progress-ready')).toBeNull();
});

test('says when both are met, and leaves the switch to the user', async () => {
  show({ days: { days: 31, state: 'met' } });
  expect(await text('progress-ready')).toContain('You can switch');
  expect(screen.queryByRole('button')).toBeNull();
});

test('a goal that is not certain is not met', async () => {
  show({ days: { days: 40, state: 'uncertain', missing: ['AAA could not be fully checked'] } });
  const days = await text('progress-days');
  expect(days).toContain('Not certain');
  expect(days).toContain('AAA could not be fully checked');
  expect(screen.queryByTestId('progress-ready')).toBeNull();
});

test('too few trades, and nothing to divide by', async () => {
  show({ results: { trades: 3, winRate: '1', ratio: null, result: null, state: 'not_met' } });
  const results = await text('progress-results');
  expect(results).toContain('n/a');
  expect(results).toContain('3 of 20 closed trades');
});

test('a figure close to the goal is not shown as the goal, others are cut', async () => {
  show({ results: { result: '1.00001', ratio: '2.33333333' } });
  const results = await text('progress-results');
  expect(results).toContain('1.00001');
  expect(results).toContain('2.3333');
  expect(results).not.toContain('2.33333');
});

test('a failure is said', async () => {
  server({});
  render(<TierProgress />);
  expect(await screen.findByTestId('progress-error')).toBeTruthy();
});
