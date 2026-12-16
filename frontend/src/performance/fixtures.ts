import type { GroupRow } from './types';

/** A made-up group row for the screen tests. */
export const group = (over: Partial<GroupRow> = {}): GroupRow => ({
  key: 'long',
  label: 'Long',
  trades: 12,
  wins: 7,
  losses: 4,
  breakEven: 1,
  winRate: '0.6364',
  net: '120.50',
  expectancy: '10.04',
  averageR: { average: '0.8', counted: 10, of: 12 },
  small: false,
  ...over,
});
