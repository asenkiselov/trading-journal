export type AnalysisFile = { id: string; name: string; contentType: string; size: number };

export type VersionSummary = {
  number: number;
  date: string;
  verdict: string | null;
  title: string;
  author: string;
  createdAt: string;
  files: AnalysisFile[];
};

export type AnalysisItem = {
  id: string;
  key: string | null;
  subject: 'ticker' | 'market';
  symbol: string | null;
  type: string;
  period: 'daily' | 'weekly' | null;
  planId: string | null;
  tradeId: string | null;
  versions: number;
  author: string;
  newTicker: boolean;
  /** false for a market update another user shared */
  mine: boolean;
  shared: boolean;
  sharedBy: string | null;
  latest: VersionSummary;
};

export type AnalysisVersion = VersionSummary & {
  /** stored text an author wrote: shown through SafeMarkdown only */
  markdown: string;
  blocks: MarketBlocks | null;
  shareProposed: boolean;
};

export type AnalysisDetail = Omit<AnalysisItem, 'versions'> & {
  versions: AnalysisVersion[];
  count: number;
  note: string;
};

export type AnalysisList = { items: AnalysisItem[]; note: string };

/** The drawn parts of a market update (D8bc-1); numbers arrive as text. */
export type MarketBlocks = {
  gate?: {
    status: 'RED' | 'YELLOW' | 'GREEN';
    weeks?: number;
    toYellow?: string;
    toGreen?: string;
  };
  indexes?: {
    symbol: string;
    close: string;
    average50: string;
    slope: 'rising' | 'flat' | 'falling';
    /** worked out by the app: percent from the 50-day average */
    distance?: string;
  }[];
  state?: {
    distribution?: 'NONE' | 'LIGHT' | 'HEAVY' | 'SEVERE';
    distributionDays?: number;
    rallyDay?: number;
    followThrough?: string;
    exposure?: string;
  };
  days?: { date: string; note?: string; moves: { symbol: string; change: string }[] }[];
  sectors?: { name: string; change: string; mark: 'long' | 'short' | 'none' }[];
  events?: { date: string; what: string; importance: 'high' | 'medium' | 'low' }[];
};
