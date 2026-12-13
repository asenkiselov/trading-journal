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

export interface TradeDetail extends TradeSummary {
  notes: string;
  tranches: Tranche[];
  fills: FillView[];
}

export interface Setup {
  id: string;
  name: string;
  retired: boolean;
}
