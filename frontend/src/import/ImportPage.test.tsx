import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { server } from '@/test/server';
import type { Imported } from './types';
import { ImportPage } from './ImportPage';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const row = (over = {}) => ({
  id: 'r1',
  number: 4,
  ticker: 'AAA',
  direction: 'long' as const,
  shares: '10',
  entryDate: '2024-03-04',
  entryPrice: '50',
  stop: '45',
  estimated: false,
  setup: 'breakout',
  note: '<img src=x>',
  status: 'matched' as const,
  how: 'auto' as const,
  entries: ['A1|AAA|o1'],
  suggestions: [],
  problem: null,
  skipNote: null,
  ...over,
});

const entry = {
  tradeId: 't1',
  account: 'A1',
  symbol: 'AAA',
  direction: 'long',
  quantity: '10',
  price: '50',
};

const state = (over: Partial<Imported> = {}): Imported => ({
  uploaded: true,
  warnings: [],
  rows: [
    row(),
    row({ id: 'r2', number: 5, status: 'unmatched', how: null, entries: [], suggestions: ['e2'] }),
    row({ id: 'r3', number: 6, status: 'unreadable', entries: [], problem: 'no shares' }),
  ],
  entries: {
    'A1|AAA|o1': { ...entry, date: '2024-03-04' },
    e2: { ...entry, date: '2024-03-05' },
  },
  setupTexts: [{ text: 'breakout', rows: 3, setupId: null, noPlan: false, mapped: false }],
  preview: {
    changes: 2,
    token: 'abc',
    trades: [
      {
        tradeId: 't1',
        symbol: 'AAA',
        entryDate: '2024-03-04',
        rows: [4],
        stopPrices: ['45'],
        setupName: 'Mine',
        noteText: 'the note to add',
        stops: 1,
        estimatedStops: 1,
        setup: true,
        noPlan: false,
        notes: false,
        kept: ['notes'],
        problems: ['Row 4: something to look at.'],
      },
    ],
  },
  report: {
    trades: [
      {
        tradeId: 't1',
        symbol: 'AAA',
        entryDate: '2024-03-04',
        rows: [4],
        workbook: '88.00',
        app: '98.00',
        difference: '10.00',
        reasons: ['commission differs by -10.00'],
      },
    ],
    counts: { matched: 1, skipped: 0, unmatched: 1, unreadable: 1 },
    matchedAutomatically: '0.3333',
    workbookNet: '88.00',
    appNet: '98.00',
    withoutRow: [{ ref: 'x', symbol: 'ZZZ', date: '2024-03-06' }],
    historyFrom: '2024-03-01',
    withoutNet: 0,
    rowsWithoutStop: [],
  },
  ...over,
});

const replies = (over = {}) => ({
  'GET /api/import': [200, state(over)] as [number, unknown],
  'GET /api/setups': [200, { items: [{ id: 's1', name: 'Mine', retired: false }] }] as [
    number,
    unknown,
  ],
});

test('offers a file before anything was uploaded, and sends it', async () => {
  const calls = server({
    ...replies(),
    'GET /api/import': [200, { uploaded: false }],
    'POST /api/import/workbook': [200, state()],
  });
  render(<ImportPage />);
  const file = new File(['x'], 'log.xlsx');
  fireEvent.change(await screen.findByTestId('import-file'), { target: { files: [file] } });
  await screen.findByTestId('import-preview');
  expect(calls.sent('POST')[0].path).toBe('/api/import/workbook');
});

test('shows what needs a decision, the preview and the report', async () => {
  server(replies());
  const { container } = render(<ImportPage />);
  const open = await screen.findByTestId('import-unmatched');
  expect(open.textContent).toContain('Row 5');
  expect(screen.getByTestId('import-unreadable').textContent).toContain('no shares');
  expect(screen.getByTestId('import-preview').textContent).toContain('1 stop (1 estimated)');
  expect(screen.getByTestId('import-preview').textContent).toContain('keeps your notes');
  expect(screen.getByTestId('import-report').textContent).toContain('commission differs by -10.00');
  expect(screen.getByTestId('import-without-row').textContent).toContain('ZZZ');
  expect(container.querySelector('img')).toBeNull();
});

