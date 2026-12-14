import type { LimitValues, Tier, TierName } from './types';

type Field = { name: keyof Tier; label: string; unit: 'percent' | 'count' };

export const FIELDS: Field[] = [
  { name: 'riskPerTrade', label: 'Risk per trade, % of account value', unit: 'percent' },
  { name: 'positionSize', label: 'Position size, % of account value', unit: 'percent' },
  { name: 'totalOpenRisk', label: 'Total open risk, % of account value', unit: 'percent' },
  { name: 'stopDistance', label: 'Stop distance, % of entry price', unit: 'percent' },
  { name: 'newTradesPerDay', label: 'New trades per day', unit: 'count' },
  { name: 'openPositions', label: 'Open positions', unit: 'count' },
  { name: 'positionsPerSector', label: 'Positions per sector', unit: 'count' },
  { name: 'lossPerDay', label: 'Loss limit per day, % of account value', unit: 'percent' },
  { name: 'lossPerWeek', label: 'Loss limit per week, % of account value', unit: 'percent' },
  { name: 'lossPerMonth', label: 'Loss limit per month, % of account value', unit: 'percent' },
];

export const TIERS: Record<TierName, string> = { drawdown: 'Drawdown', normal: 'Normal' };
export const TIER_NAMES = Object.keys(TIERS) as TierName[];

/** The name of one box, also used for its id, test id and error. */
export const boxName = (tier: TierName, field: keyof Tier) =>
  `limits-${tier}-${field.replace(/[A-Z]/g, (letter) => `-${letter.toLowerCase()}`)}`;

export type Typed = Record<TierName, Record<keyof Tier, string>>;

const asTyped = (tier?: Tier) =>
  Object.fromEntries(FIELDS.map(({ name }) => [name, tier?.[name] ?? ''])) as Typed['normal'];

export const typedFrom = (saved: LimitValues | null): Typed => ({
  drawdown: asTyped(saved?.drawdown),
  normal: asTyped(saved?.normal),
});

function problem(value: string, unit: Field['unit']) {
  if (value === '') return null;
  if (unit === 'count')
    return /^\d{1,4}$/.test(value) && Number(value) <= 1000
      ? null
      : 'Type a whole number, or leave it empty for no limit.';
  return /^\d{1,3}(\.\d{1,8})?$/.test(value) && Number(value) <= 100
    ? null
    : 'Type a percentage from 0 to 100 with a point, such as 12.5, or leave it empty for no limit.';
}

/** What to send, and what is wrong with it by box name. */
export function read(typed: Typed) {
  const fieldErrors: Record<string, string> = {};
  const tier = (which: TierName) =>
    Object.fromEntries(
      FIELDS.map(({ name, unit }) => {
        const value = typed[which][name].trim();
        const wrong = problem(value, unit);
        if (wrong) fieldErrors[boxName(which, name)] = wrong;
        return [name, value || null];
      }),
    ) as Tier;
  return { drawdown: tier('drawdown'), normal: tier('normal'), fieldErrors };
}
