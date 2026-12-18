/** GET /api/statistics, as the server sends it: money and ratios as text, null for "n/a". */
export interface RGroup {
  average: string | null;
  counted: number;
  of: number;
}

export interface TradeFigures {
  counts: { closed: number; open: number; wins: number; losses: number; breakEven: number };
  net: string;
  winRate: string | null;
  averageWinner: string | null;
  averageLoser: string | null;
  biggestWinner: string | null;
  biggestLoser: string | null;
  winLossRatio: string | null;
  holdDaysWinners: string | null;
  holdDaysLosers: string | null;
  expectancy: string | null;
  profitability: string | null;
  r: {
    all: RGroup;
    winners: RGroup;
    losers: RGroup;
    leftOut: { needsReview: number; estimatedStop: number };
  };
}

export interface AccountFigures {
  broker: string;
  account: string;
  asOf: string;
  value: string | null;
  initialCapital: { date: string; amount: string } | null;
  deposits: string;
  withdrawals: string;
  netPutIn: string;
  result: string | null;
  return: string | null;
  firstTradeDate: string | null;
  lastTradeDate: string | null;
  approximate: boolean;
  problems: string[];
  unfiltered: true;
}

export interface Statistics {
  filter: {
    from: string | null;
    to: string | null;
    setupId: string | null;
    direction: string | null;
  };
  trades: TradeFigures;
  accounts: AccountFigures[];
  provisional: { provisional: boolean; reasons: string[] };
}

export interface Provisional {
  provisional: boolean;
  reasons: string[];
}

export interface AccountName {
  broker: string;
  account: string;
}

export interface PeriodFilter {
  setupId: string | null;
  direction: string | null;
  broker: string | null;
  account: string | null;
}

interface PeriodRow {
  trades: number;
  wins: number;
  losses: number;
  breakEven: number;
  net: string;
  winRate: string | null;
}

export interface WeekRow extends PeriodRow {
  week: string;
}

/** One account's month: start + trade net + deposits + withdrawals + other = end. */
export interface Balance {
  start: string | null;
  end: string | null;
  endDate: string | null;
  tradeNet: string;
  deposits: string;
  withdrawals: string;
  other: string | null;
  /** this month: what moved after the broker's latest value */
  notYetValued: string | null;
}

export interface MonthRow extends PeriodRow {
  month: string;
  averageR: RGroup;
  balance: Balance | null;
}

/** GET /api/statistics/weekly */
export interface Weekly {
  filter: PeriodFilter;
  accounts: AccountName[];
  weeks: WeekRow[];
  provisional: Provisional;
}

/** GET /api/statistics/monthly */
export interface Monthly {
  filter: PeriodFilter;
  balancesFor: AccountName | null;
  accounts: AccountName[];
  months: MonthRow[];
  provisional: Provisional;
}

export interface EquityPoint {
  date: string;
  value: string;
  flow: string;
  return: string;
  drawdown: string;
  approximate: boolean;
  /** S&P 500 (SPY) price return from the first day; null before its first price (10c). */
  spReturn: string | null;
}

export interface Benchmark {
  symbol: string;
  label: string;
  /** trading days inside the curve without a price, carried from the day before */
  missingDays: number;
}

export interface EquityAccount extends AccountName {
  approximate: boolean;
  points: EquityPoint[];
  deepest: { drawdown: string; peak: string; low: string } | null;
  brokenOn: string | null;
  benchmark: Benchmark;
}

/** GET /api/statistics/equity */
export interface Equity {
  accounts: EquityAccount[];
  provisional: Provisional;
}

export interface SummaryFilter {
  from: string | null;
  to: string | null;
  setupId: string | null;
  direction: string | null;
}

/** One group of a breakdown or a mistakes table; small is under 10 trades. */
export interface GroupRow {
  key: string | number | null;
  label: string;
  trades: number;
  wins: number;
  losses: number;
  breakEven: number;
  winRate: string | null;
  net: string;
  expectancy: string | null;
  averageR: RGroup;
  small: boolean;
}

/** GET /api/statistics/breakdowns */
export interface Breakdowns {
  filter: SummaryFilter;
  groups: {
    setup: GroupRow[];
    sector: GroupRow[];
    direction: GroupRow[];
    weekday: GroupRow[];
    holding: GroupRow[];
  };
  provisional: Provisional;
}

/** GET /api/statistics/mistakes */
export interface Mistakes {
  filter: SummaryFilter;
  overall: GroupRow[];
  byRule: GroupRow[];
  byTag: GroupRow[];
  plans: GroupRow[];
  provisional: Provisional;
}

/** One exit-quality figure; moves are signed in the trade's favour (D10c-4). */
export type ExitFigure =
  | { state: 'ok'; price: string; move: string; percent: string; r: string | null }
  | { state: 'no_data' }
  | { state: 'not_yet' };

export interface ExitTrade {
  id: string;
  symbol: string;
  direction: 'long' | 'short';
  entryDate: string;
  exitDate: string;
  afterDate: string;
  countsForR: boolean;
  best: ExitFigure;
  worst: ExitFigure;
  after: ExitFigure;
  splitCheck: boolean;
}

export interface ExitAverage {
  percent: string | null;
  r: string | null;
  trades: number;
  withR: number;
  noData: number;
  notYet: number;
}

/** GET /api/statistics/exit-quality */
export interface ExitQuality {
  filter: SummaryFilter;
  trades: ExitTrade[];
  best: ExitAverage;
  worst: ExitAverage;
  after: ExitAverage;
  /** by trade; they overlap, so they need not add up to trades */
  counts: { trades: number; withData: number; noData: number; notYet: number };
  provisional: Provisional;
}
