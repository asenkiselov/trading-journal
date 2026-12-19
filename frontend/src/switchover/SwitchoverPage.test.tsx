import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { server } from '@/test/server';
import { SwitchoverPage } from './SwitchoverPage';
import type { Check, Compared } from './types';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

// all figures made up
const side = (net: string, trades = 1) => ({ trades, wins: 1, losses: 0, breakEven: 0, net });
const compared = (over: Partial<Compared> = {}): Compared => ({
  workbook: side('98.00'),
  app: side('98.00'),
  difference: { trades: 0, net: '0.00' },
  agrees: true,
  tradesDiffer: [],
  rowsWithoutTrade: [],
  tradesWithoutRow: [],
  merged: [],
  ...over,
});
const differing = compared({
  workbook: side('-50.00'),
  app: side('-52.00'),
  difference: { trades: 0, net: '-2.00' },
  agrees: false,
  tradesDiffer: [
    {
      tradeId: 't2',
      symbol: 'BBB',
      workbook: '-50.00',
      app: '-52.00',
      difference: '-2.00',
      reasons: ['net differs', 'commission differs by -2.00'],
    },
  ],
  rowsWithoutTrade: [{ number: 6, ticker: 'CCC', net: '10.00' }],
});
const readiness = [
  { key: 'accepted', state: 'missing' as const, text: 'The check has not been accepted yet.' },
  { key: 'backup', state: 'ok' as const, text: 'A backup worked in the last 2 days.' },
  { key: 'sync', state: 'attention' as const, text: 'The last sync failed; see the Sync screen.' },
];
const check = (over: Partial<Check> = {}): Check => ({
  uploaded: true,
  months: [
    { month: '2024-04', ...differing },
    { month: '2024-03', ...compared() },
  ],
  overall: differing,
  leftOut: {
    skipped: 1,
    unreadable: 0,
    open: 2,
    withoutNet: 0,
    withoutFinalDate: 0,
    finalDateUnreadable: 0,
    appOutsidePeriod: 0,
  },
  acceptance: null,
  readiness,
  ...over,
});

test('shows each readiness check with its state in words', async () => {
  server({ 'GET /api/import/check': [200, check()] });
  render(<SwitchoverPage />);
  const items = await screen.findAllByTestId('switchover-check');
  expect(items.map((i) => i.textContent)).toEqual([
    'Not yet: The check has not been accepted yet.',
    'Ready: A backup worked in the last 2 days.',
    'Look at this: The last sync failed; see the Sync screen.',
  ]);
});

test('a month that differs opens to what differs; an agreeing month says so', async () => {
  server({ 'GET /api/import/check': [200, check()] });
  render(<SwitchoverPage />);
  const [april, march] = await screen.findAllByTestId('switchover-month');
  expect(march.textContent).toContain('Agrees');
  expect(april.textContent).toContain('-2.00');
  fireEvent.click(within(april).getByText(/what differs/i));
  expect(april.textContent).toContain('BBB');
  expect(april.textContent).toContain('commission differs by -2.00');
  expect(april.textContent).toContain('Row 6 CCC');
  expect(screen.getByTestId('switchover-left-out').textContent).toContain('2 open');
});

test('accepting shows what will be recorded and sends the note', async () => {
  const accepted = {
    id: 'a1',
    acceptedAt: '2026-12-16T10:00:00+00:00',
    workbookNet: '-50.00',
    appNet: '-52.00',
    counts: { workbook: side('-50.00'), app: side('-52.00') },
    openDifferences: 2,
    note: 'checked',
    current: true,
  };
  const calls = server({
    'GET /api/import/check': [
      [200, check()],
      [200, check({ acceptance: accepted })],
    ],
    'POST /api/import/accept': [201, accepted],
  });
  render(<SwitchoverPage />);
  const form = await screen.findByTestId('switchover-accept');
  expect(form.textContent).toContain('2 open differences');
  fireEvent.change(within(form).getByLabelText(/note/i), { target: { value: 'checked' } });
  fireEvent.click(within(form).getByRole('button', { name: /accept/i }));
  expect((await screen.findByTestId('switchover-accepted')).textContent).toContain('for this file');
  expect(calls.sent('POST')[0].body).toEqual({ note: 'checked' });
});

test('an acceptance for an earlier file says so', async () => {
  const earlier = {
    id: 'a1',
    acceptedAt: '2026-12-16T10:00:00+00:00',
    workbookNet: '1.00',
    appNet: '1.00',
    counts: { workbook: side('1.00'), app: side('1.00') },
    openDifferences: 0,
    note: '',
    current: false,
  };
  server({ 'GET /api/import/check': [200, check({ acceptance: earlier })] });
  render(<SwitchoverPage />);
  expect((await screen.findByTestId('switchover-accepted')).textContent).toContain('earlier file');
});

test('asks for the workbook again when rows lack final dates, and when none is uploaded', async () => {
  const left = { ...check().leftOut!, withoutFinalDate: 3 };
  server({ 'GET /api/import/check': [200, check({ leftOut: left })] });
  render(<SwitchoverPage />);
  expect((await screen.findByTestId('switchover-upload-again')).textContent).toContain('3 rows');
  cleanup();
  server({ 'GET /api/import/check': [200, { uploaded: false, acceptance: null, readiness }] });
  render(<SwitchoverPage />);
  expect((await screen.findByTestId('switchover-no-upload')).textContent).toContain('Import');
});

test('the answer leads the screen: how many checks are ready, and what needs a look', async () => {
  server({ 'GET /api/import/check': [200, check()] });
  render(<SwitchoverPage />);
  const headline = await screen.findByTestId('switchover-headline');
  expect(headline.textContent).toBe('1 of 3 checks ready. 1 needs a look.');
  expect(headline.className).toContain('text-3xl');
  expect(screen.getByRole('region', { name: 'Month by month table' }).className).toContain(
    'bg-card',
  );
});
