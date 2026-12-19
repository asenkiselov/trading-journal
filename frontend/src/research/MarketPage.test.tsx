import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { listed, server } from '@/test/server';
import { MarketPage } from './MarketPage';
import type { AnalysisDetail, AnalysisItem } from './types';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const WEEKLY = '/api/analyses?subject=market&period=weekly';
const DAILY = '/api/analyses?subject=market&period=daily';
const OPEN = '/api/trades?status=open';

const item = (over: Partial<AnalysisItem> = {}): AnalysisItem => ({
  id: 'w2',
  key: 'market:weekly:2024-01-12',
  subject: 'market',
  symbol: null,
  type: 'market',
  period: 'weekly',
  planId: null,
  tradeId: null,
  versions: 1,
  author: 'agent:desk',
  newTicker: false,
  mine: true,
  shared: false,
  sharedBy: null,
  latest: {
    number: 1,
    date: '2024-01-12',
    verdict: null,
    title: 'Made-up week two',
    author: 'agent:desk',
    createdAt: '2024-01-12T21:00:00+00:00',
    files: [],
  },
  ...over,
});

const detail = (
  from: AnalysisItem,
  over: Partial<AnalysisDetail['versions'][0]> = {},
): AnalysisDetail => ({
  ...from,
  count: 1,
  note: 'Stored content',
  versions: [
    {
      ...from.latest,
      markdown: '## What happened\n\nMade-up text.',
      blocks: { gate: { status: 'RED', weeks: 2 } },
      shareProposed: false,
      ...over,
    },
  ],
});

const newest = item();
const older = item({
  id: 'w1',
  latest: { ...newest.latest, date: '2024-01-05', title: 'Made-up week one' },
});

function world(extra: Record<string, [number, unknown] | [number, unknown][]> = {}) {
  return server({
    [`GET ${WEEKLY}`]: [200, { items: [newest, older], note: '' }],
    'GET /api/analyses/w2': [200, detail(newest)],
    'GET /api/analyses/w1': [200, detail(older, { markdown: 'the older text', blocks: null })],
    [`GET ${OPEN}`]: listed([]),
    ...extra,
  });
}

test('the newest weekly update is open, with its blocks and text, and older ones listed', async () => {
  world();
  render(<MarketPage />);
  expect(await screen.findByTestId('market-gate')).toBeTruthy();
  const shown = screen.getByTestId('market-update');
  expect(within(shown).getByRole('heading', { name: 'Made-up week two' })).toBeTruthy();
  // the Markdown is loaded when first shown
  await waitFor(() => expect(shown.textContent).toContain('Made-up text.'));
  const rows = screen.getAllByTestId('market-list-row');
  expect(rows).toHaveLength(1);
  fireEvent.click(within(rows[0]).getByRole('button'));
  await waitFor(() =>
    expect(screen.getByTestId('market-update').textContent).toContain('the older text'),
  );
});

test('the switch shows daily updates', async () => {
  world({ [`GET ${DAILY}`]: [200, { items: [], note: '' }] });
  render(<MarketPage />);
  await screen.findByTestId('market-gate');
  const daily = screen.getByRole('button', { name: 'Daily' });
  fireEvent.click(daily);
  expect(daily.getAttribute('aria-pressed')).toBe('true');
  expect(await screen.findByTestId('market-empty')).toBeTruthy();
});

test('the owner shares an update the agent proposed, after a warning, and can stop', async () => {
  const proposed = detail(newest, { shareProposed: true });
  const calls = world({
    'GET /api/analyses/w2': [
      [200, proposed],
      [200, { ...proposed, shared: true, sharedBy: 'ann' }],
    ],
    'POST /api/analyses/w2/share': [200, { ...newest, shared: true, sharedBy: 'ann' }],
  });
  render(<MarketPage />);
  const note = await screen.findByTestId('market-share-proposed');
  expect(note.textContent).toContain('nothing personal');
  fireEvent.click(screen.getByTestId('market-share'));
  await waitFor(() =>
    expect(calls.sent('POST').map((c) => c.path)).toEqual(['/api/analyses/w2/share']),
  );
  expect(await screen.findByTestId('market-unshare')).toBeTruthy();
});

test('another user’s shared update is labelled and has no actions', async () => {
  const theirs = item({ mine: false, shared: true, sharedBy: 'bob' });
  world({
    [`GET ${WEEKLY}`]: [200, { items: [theirs], note: '' }],
    'GET /api/analyses/w2': [200, detail(theirs)],
  });
  render(<MarketPage />);
  expect((await screen.findByTestId('market-shared-by')).textContent).toContain('shared by bob');
  expect(screen.queryByTestId('market-share')).toBeNull();
  expect(screen.queryByTestId('market-unshare')).toBeNull();
});

test('open positions come from the viewer’s own journal, checked against the gate', async () => {
  world({
    [`GET ${OPEN}`]: listed([
      { id: 't1', symbol: 'AAA', direction: 'long', status: 'open', entryDate: '2024-01-02' },
      { id: 't2', symbol: 'BBB', direction: 'short', status: 'open', entryDate: '2024-01-03' },
    ]),
  });
  render(<MarketPage />);
  const rows = await screen.findAllByTestId('market-position');
  expect(rows[0].textContent).toContain('AAA');
  expect(rows[0].textContent).toContain('long against a RED gate');
  expect(rows[1].textContent).not.toContain('against');
  expect(within(rows[0]).getByRole('link').getAttribute('href')).toBe('#/trades/t1');
});

test('says when there is nothing and shows a failure', async () => {
  server({ [`GET ${WEEKLY}`]: [200, { items: [], note: '' }], [`GET ${OPEN}`]: listed([]) });
  render(<MarketPage />);
  expect(await screen.findByTestId('market-empty')).toBeTruthy();
  cleanup();
  server({ [`GET ${WEEKLY}`]: [500, { detail: 'Broken.' }], [`GET ${OPEN}`]: listed([]) });
  render(<MarketPage />);
  expect(await screen.findByTestId('market-error')).toBeTruthy();
});

test('the market list can be searched; nothing found is said', async () => {
  world({
    [`GET ${WEEKLY}&q=breadth`]: [200, { items: [older], note: '' }],
    [`GET ${WEEKLY}&q=nowhere`]: [200, { items: [], note: '' }],
  });
  render(<MarketPage />);
  await screen.findByTestId('market-gate');
  const box = screen.getByRole('searchbox', { name: 'Search market updates' });
  fireEvent.change(box, { target: { value: 'breadth' } });
  fireEvent.submit(box);
  await waitFor(() =>
    expect(screen.getByTestId('market-update').textContent).toContain('the older text'),
  );
  fireEvent.change(box, { target: { value: 'nowhere' } });
  fireEvent.submit(box);
  expect((await screen.findByTestId('research-search-empty')).textContent).toBe(
    'Nothing found for “nowhere”.',
  );
  expect(screen.queryByTestId('market-empty')).toBeNull();
});

test('the title matches the other screens, the period is a row of tabs, the gate label is in plain case', async () => {
  world();
  render(<MarketPage />);
  await screen.findByTestId('market-gate');
  expect(screen.getByRole('heading', { level: 2, name: 'Market' })).toBeTruthy();
  expect(screen.getByRole('button', { name: 'Weekly' }).className).toContain('border-accent');
  expect(screen.getByTestId('market-gate').textContent).toContain('Index gate');
  expect(screen.getByTestId('market-gate').textContent).not.toContain('INDEX GATE');
});