test('maps a setup text, also to a new setup', async () => {
  const calls = server({
    ...replies(),
    'POST /api/setups': [201, { id: 's2', name: 'breakout', retired: false }],
    'PUT /api/import/setup-map': [200, state()],
  });
  render(<ImportPage />);
  const choice = await screen.findByRole('combobox', { name: 'Meaning of “breakout”' });
  await within(choice).findByRole('option', { name: 'Mine' });
  fireEvent.change(choice, { target: { value: 'none' } });
  await waitFor(() =>
    expect(calls.sent('PUT')[0].body).toEqual({ text: 'breakout', setupId: null, noPlan: true }),
  );
  fireEvent.change(choice, { target: { value: 'new' } });
  await waitFor(() => expect(calls.sent('PUT')).toHaveLength(2));
  expect(calls.sent('POST')[0].body).toEqual({ name: 'breakout' });
  expect(calls.sent('PUT')[1].body).toEqual({ text: 'breakout', setupId: 's2', noPlan: false });
});

test('links a row to an entry, or skips it with a note', async () => {
  const calls = server({ ...replies(), 'PUT /api/import/rows/r2': [200, state()] });
  render(<ImportPage />);
  const open = await screen.findByTestId('import-unmatched');
  fireEvent.click(within(open).getByTestId('import-link'));
  await waitFor(() =>
    expect(calls.sent('PUT')[0].body).toEqual({ decision: 'link', entries: ['e2'] }),
  );
  fireEvent.change(within(open).getByTestId('import-skip-note'), { target: { value: 'paper' } });
  fireEvent.click(within(open).getByTestId('import-skip'));
  await waitFor(() =>
    expect(calls.sent('PUT')[1].body).toEqual({ decision: 'skip', note: 'paper' }),
  );
});

test('applies only after confirmation, and not while a text is unmapped', async () => {
  server(replies());
  render(<ImportPage />);
  expect(((await screen.findByTestId('import-apply')) as HTMLButtonElement).disabled).toBe(true);
  cleanup();
  const mapped = { setupTexts: [{ ...state().setupTexts[0], noPlan: true, mapped: true }] };
  const calls = server({ ...replies(mapped), 'POST /api/import/apply': [200, state(mapped)] });
  render(<ImportPage />);
  fireEvent.click(await screen.findByTestId('import-apply'));
  expect(calls.sent('POST')).toHaveLength(0);
  expect(screen.getByTestId('import-confirm-modal').textContent).toContain('1 trade');
  fireEvent.click(screen.getByTestId('import-confirm-save'));
  await waitFor(() => expect(calls.sent('POST')[0].body).toEqual({ token: 'abc' }));
});

test('shows the values, and a row matched by itself can be changed', async () => {
  const calls = server({ ...replies(), 'PUT /api/import/rows/r1': [200, state()] });
  render(<ImportPage />);
  const preview = (await screen.findByTestId('import-preview')).textContent!;
  for (const value of ['row 4', '1 stop (1 estimated) at 45', 'setup Mine', 'the note to add'])
    expect(preview).toContain(value);
  const matched = screen.getByTestId('import-matched');
  expect(matched.textContent).toContain('Row 4');
  fireEvent.change(within(matched).getByTestId('import-skip-note'), { target: { value: 'wrong' } });
  fireEvent.click(within(matched).getByTestId('import-skip'));
  await waitFor(() =>
    expect(calls.sent('PUT')[0].body).toEqual({ decision: 'skip', note: 'wrong' }),
  );
});

test('the account is named when a symbol is in two', async () => {
  const entries = {
    e2: { ...entry, date: '2024-03-05' },
    e3: { ...entry, account: 'B2', date: '2024-03-05' },
  };
  server(replies({ entries }));
  render(<ImportPage />);
  const open = await screen.findByTestId('import-unmatched');
  expect(within(open).getByTestId('import-entry').textContent).toContain('B2');
  expect(within(open).getByTestId('import-by-hand')).toBeTruthy();
});

test('Link offers what a matched row already has, not the earliest entry', async () => {
  const entries = {
    early: { ...entry, date: '2024-03-01' },
    'A1|AAA|o1': { ...entry, date: '2024-03-04' },
  };
  const calls = server({ ...replies({ entries }), 'PUT /api/import/rows/r1': [200, state()] });
  render(<ImportPage />);
  const matched = await screen.findByTestId('import-matched');
  fireEvent.click(within(matched).getByTestId('import-link'));
  await waitFor(() =>
    expect(calls.sent('PUT')[0].body).toEqual({ decision: 'link', entries: ['A1|AAA|o1'] }),
  );
});

test('says when choices could not be carried over', async () => {
  server(replies({ warnings: ['Your link was not carried over.'] }));
  render(<ImportPage />);
  expect((await screen.findByTestId('import-warnings')).textContent).toContain('not carried over');
});

test('the file picker looks like an outlined button', async () => {
  server({ ...replies(), 'GET /api/import': [200, { uploaded: false }] });
  render(<ImportPage />);
  expect((await screen.findByTestId('import-file')).className).toContain('file:border');
});
