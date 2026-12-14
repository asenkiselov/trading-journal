export interface ImportRow {
  id: string;
  number: number;
  ticker: string;
  direction: 'long' | 'short' | null;
  shares: string | null;
  entryDate: string | null;
  entryPrice: string | null;
  stop: string | null;
  estimated: boolean;
  setup: string;
  note: string;
  status: 'matched' | 'skipped' | 'unmatched' | 'unreadable';
  how: 'auto' | 'linked' | null;
  entries: string[];
  suggestions: string[];
  problem: string | null;
  skipNote: string | null;
}

export interface ImportEntry {
  tradeId: string;
  account: string;
  symbol: string;
  direction: string;
  date: string;
  quantity: string;
  price: string;
}

export interface SetupText {
  text: string;
  rows: number;
  setupId: string | null;
  noPlan: boolean;
  mapped: boolean;
}

export interface PreviewTrade {
  tradeId: string;
  symbol: string;
  entryDate: string;
  rows: number[];
  stopPrices: string[];
  setupName: string | null;
  noteText: string | null;
  stops: number;
  estimatedStops: number;
  setup: boolean;
  noPlan: boolean;
  notes: boolean;
  kept: string[];
  problems: string[];
}

export interface Report {
  trades: {
    tradeId: string;
    symbol: string;
    entryDate: string;
    rows: number[];
    workbook: string | null;
    app: string;
    difference: string | null;
    reasons: string[];
  }[];
  counts: Record<ImportRow['status'], number>;
  matchedAutomatically: string | null;
  workbookNet: string;
  appNet: string;
  withoutRow: { ref: string; symbol: string; date: string }[];
  withoutNet: number;
  rowsWithoutStop: number[];
  historyFrom: string | null;
}

export type ImportState =
  | { uploaded: false }
  | {
      uploaded: true;
      /** said once, in the answer to an upload */
      warnings: string[];
      rows: ImportRow[];
      entries: Record<string, ImportEntry>;
      setupTexts: SetupText[];
      preview: { changes: number; token: string; trades: PreviewTrade[] };
      report: Report;
    };

export type Imported = Extract<ImportState, { uploaded: true }>;
