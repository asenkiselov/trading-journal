export type Direction = 'long' | 'short';
export type WatchStatus = 'WATCH' | 'NOT YET' | 'NO';
export const WATCH_STATUSES: WatchStatus[] = ['WATCH', 'NOT YET', 'NO'];

export interface WatchEntry {
  id: string;
  symbol: string;
  direction: Direction;
  status: WatchStatus;
  pivot: string | null;
  alertPrice: string | null;
  note: string;
  entryDate: string;
  updatedAt: string;
}

export interface WatchValues {
  symbol: string;
  direction: Direction;
  status: WatchStatus;
  pivot: string;
  alertPrice: string;
  note: string;
  entryDate: string;
}

export interface WatchChange {
  old: Record<string, string | null> | null;
  new: Record<string, string | null>;
  author: string;
  at: string;
}

export type Verdict = 'FAIL' | 'CONDITIONAL_PASS';
export type PlanState = 'open' | 'awaiting_acceptance' | 'linked' | 'expired' | 'cancelled';

export interface PlanVersion {
  number: number;
  setupId: string | null;
  setupText: string | null;
  entry: string;
  stop: string;
  verdict: Verdict;
  conditions: string;
  analysisNote: string;
  accountValue: string | null;
  riskLimit: string | null;
  positionLimit: string | null;
  shares: number | null;
  risk: string | null;
  position: string | null;
  target2r: string | null;
  target3r: string | null;
  sizeReason: string | null;
  author: string;
  createdAt: string;
}

export interface PreviewItem {
  rule: string;
  status: 'ok' | 'break' | 'cannot_evaluate' | 'not_checked';
  limit: string | null;
  actual: string | null;
  missing: string[];
}

export interface Ban {
  id: string;
  symbol: string;
  fromDate: string;
  untilDate: string;
  reason: string;
}

export interface Plan {
  id: string;
  broker: string;
  account: string;
  symbol: string;
  direction: Direction;
  identifiedAt: string;
  readyAt: string;
  expiresAt: string;
  author: string;
  byAgent: boolean;
  acceptedAt: string | null;
  cancelledAt: string | null;
  state: PlanState;
  /** open and its 24-hour wait is over (PLAN-P1-002) */
  ready: boolean;
  tradeId: string | null;
  linkKind: 'auto' | 'user' | null;
  frozen: boolean;
  current: PlanVersion;
}

/** A linked plan against the trade's first entry (PLAN-P1-001); entry difference signed in the
 * trade's favour, percent a fraction. */
export interface Comparison {
  entry: { planned: string; actual: string; difference: string; percent: string };
  /** compared only when the rules can use the stop; otherwise `why` says what is wrong */
  stop: {
    planned: string;
    actual: string | null;
    why: string | null;
    difference: string | null;
    /** from each stop's own entry; change > 0 is wider than planned */
    distance: { planned: string; actual: string; change: string; percent: string | null } | null;
    widerBy?: string;
  };
  shares: { planned: number | null; actual: string; difference: string | null };
  adds: { quantity: string; avgEntry: string }[];
}

export interface PlanDetail extends Plan {
  againstActual: Comparison | null;
  versions: PlanVersion[];
  preview: PreviewItem[];
  ban: Ban | null;
}

export interface Sizing {
  broker: string;
  account: string;
  shares: number | null;
  risk: string | null;
  position: string | null;
  target2r: string | null;
  target3r: string | null;
  sizeReason: string | null;
  preview: PreviewItem[];
  ban: Ban | null;
}

export interface PlanValues {
  broker: string;
  account: string;
  symbol: string;
  direction: Direction;
  setupId: string;
  entry: string;
  stop: string;
  verdict: Verdict;
  conditions: string;
  analysisNote: string;
}

export const STATE_NAMES: Record<PlanState, string> = {
  open: 'Open',
  awaiting_acceptance: 'Waiting for your acceptance',
  linked: 'Linked to a trade',
  expired: 'Expired',
  cancelled: 'Cancelled',
};

export const VERDICT_NAMES: Record<Verdict, string> = {
  FAIL: 'FAIL',
  CONDITIONAL_PASS: 'CONDITIONAL PASS',
};

/** What the server is sent: blanks are left out or sent as none. */
export function planBody(values: PlanValues) {
  const { broker, account, setupId, ...rest } = values;
  return {
    ...rest,
    ...(broker.trim() && account.trim() ? { broker: broker.trim(), account: account.trim() } : {}),
    setupId: setupId || null,
  };
}

export interface TradePlanView {
  plan: (Plan & { version: PlanVersion; againstActual: Comparison }) | null;
  suggested: { setupId: string | null; stop: string | null };
  choices: Plan[];
}
