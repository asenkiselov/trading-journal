import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { server } from '@/test/server';
import { LimitsPage } from './LimitsPage';
import type { Ban, RulesState, Tier } from './types';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const tier = (over: Partial<Tier> = {}): Tier => ({
  riskPerTrade: null,
  newTradesPerDay: null,
  openPositions: null,
  positionsPerSector: null,
  totalOpenRisk: null,
  stopDistance: null,
  positionSize: null,
  lossPerDay: null,
  lossPerWeek: null,
  lossPerMonth: null,
  ...over,
});

const ban = (over: Partial<Ban> = {}): Ban => ({
  id: 'b1',
  symbol: 'AAA',
  fromDate: '2024-03-04',
  untilDate: '2024-03-08',
  reason: '<img src=x>',
  savedAt: '2024-03-04T15:00:00+00:00',
  endedAt: null,
  status: 'current',
  ...over,
});

const state = (over: Partial<RulesState> = {}): RulesState => ({
  limits: {
    id: 'l1',
    active: 'drawdown',
    savedAt: '2024-03-04T15:00:00+00:00',
    drawdown: tier({ riskPerTrade: '0.75', openPositions: '4' }),
    normal: tier({ riskPerTrade: '1.5' }),
  },
  bans: [],
  sectors: [],
  ...over,
});

const reply = (over: Partial<RulesState> = {}) => ({
  'GET /api/rules': [200, state(over)] as [number, unknown],
});
const box = (id: string) => screen.getByTestId(id) as HTMLInputElement;
const type = (id: string, value: string) => fireEvent.change(box(id), { target: { value } });

test('shows both tiers, which is active and since when', async () => {
  server(reply());
  render(<LimitsPage />);
  const saved = (await screen.findByTestId('limits-saved')).textContent!;
  expect(saved).toContain('Drawdown');
  expect(saved).toContain('2024-03-04 10:00 ET');
  expect(box('limits-drawdown-risk-per-trade').value).toBe('0.75');
  expect(box('limits-drawdown-open-positions').value).toBe('4');
  expect(box('limits-drawdown-position-size').value).toBe('');
  expect(box('limits-normal-risk-per-trade').value).toBe('1.5');
  expect(box('limits-active-drawdown').checked).toBe(true);
});

test('says when limits are not set yet, and fills in nothing', async () => {
  server(reply({ limits: null }));
  render(<LimitsPage />);
  expect((await screen.findByTestId('limits-saved')).textContent).toContain('not set yet');
  for (const input of screen.getAllByRole('textbox'))
    expect((input as HTMLInputElement).value).toBe('');
  expect(box('limits-active-drawdown').checked).toBe(false);
  expect(box('limits-active-normal').checked).toBe(false);
});

test('saving sends both tiers as text and says it counts from now', async () => {
  const after = state();
  after.limits = { ...after.limits!, id: 'l2', active: 'normal' };
  const calls = server({ ...reply(), 'POST /api/rules/limits': [201, after] });
  render(<LimitsPage />);
  await screen.findByTestId('limits-saved');
  expect(screen.getByTestId('limits-from-now').textContent).toContain('not for earlier trades');
  fireEvent.click(box('limits-active-normal'));
  type('limits-drawdown-open-positions', '');
  type('limits-drawdown-risk-per-trade', ' 0.8 ');
  fireEvent.click(screen.getByTestId('limits-save'));
  expect((await screen.findByTestId('limits-done')).textContent).toContain('from now');
  expect(calls.sent('POST')[0].body).toEqual({
    basedOn: 'l1',
    active: 'normal',
    drawdown: tier({ riskPerTrade: '0.8' }),
    normal: tier({ riskPerTrade: '1.5' }),
  });
  expect(screen.getByTestId('limits-saved').textContent).toContain('Normal');
});

test('the first save needs a tier to be picked', async () => {
  const calls = server({ ...reply({ limits: null }), 'POST /api/rules/limits': [201, state()] });
  render(<LimitsPage />);
  await screen.findByTestId('limits-saved');
  fireEvent.click(screen.getByTestId('limits-save'));
  expect((await screen.findByTestId('limits-error')).textContent).toContain('Choose');
  expect(calls.sent('POST')).toHaveLength(0);
  fireEvent.click(box('limits-active-drawdown'));
  fireEvent.click(screen.getByTestId('limits-save'));
  await waitFor(() => expect(calls.sent('POST')).toHaveLength(1));
  expect((calls.sent('POST')[0].body as { basedOn: null }).basedOn).toBeNull();
});

test('an unusable value is named at its box and not sent', async () => {
  const calls = server(reply());
  render(<LimitsPage />);
  await screen.findByTestId('limits-saved');
  for (const value of ['101', '-1', '0,3', 'abc']) {
    type('limits-drawdown-risk-per-trade', value);
    fireEvent.click(screen.getByTestId('limits-save'));
    expect(box('limits-drawdown-risk-per-trade').getAttribute('aria-invalid')).toBe('true');
  }
  type('limits-drawdown-risk-per-trade', '100');
  type('limits-normal-open-positions', '3.5');
  fireEvent.click(screen.getByTestId('limits-save'));
  expect(box('limits-drawdown-risk-per-trade').getAttribute('aria-invalid')).toBeNull();
  const wrong = box('limits-normal-open-positions');
  const message = document.getElementById(wrong.getAttribute('aria-describedby')!);
  expect(message!.textContent).toContain('whole number');
  expect(calls.sent('POST')).toHaveLength(0);
});

