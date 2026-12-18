/** What the API returns. Money, prices, quantities and ratios are text, never numbers. */

export interface SetupChoice {
  id: string;
  name: string;
  author: string | null;
  confirmed: boolean;
}

export interface Conflict {
  notes?: string[];
  setupId?: string[];
  stops?: { tranche: string | null; prices: string[] }[];
  lesson?: string[];
  exitReasonId?: string[];
}

export interface TradeSummary {
  id: string;
  broker: string;
  account: string;
  symbol: string;
  direction: 'long' | 'short';
  status: 'open' | 'closed' | 'voided';
  needsReview: boolean;
  setup: SetupChoice | null;
  noPlan: boolean;
  entryDate: string;
  exitDate: string | null;
  holdDays: number | null;
  quantity: string;
  openQuantity: string;
  avgEntry: string;
  avgExit: string | null;
  gross: string;
  fees: string;
  net: string;
  risk: string | null;
  r: string | null;
  pnlPercent: string;
  cost: string;
  netPercent: string;
  notes: string;
  mistakeTags: string[];
  changedSinceReview: boolean;
  result: 'open' | 'win' | 'loss' | 'be';
  error: string | null;
  conflict: Conflict | null;
  voidReason: string | null;
}

export interface StopEvent {
  id: string;
  kind: 'original' | 'move' | 'correction';
  price: string;
  effectiveAt: string;
  author: string;
  confirmed: boolean;
  estimated: boolean;
  reason: string | null;
}

export interface Tranche {
  id: string | null;
  key: string;
  quantity: string;
  openQuantity: string;
  avgEntry: string;
  gross: string;
  fees: string;
  net: string;
  risk: string | null;
  r: string | null;
  originalStop: string | null;
  currentStop: string | null;
  stopConfirmed: boolean;
  estimated: boolean;
  stops: StopEvent[];
  /** its opening fills, for a merge or split (TRD-P1-001) */
  fillIds: string[];
  /** the shares each of those fills put into this entry */
  entries: { fillId: string; quantity: string }[];
}

export interface Adjustment {
  quantity: string | null;
  price: string | null;
  commission: string | null;
  executedAt: string | null;
  reason: string;
  createdAt: string;
}

export interface FillView {
  id: string;
  symbol: string;
  instrumentType: string;
  side: 'buy' | 'sell';
  quantity: string;
  price: string;
  commission: string;
  executedAt: string;
  source: 'synced' | 'manual';
  original: { quantity: string; price: string; commission: string; executedAt: string };
  adjustments: Adjustment[];
}

export interface Screenshot {
  id: string;
  contentType: string;
  size: number;
  createdAt: string;
}

export interface TradeDetail extends TradeSummary {
  exitReasonId: string | null;
  exitReason: string | null;
  mistakeTagIds: string[];
  lesson: string;
  screenshots: Screenshot[];
  tranches: Tranche[];
  fills: FillView[];
}

/** One entry of a list the user keeps: setups, exit reasons or mistake tags. */
export interface Setup {
  id: string;
  name: string;
  retired: boolean;
}

export interface Totals {
  closed: number;
  net: string;
  winRate: string | null;
  winLossRatio: string | null;
}

export interface Status {
  connected: boolean;
  lastSuccess: string | null;
  lastFinished: string | null;
  /** when the latest finished sync began */
  lastStarted: string | null;
  periodFrom: string | null;
  periodTo: string | null;
  counts: Record<string, number> | null;
  lastError: string | null;
  warnings: {
    positions: { account: string; symbol: string; app: string; broker: string; date: string }[];
    unassignedFees: { account: string; symbol: string; date: string; amount: string }[];
    possibleDuplicates: {
      manualFillId: string;
      syncedFillIds: string[];
      symbol: string;
      side: 'buy' | 'sell';
      quantity: string;
      price: string;
      executedAt: string;
    }[];
    hiddenTrades: {
      symbol: string;
      account: string;
      notes: string;
      setup: string | null;
      stops: string[];
      lesson: string;
      exitReason: string | null;
      mistakeTags: string[];
      screenshots: number;
    }[];
    skipped: string[];
    token: { rejected?: boolean; daysLeft?: number } | null;
  };
}
