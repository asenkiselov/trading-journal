/** The switch-over check (Phase 10a). Amounts are text; null means not applicable. */
export type Side = { trades: number; wins: number; losses: number; breakEven: number; net: string };

export type TradeDiffers = {
  tradeId: string;
  symbol: string;
  workbook: string | null;
  app: string | null;
  difference: string | null;
  reasons: string[];
};
export type RowWithoutTrade = { number: number; ticker: string; net: string };
export type TradeWithoutRow = { tradeId: string; symbol: string; app: string };
export type Merged = { tradeId: string; symbol: string; rows: number };

export type Compared = {
  workbook: Side;
  app: Side;
  difference: { trades: number; net: string };
  agrees: boolean;
  tradesDiffer: TradeDiffers[];
  rowsWithoutTrade: RowWithoutTrade[];
  tradesWithoutRow: TradeWithoutRow[];
  merged: Merged[];
};

export type Acceptance = {
  id: string;
  acceptedAt: string;
  workbookNet: string;
  appNet: string;
  counts: { workbook: Side; app: Side };
  openDifferences: number;
  note: string;
  current: boolean;
};

export type Readiness = {
  key: string;
  state: 'ok' | 'attention' | 'missing';
  text: string;
};

export type LeftOut = Record<
  | 'skipped'
  | 'unreadable'
  | 'open'
  | 'withoutNet'
  | 'withoutFinalDate'
  | 'finalDateUnreadable'
  | 'appOutsidePeriod',
  number
>;

export type Check = {
  uploaded: boolean;
  months?: ({ month: string } & Compared)[];
  overall?: Compared;
  leftOut?: LeftOut;
  acceptance: Acceptance | null;
  readiness: Readiness[];
};
