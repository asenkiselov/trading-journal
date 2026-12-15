import type { TierName } from '@/rules/types';

/** One limit: figures as text, percentages of the account value as "1.5" for 1.5%. */
export type RoomItem = {
  rule: string;
  unit: 'count' | 'percent';
  /** null: no limit is set */
  limit: string | null;
  used: string | null;
  /** null when there is no limit, or when it is not known (see `missing`) */
  left: string | null;
  usedUsd: string | null;
  leftUsd: string | null;
  /** any new trade breaks the rule; null when that is not known */
  full: boolean | null;
  missing: string[];
};

export type AccountRoom = {
  broker: string;
  account: string;
  state: 'blocked' | 'unknown' | 'no_limits' | 'room';
  items: RoomItem[];
  /** why a new trade cannot be judged at all, such as no account value for its size */
  missing: string[];
  /** limits of 0 for each trade, such as position size: no new trade fits them */
  zero: string[];
  pauseUntil: string | null;
};

export type Room = {
  at: string;
  limitsSet: boolean;
  tier: TierName | null;
  syncedAt: string | null;
  accounts: AccountRoom[];
};

export type GoalState = 'met' | 'not_met' | 'uncertain';

export type Progress = {
  days: {
    days: number | null;
    goal: number;
    since: string | null;
    state: GoalState;
    missing: string[];
  };
  results: {
    trades: number;
    goalTrades: number;
    winRate: string | null;
    ratio: string | null;
    result: string | null;
    goal: string;
    state: GoalState;
    missing: string[];
  };
};
