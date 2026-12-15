import { NONE } from '@/format';
import { money } from '@/money';
import type { BreakState, Unit } from './types';

type Rule = {
  name: string;
  /** what went wrong, in plain words */
  broken: string;
  /** what the two figures are, when they are not a limit and the actual value */
  figures?: [limit: string, actual: string];
};

const RULES: Record<string, Rule> = {
  riskPerTrade: { name: 'Risk per trade', broken: 'Too much risk in one trade' },
  positionSize: { name: 'Position size', broken: 'Position too large' },
  openPositions: { name: 'Open positions', broken: 'Too many open positions' },
  positionsPerSector: {
    name: 'Positions per sector',
    broken: 'Too many positions in one sector',
  },
  totalOpenRisk: { name: 'Total open risk', broken: 'Too much open risk in all trades' },
  newTradesPerDay: { name: 'New trades per day', broken: 'Too many new trades in one day' },
  noStop: { name: 'Stop is set', broken: 'No stop' },
  stopDistance: { name: 'Stop distance', broken: 'Stop too far from the entry' },
  stopMoved: {
    name: 'Stop moves only with the profit',
    broken: 'Stop moved away from profit',
    figures: ['Stop before', 'Moved to'],
  },
  bannedTicker: { name: 'Banned ticker', broken: 'Traded a banned ticker' },
  addToLoser: {
    name: 'No add to a losing position',
    broken: 'Added to a losing position',
    figures: ['Average entry before', 'Price of the add'],
  },
  reEntry: {
    name: 'Re-entry after a loss',
    broken: 'Opened again too soon after a loss',
    figures: ['Wait more than', 'Waited'],
  },
  noPlan: { name: 'Trade has a plan', broken: 'No plan' },
  planFail: { name: 'Plan passed', broken: 'Entered a plan that failed' },
  planTooSoon: {
    name: '24 hours after the plan',
    broken: 'Entered less than 24 hours after the plan',
    figures: ['Wait at least', 'Waited'],
  },
  lossPerDay: { name: 'Loss limit per day', broken: 'New trade after the daily loss limit' },
  lossPerWeek: { name: 'Loss limit per week', broken: 'New trade after the weekly loss limit' },
  lossPerMonth: { name: 'Loss limit per month', broken: 'New trade after the monthly loss limit' },
  pauseAfterLosses: {
    name: 'Pause after two losses',
    broken: 'New trade too soon after two losses in a row',
    figures: ['Wait at least', 'Waited'],
  },
};

export const ruleOf = (rule: string): Rule => RULES[rule] ?? { name: rule, broken: rule };
export const figureNames = (rule: string) => ruleOf(rule).figures ?? ['Limit', 'Actual'];

export const STATES: Record<BreakState, string> = {
  unexplained: 'Unexplained',
  explained: 'Explained',
  cleared: 'Cleared by correction',
  retrospective: 'Retrospective',
};

/** At most four decimals, unless the shorter text would read as the other figure. */
export function cut(value: string, other: string | null) {
  const [whole, fraction = ''] = value.split('.');
  const short = `${whole}.${fraction.slice(0, 4)}`.replace(/\.?0*$/, '');
  return short === other ? value : short;
}

export function figure(value: string | null, unit: Unit, other: string | null) {
  if (value === null) return NONE;
  if (unit === 'percent') return `${cut(value, other)}%`;
  if (unit === 'price') return money(cut(value, other));
  if (unit === 'days' || unit === 'hours')
    return `${value} ${value === '1' ? unit.slice(0, -1) : unit}`;
  return value;
}
