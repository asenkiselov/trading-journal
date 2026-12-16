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
  shared: boolean;
  latest: VersionSummary;
};

export type AnalysisVersion = VersionSummary & {
  /** stored text an author wrote: shown through SafeMarkdown only */
  markdown: string;
  blocks: Record<string, unknown> | null;
  shareProposed: boolean;
};

export type AnalysisDetail = Omit<AnalysisItem, 'versions'> & {
  versions: AnalysisVersion[];
  count: number;
  note: string;
};

export type AnalysisList = { items: AnalysisItem[]; note: string };
