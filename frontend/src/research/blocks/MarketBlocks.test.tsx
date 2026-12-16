import { cleanup, render, screen, within } from '@testing-library/react';
import { afterEach, expect, test } from 'vitest';
import type { MarketBlocks as Blocks } from '../types';
import { MarketBlocks } from './MarketBlocks';

afterEach(cleanup);

const BLOCKS: Blocks = {
  gate: { status: 'RED', weeks: 3, toYellow: 'Made-up yellow', toGreen: 'Made-up green' },
  indexes: [
    { symbol: 'AAA', close: '99', average50: '100', slope: 'falling', distance: '-1.00' },
    { symbol: 'BBB', close: '110', average50: '100', slope: 'rising', distance: '10.00' },
  ],
  state: { distribution: 'SEVERE', distributionDays: 6, rallyDay: 1, exposure: '0-25%' },
  days: [
    {
      date: '2024-01-08',
      note: 'CPI',
      moves: [
        { symbol: 'AAA', change: '-1.3' },
        { symbol: 'BBB', change: '0.4' },
      ],
    },
    { date: '2024-01-09', moves: [{ symbol: 'AAA', change: '0' }] },
  ],
  sectors: [
    { name: 'Made-up one', change: '6.2', mark: 'long' },
    { name: 'Made-up two', change: '-5.8', mark: 'short' },
  ],
  events: [{ date: '2024-01-16', what: 'Made-up event', importance: 'high' }],
};

test('the gate shows its status, how long it held and what turns it', () => {
  render(<MarketBlocks blocks={BLOCKS} />);
  const gate = screen.getByTestId('market-gate');
  expect(gate.textContent).toContain('RED');
  expect(gate.textContent).toContain('Held for 3 weeks');
  expect(gate.textContent).toContain('Made-up yellow');
  expect(gate.textContent).toContain('Made-up green');
});

test('index cards show close, average, signed distance and slope', () => {
  render(<MarketBlocks blocks={BLOCKS} />);
  const [first, second] = screen.getAllByTestId('market-index-card');
  expect(first.textContent).toContain('AAA');
  expect(first.textContent).toContain('−1.00% vs 50-day');
  expect(first.textContent).toContain('average falling');
  expect(second.textContent).toContain('+10.00% vs 50-day');
});

test('the state is shown as chips in words', () => {
  render(<MarketBlocks blocks={BLOCKS} />);
  const state = screen.getByTestId('market-state');
  expect(state.textContent).toContain('Distribution: SEVERE (6 days)');
  expect(state.textContent).toContain('Rally attempt: day 1');
  expect(state.textContent).toContain('Exposure: 0-25%');
});

test('the day table is a real table with signed moves and a gap for a missing one', () => {
  render(<MarketBlocks blocks={BLOCKS} />);
  const table = within(screen.getByTestId('market-days')).getByRole('table');
  expect(
    within(table)
      .getAllByRole('columnheader')
      .map((h) => h.textContent),
  ).toEqual(['Day', 'AAA', 'BBB']);
  const rows = within(table).getAllByRole('row').slice(1);
  expect(within(rows[0]).getByRole('rowheader').textContent).toContain('CPI');
  expect(rows[0].textContent).toContain('−1.3%');
  expect(rows[0].textContent).toContain('+0.4%');
  expect(rows[1].textContent).toContain('0.0%');
  expect(rows[1].textContent).toContain('—');
  expect(table.parentElement?.className).toContain('overflow-x-auto');
});

test('sector bars carry their value and mark as text', () => {
  render(<MarketBlocks blocks={BLOCKS} />);
  const [top, bottom] = screen.getAllByTestId('market-sector-row');
  expect(top.textContent).toContain('+6.2%');
  expect(top.textContent).toContain('long');
  expect(bottom.textContent).toContain('−5.8%');
  expect(bottom.textContent).toContain('short');
});

test('events list their day, what and importance', () => {
  render(<MarketBlocks blocks={BLOCKS} />);
  const event = screen.getByTestId('market-event');
  expect(event.textContent).toContain('Made-up event');
  expect(event.textContent).toContain('high');
});

test('a part left out draws nothing, and text is never read as HTML', () => {
  const { container } = render(
    <MarketBlocks
      blocks={{
        events: [{ date: '2024-01-16', what: '<img src=x onerror=alert(1)>', importance: 'low' }],
      }}
    />,
  );
  for (const id of [
    'market-gate',
    'market-index-card',
    'market-state',
    'market-days',
    'market-sector-row',
  ]) {
    expect(screen.queryByTestId(id)).toBeNull();
  }
  expect(container.querySelector('img')).toBeNull();
  expect(screen.getByTestId('market-event').textContent).toContain('<img');
});

test('blocks kept before they were checked do not break the page', () => {
  render(
    <MarketBlocks blocks={{ indexes: [{ symbol: 'AAA' }], days: 'odd' } as unknown as Blocks} />,
  );
  expect(screen.getByTestId('market-index-card').textContent).toContain('AAA');
  expect(screen.queryByTestId('market-days')).toBeNull();
});