test('a refusal is shown and what was typed stays', async () => {
  server({ ...reply(), 'POST /api/rules/limits': [409, { detail: 'Changed elsewhere.' }] });
  render(<LimitsPage />);
  await screen.findByTestId('limits-saved');
  type('limits-drawdown-risk-per-trade', '0.9');
  fireEvent.click(screen.getByTestId('limits-save'));
  expect((await screen.findByTestId('limits-error')).textContent).toContain('Changed elsewhere.');
  expect(box('limits-drawdown-risk-per-trade').value).toBe('0.9');
});

test('lists bans as current or ended, and ends only a running one', async () => {
  const calls = server({
    ...reply({ bans: [ban(), ban({ id: 'b2', symbol: 'BBB', status: 'ended' })] }),
    'POST /api/rules/bans/b1/end': [200, state({ bans: [ban({ status: 'ended' })] })],
  });
  render(<LimitsPage />);
  const rows = await screen.findAllByTestId('limits-ban-row');
  expect(rows.map((r) => within(r).getByTestId('limits-ban-status').textContent)).toEqual([
    'Current',
    'Ended',
  ]);
  expect(rows[0].textContent).toContain('<img src=x>');
  expect(screen.getAllByTestId('limits-ban-end')).toHaveLength(1);
  type('limits-drawdown-risk-per-trade', '0.9');
  fireEvent.click(screen.getByTestId('limits-ban-end'));
  await waitFor(() => expect(screen.queryByTestId('limits-ban-end')).toBeNull());
  expect(calls.sent('POST')).toHaveLength(1);
  // limits being typed are not lost by a change elsewhere on the page
  expect(box('limits-drawdown-risk-per-trade').value).toBe('0.9');
});

test('adds a ban, showing why it was refused', async () => {
  const calls = server({
    ...reply(),
    'POST /api/rules/bans': [
      [422, { detail: [] }],
      [201, state({ bans: [ban()] })],
    ],
  });
  render(<LimitsPage />);
  type((await screen.findByTestId('limits-ban-symbol')).dataset.testid!, 'AAA');
  type('limits-ban-from', '2999-03-04');
  type('limits-ban-until', '2999-03-08');
  type('limits-ban-reason', 'made up');
  fireEvent.click(screen.getByTestId('limits-ban-save'));
  expect((await screen.findByTestId('limits-ban-error')).textContent).toContain('Check');
  fireEvent.click(screen.getByTestId('limits-ban-save'));
  await screen.findByTestId('limits-ban-row');
  expect(calls.sent('POST')[1].body).toEqual({
    symbol: 'AAA',
    fromDate: '2999-03-04',
    untilDate: '2999-03-08',
    reason: 'made up',
  });
  expect(box('limits-ban-symbol').value).toBe('');
});

test('shows every ticker with its sector or none, and saves one', async () => {
  const sectors = [
    { symbol: 'AAA', sector: 'Energy' },
    { symbol: 'BBB', sector: null },
  ];
  const calls = server({
    ...reply({ sectors }),
    'PUT /api/rules/sectors': [
      200,
      state({ sectors: [sectors[0], { symbol: 'BBB', sector: 'Retail' }] }),
    ],
  });
  render(<LimitsPage />);
  const rows = await screen.findAllByTestId('limits-sector-row');
  expect(rows[0].textContent).toContain('Energy');
  expect(rows[1].textContent).toContain('none');
  const input = within(rows[1]).getByTestId('limits-sector-name');
  fireEvent.change(input, { target: { value: 'Retail' } });
  fireEvent.click(within(rows[1]).getByTestId('limits-sector-save'));
  await waitFor(() =>
    expect(calls.sent('PUT')[0].body).toEqual({ symbol: 'BBB', sector: 'Retail' }),
  );
  await waitFor(() =>
    expect(screen.getAllByTestId('limits-sector-row')[1].textContent).toContain('Retail'),
  );
});

test('says when loading failed', async () => {
  server({ 'GET /api/rules': [500, {}] });
  render(<LimitsPage />);
  expect(await screen.findByTestId('limits-load-error')).toBeTruthy();
});

test('the limits are one table: a row per limit, the two tiers side by side, the active one marked', async () => {
  server(reply());
  render(<LimitsPage />);
  const table = await screen.findByRole('table', { name: 'Limits by tier' });
  const heads = within(table)
    .getAllByRole('columnheader')
    .map((h) => h.textContent);
  expect(heads).toEqual(['Limit', 'Drawdown tier, active', 'Normal tier']);
  const row = within(table).getByRole('row', { name: /Open positions/ });
  expect(within(row).getByTestId('limits-drawdown-open-positions')).toBeTruthy();
  expect(within(row).getByTestId('limits-normal-open-positions')).toBeTruthy();
  // each box says which limit and which tier it is
  expect(screen.getByLabelText('Open positions, Normal tier')).toBe(
    box('limits-normal-open-positions'),
  );
  // the active tier follows the choice before it is saved
  fireEvent.click(box('limits-active-normal'));
  expect(within(table).getAllByRole('columnheader')[2].textContent).toBe('Normal tier, active');
});
