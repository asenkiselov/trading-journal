// Phase 10da: a plan against what was done (PLAN-P1-001)
import { cleanup, render, screen, within } from '@testing-library/react';
import { afterEach, expect, test } from 'vitest';
import { AgainstActual } from './AgainstActual';
import type { Comparison } from './types';

afterEach(cleanup);

// made-up figures
const compared = (over: Partial<Comparison> = {}): Comparison => ({
  entry: { planned: '50', actual: '50.5', difference: '-0.5', percent: '-0.01' },
  // 47.5 is 3 below 50.5; the plan's 48 was 2 below 50
  stop: {
    planned: '48',
    actual: '47.5',
    why: null,
    difference: '-0.5',
    distance: { planned: '2', actual: '3', change: '1', percent: '0.5' },
    widerBy: '1',
  },
  shares: { planned: 100, actual: '90', difference: '-10' },
  adds: [{ quantity: '5', avgEntry: '52' }],
  ...over,
});

const rows = () =>
  within(screen.getByTestId('plan-actual'))
    .getAllByRole('row')
    .slice(1)
    .map((r) =>
      within(r)
        .getAllByRole('cell')
        .map((c) => c.textContent),
    );

test('planned beside actual, with the difference and which way it went', () => {
  render(<AgainstActual compared={compared()} />);
  expect(rows()).toEqual([
    ['Entry', '50', '50.5', '0.5 worse (-1%)'],
    ['Stop', '48', '47.5', '1 wider (50%)'],
    ['Shares', '100', '90', '-10'],
  ]);
  expect(screen.getByTestId('plan-actual-adds').textContent).toBe(
    'Not compared: Add 1, 5 shares at 52.',
  );
});

test('a better entry, a tighter stop, no stop yet and no size', () => {
  render(
    <AgainstActual
      compared={compared({
        entry: { planned: '50', actual: '49.75', difference: '0.25', percent: '0.005' },
        shares: { planned: null, actual: '90', difference: null },
        adds: [],
      })}
    />,
  );
  expect(rows()[0][3]).toBe('0.25 better (+0.5%)');
  expect(rows()[2]).toEqual(['Shares', 'no size', '90', '—']);
  cleanup();
  render(
    <AgainstActual
      compared={compared({
        stop: {
          planned: '48',
          actual: null,
          why: 'the stop of AAA is only an estimate',
          difference: null,
          distance: null,
        },
      })}
    />,
  );
  expect(rows()[1]).toEqual(['Stop', '48', 'the stop of AAA is only an estimate', '—']);
});

test('a tighter stop and the same distance, for a short too', () => {
  const stop = (change: string) => ({
    planned: '53',
    actual: '53',
    why: null,
    difference: '0',
    distance: { planned: '3', actual: '2.5', change, percent: '-0.166667' },
  });
  render(<AgainstActual compared={compared({ stop: stop('-0.5') })} />);
  expect(rows()[1][3]).toBe('0.5 tighter (16.6667%)');
  cleanup();
  render(<AgainstActual compared={compared({ stop: stop('0') })} />);
  expect(rows()[1][3]).toBe('same distance from the entry');
});
