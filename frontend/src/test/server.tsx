/** A stand-in for the app's API in screen tests. All data here is made up. */
import { vi } from 'vitest';
import type { FillView, Setup, Status, Totals, Tranche, TradeDetail } from '@/types';

type Reply = [status: number, body?: unknown];
type Replies = Record<string, Reply | Reply[]>;

/** One reply per "METHOD /path"; a list is used up in order, its last repeating. */
export function server(replies: Replies) {
  const calls: { method: string; path: string; body: unknown }[] = [];
  vi.stubGlobal('fetch', async (path: string, init?: RequestInit) => {
    const method = init?.method ?? 'GET';
    // a screenshot is sent as the file itself, everything else as JSON
    const sent = typeof init?.body === 'string' ? JSON.parse(init.body) : (init?.body ?? undefined);
    calls.push({ method, path, body: sent });
    const found = replies[`${method} ${path}`] ?? ([404, { detail: 'Not found.' }] as Reply);
    const queued = Array.isArray(found[0]) ? (found as Reply[]) : [found as Reply];
    const [status, body] = queued.length > 1 ? queued.shift()! : queued[0];
    return new Response(status === 204 ? null : JSON.stringify(body), { status });
  });
  return {
    calls,
    sent: (method: string) => calls.filter((c) => c.method === method),
  };
}

export const setup = (over: Partial<Setup> = {}): Setup => ({
  id: 's1',
  name: 'Breakout',
  retired: false,
  ...over,
});

export const tranche = (over: Partial<Tranche> = {}): Tranche => ({
  id: 'tr1',
  key: 'o1',
  quantity: '10',
  openQuantity: '0',
  avgEntry: '50',
  gross: '20.00',
  fees: '2.00',
  net: '18.00',
  risk: null,
  r: null,
  originalStop: null,
  currentStop: null,
  stopConfirmed: false,
  estimated: false,
  stops: [],
  fillIds: ['f1'],
  entries: [{ fillId: 'f1', quantity: '10' }],
  ...over,
});

export const fill = (over: Partial<FillView> = {}): FillView => ({
  id: 'f1',
  symbol: 'AAA',
  instrumentType: 'STK',
  side: 'buy',
  quantity: '10',
  price: '50',
  commission: '1',
  executedAt: '2024-03-04T15:00:00+00:00',
  source: 'synced',
  original: {
    quantity: '10',
    price: '50',
    commission: '1',
    executedAt: '2024-03-04T15:00:00+00:00',
  },
  adjustments: [],
  ...over,
});

export const trade = (over: Partial<TradeDetail> = {}): TradeDetail => ({
  id: 't1',
  broker: 'test',
  account: 'A1',
  symbol: 'AAA',
  direction: 'long',
  status: 'closed',
  needsReview: true,
  setup: null,
  noPlan: false,
  entryDate: '2024-03-04',
  exitDate: '2024-03-06',
  holdDays: 2,
  quantity: '10',
  openQuantity: '0',
  avgEntry: '50',
  avgExit: '52',
  gross: '20.00',
  fees: '2.00',
  net: '18.00',
  risk: null,
  r: null,
  pnlPercent: '0.04',
  cost: '500.00',
  netPercent: '0.036',
  notes: '',
  mistakeTags: [],
  changedSinceReview: false,
  result: 'win',
  error: null,
  conflict: null,
  voidReason: null,
  exitReasonId: null,
  exitReason: null,
  mistakeTagIds: [],
  lesson: '',
  screenshots: [],
  tranches: [tranche()],
  fills: [fill()],
  ...over,
});

export const totals = (over: Partial<Totals> = {}): Totals => ({
  closed: 0,
  net: '0.00',
  winRate: null,
  winLossRatio: null,
  ...over,
});

/** The trade list as the server answers it. */
export const listed = (items: unknown[] = [], over: Record<string, unknown> = {}) =>
  [200, { items, notScored: [], totals: totals(), ...over }] as [number, unknown];

export const status = (over: Partial<Status> = {}): Status => ({
  connected: true,
  lastSuccess: '2024-03-05T08:00:00+00:00',
  lastFinished: '2024-03-05T08:00:00+00:00',
  lastStarted: '2024-03-05T07:59:00+00:00',
  periodFrom: '2024-03-01',
  periodTo: '2024-03-04',
  counts: { newFills: 2, cashItems: 0 },
  lastError: null,
  warnings: {
    positions: [],
    unassignedFees: [],
    possibleDuplicates: [],
    hiddenTrades: [],
    skipped: [],
    token: null,
  },
  ...over,
});
