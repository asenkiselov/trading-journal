export type AgentKey = {
  id: string;
  name: string;
  author: string;
  prefix: string;
  /** the Keychain item that holds the key; the key itself is never sent to the screens */
  item: string | null;
  createdAt: string;
  lastUsedAt: string | null;
  revokedAt: string | null;
};

export type EntryField =
  'setup' | 'stop' | 'exitReason' | 'mistakeTags' | 'lesson' | 'notes' | 'sector';

export type AgentEntry = {
  id: string;
  tradeId: string | null;
  symbol: string | null;
  field: EntryField;
  value: Record<string, unknown>;
  author: string;
  createdAt: string;
  state: 'pending' | 'confirmed' | 'replaced' | 'rejected' | 'stale';
  decidedAt: string | null;
  decidedBy: string | null;
  trade?: { id: string; symbol: string; direction: string } | null;
};

export type AgentEntryList = { items: AgentEntry[]; pending: number };

export const FIELD_NAMES: Record<EntryField, string> = {
  setup: 'Setup',
  stop: 'Original stop',
  exitReason: 'Exit reason',
  mistakeTags: 'Mistake tags',
  lesson: 'Lesson',
  notes: 'Notes',
  sector: 'Sector',
};

/** One write an agent sent (API-P1-003): GET /api/agent-activity. */
export interface ActivityRow {
  at: string;
  key: string;
  method: string;
  route: string;
  status: number;
  recordId: string | null;
}

export interface ActivityPage {
  items: ActivityRow[];
  next: number | null;
  keys: string[];
}
