/** One tier's limits as text; null is a limit that is not set. Percentages are "12.5" for 12.5%. */
export type Tier = {
  riskPerTrade: string | null;
  newTradesPerDay: string | null;
  openPositions: string | null;
  positionsPerSector: string | null;
  totalOpenRisk: string | null;
  stopDistance: string | null;
  positionSize: string | null;
  lossPerDay: string | null;
  lossPerWeek: string | null;
  lossPerMonth: string | null;
};
export type TierName = 'drawdown' | 'normal';

export type LimitValues = { active: TierName; drawdown: Tier; normal: Tier };
export type SavedLimits = LimitValues & { id: string; savedAt: string };

export type Ban = {
  id: string;
  symbol: string;
  fromDate: string;
  untilDate: string;
  reason: string;
  savedAt: string;
  endedAt: string | null;
  status: 'current' | 'upcoming' | 'ended';
};

export type TickerSector = { symbol: string; sector: string | null };

export type RulesState = {
  /** null until limits are saved for the first time */
  limits: SavedLimits | null;
  bans: Ban[];
  sectors: TickerSector[];
};
