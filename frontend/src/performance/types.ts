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
