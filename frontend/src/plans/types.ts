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
  tradeId: string | null;
  linkKind: 'auto' | 'user' | null;
  frozen: boolean;
  current: PlanVersion;
}

export interface PlanDetail extends Plan {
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
  plan: (Plan & { version: PlanVersion }) | null;
  suggested: { setupId: string | null; stop: string | null };
  choices: Plan[];
}
