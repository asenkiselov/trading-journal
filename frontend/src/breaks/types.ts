export type BreakState = 'unexplained' | 'explained' | 'cleared' | 'retrospective';
export type Unit = 'percent' | 'count' | 'price' | 'days' | 'hours' | null;

/** One broken rule, with figures as text. */
export type Break = {
  id: string;
  /** null when the trade no longer exists */
  tradeId: string | null;
  symbol: string;
  rule: string;
  unit: Unit;
  limit: string | null;
  actual: string | null;
  /** which entry (0) or add it is about; null for the trade as a whole */
  tranche: number | null;
  at: string;
  state: BreakState;
  reason: string | null;
  explainedAt: string | null;
  /** the actual figure the reason was written for */
  explainedActual: string | null;
  foundAt: string;
  clearedAt: string | null;
};

export type BreakList = {
  items: Break[];
  counts: Record<BreakState, number>;
  checkedAt: string | null;
  /** set while the list may be out of date */
  failedAt: string | null;
  /** trades with checks that cannot be done */
  unknown: { tradeId: string; symbol: string; rules: string[] }[];
};

export type Check = {
  rule: string;
  status: 'ok' | 'break' | 'cannot_evaluate' | 'not_checked';
  at: string;
  unit: Unit;
  limit: string | null;
  actual: string | null;
  missing: string[];
  tranche: number | null;
  enteredLate: boolean;
  retrospective: boolean;
};

export type TradeChecksView = {
  judged: boolean;
  limitsSet: boolean;
  retrospective: boolean;
  checks: Check[];
};
