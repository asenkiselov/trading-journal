import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { server } from '@/test/server';
import { PlanDetailPage } from './PlanDetail';
import { PlansPage } from './PlansPage';
import type { Plan, PlanDetail, PlanVersion, Sizing } from './types';

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const version = (over: Partial<PlanVersion> = {}): PlanVersion => ({
  number: 1,
  setupId: null,
  setupText: null,
  entry: '50',
  stop: '48',
  verdict: 'CONDITIONAL_PASS',
  conditions: 'made-up condition',
  analysisNote: '<script>made-up</script>',
  accountValue: '10000',
  riskLimit: '1',
  positionLimit: null,
  shares: 50,
  risk: '100',
  position: '2500',
  target2r: '54',
  target3r: '56',
  sizeReason: null,
  author: 'ann',
  createdAt: '2026-12-01T15:00:00+00:00',
  ...over,
});

const plan = (over: Partial<Plan> = {}): Plan => ({
  id: 'p1',
  broker: 'ibkr',
  account: 'U0000001',
  symbol: 'AAA',
  direction: 'long',
  identifiedAt: '2026-12-01T15:00:00+00:00',
  readyAt: '2026-12-02T15:00:00+00:00',
  expiresAt: '2026-12-16T05:00:00+00:00',
  author: 'ann',
  byAgent: false,
  acceptedAt: null,
  cancelledAt: null,
  state: 'open',
  ready: false,
  tradeId: null,
  linkKind: null,
  frozen: false,
  current: version(),
  ...over,
});

const detail = (over: Partial<PlanDetail> = {}): PlanDetail => ({
  ...plan(),
  againstActual: null,
  versions: [version({ number: 2, stop: '47' }), version()],
  preview: [
    { rule: 'openPositions', status: 'break', limit: '1', actual: '2', missing: [] },
    { rule: 'riskPerTrade', status: 'ok', limit: '1', actual: '1', missing: [] },
  ],
  ban: null,
  ...over,
});

const sizing = (over: Partial<Sizing> = {}): Sizing => ({
  broker: 'ibkr',
  account: 'U0000001',
  shares: 50,
  risk: '100',
  position: '2500',
  target2r: '54',
  target3r: '56',
  sizeReason: null,
  preview: [{ rule: 'stopDistance', status: 'break', limit: '3', actual: '4', missing: [] }],
  ban: null,
  ...over,
});

test('lists the plans with their state and when they are ready', async () => {
  server({
    'GET /api/plans': [
      200,
      [
        plan(),
        plan({ id: 'p2', state: 'awaiting_acceptance', byAgent: true, author: 'agent:desk' }),
      ],
    ],
    'GET /api/setups': [200, { items: [] }],
  });
  render(<PlansPage />);
  const rows = await screen.findAllByTestId('plan-list-row');
  expect(rows.map((r) => r.getAttribute('data-id'))).toEqual(['p1', 'p2']);
  expect(rows[0].textContent).toContain('CONDITIONAL PASS');
  expect(rows[0].textContent).toContain('2026-12-02 10:00 ET');
  expect(within(rows[1]).getByTestId('plan-accept')).toBeTruthy();
  expect(within(rows[0]).queryByTestId('plan-accept')).toBeNull();
});

test('says when there are no plans', async () => {
  server({ 'GET /api/plans': [200, []], 'GET /api/setups': [200, { items: [] }] });
  render(<PlansPage />);
  expect(await screen.findByTestId('plan-empty')).toBeTruthy();
});

test('accepts an agent plan, naming the version shown', async () => {
  const calls = server({
    'GET /api/plans': [200, [plan({ state: 'awaiting_acceptance', byAgent: true })]],
    'GET /api/setups': [200, { items: [] }],
    'POST /api/plans/p1/accept': [200, detail()],
  });
  render(<PlansPage />);
  fireEvent.click(await screen.findByTestId('plan-accept'));
  await waitFor(() => expect(calls.sent('POST')).toHaveLength(1));
  expect(calls.sent('POST')[0].body).toEqual({ version: 1 });
});

test('the form sizes the plan as it is typed and has no time or size fields', async () => {
  const calls = server({
    'GET /api/plans': [200, []],
    'GET /api/setups': [200, { items: [{ id: 's1', name: 'Breakout', retired: false }] }],
    'POST /api/plans/size': [200, sizing()],
    'POST /api/plans': [201, detail()],
  });
  render(<PlansPage />);
  fireEvent.click(await screen.findByTestId('plan-add'));
  const modal = screen.getByTestId('plan-modal');
  for (const name of ['identifiedAt', 'shares', 'risk'])
    expect(within(modal).queryByTestId(`plan-${name}`)).toBeNull();
  fireEvent.change(within(modal).getByTestId('plan-symbol'), { target: { value: 'aaa' } });
  fireEvent.change(within(modal).getByTestId('plan-entry'), { target: { value: '50' } });
  fireEvent.change(within(modal).getByTestId('plan-stop'), { target: { value: '48' } });
  const preview = await within(modal).findByTestId('plan-preview');
  await waitFor(() => expect(preview.textContent).toContain('50 shares'));
  expect(preview.textContent).toContain('risk 100');
  expect(within(preview).getAllByTestId('plan-preview-item')[0].textContent).toContain(
    'Stop too far from the entry',
  );
  expect(calls.sent('POST')[0].body).toMatchObject({ symbol: 'aaa', entry: '50', stop: '48' });
  fireEvent.click(within(modal).getByTestId('plan-save'));
  await waitFor(() => expect(screen.queryByTestId('plan-modal')).toBeNull());
  const saved = calls.sent('POST').find((c) => c.path === '/api/plans')!;
  expect(saved.body).toMatchObject({ verdict: 'CONDITIONAL_PASS', setupId: null });
  expect(saved.body).not.toHaveProperty('broker');
});

test('a refused plan shows why, by field', async () => {
  server({
    'GET /api/plans': [200, []],
    'GET /api/setups': [200, { items: [] }],
    'POST /api/plans/size': [422, { detail: 'The stop is on the wrong side: below the entry.' }],
    'POST /api/plans': [
      422,
      { detail: [{ loc: ['body', 'entry'], msg: 'Input should be greater than 0' }] },
    ],
  });
  render(<PlansPage />);
  fireEvent.click(await screen.findByTestId('plan-add'));
  const modal = screen.getByTestId('plan-modal');
  fireEvent.change(within(modal).getByTestId('plan-symbol'), { target: { value: 'aaa' } });
  fireEvent.change(within(modal).getByTestId('plan-entry'), { target: { value: '50' } });
  fireEvent.change(within(modal).getByTestId('plan-stop'), { target: { value: '51' } });
  expect((await within(modal).findByTestId('plan-size-error')).textContent).toContain('wrong side');
  fireEvent.click(within(modal).getByTestId('plan-save'));
  expect((await within(modal).findByTestId('plan-entry-error')).textContent).toContain(
    'greater than 0',
  );
});

test('the detail shows every version, the preview, and notes as text', async () => {
  server({ 'GET /api/plans/p1': [200, detail()], 'GET /api/setups': [200, { items: [] }] });
  render(<PlanDetailPage id="p1" />);
  const versions = await screen.findAllByTestId('plan-version');
  expect(versions.map((v) => v.textContent?.includes('Version 2'))).toEqual([true, false]);
  expect(versions[0].textContent).toContain('<script>made-up</script>');
  const items = screen.getAllByTestId('plan-preview-item');
  expect(items[0].textContent).toContain('Too many open positions');
  expect(screen.getByTestId('plan-edit')).toBeTruthy();
});

test('a linked plan is frozen', async () => {
  server({
    'GET /api/plans/p1': [200, detail({ frozen: true, state: 'linked', tradeId: 't1' })],
    'GET /api/setups': [200, { items: [] }],
  });
  render(<PlanDetailPage id="p1" />);
  expect((await screen.findByTestId('plan-frozen')).textContent).toContain('frozen');
  expect(screen.queryByTestId('plan-edit')).toBeNull();
  expect(screen.queryByTestId('plan-cancel')).toBeNull();
});

test('cancels a plan', async () => {
  const calls = server({
    'GET /api/plans/p1': [200, detail()],
    'GET /api/setups': [200, { items: [] }],
    'POST /api/plans/p1/cancel': [200, detail({ state: 'cancelled' })],
  });
  render(<PlanDetailPage id="p1" />);
  fireEvent.click(await screen.findByTestId('plan-cancel'));
  await waitFor(() => expect(calls.sent('POST')).toHaveLength(1));
  expect((await screen.findByTestId('plan-state')).textContent).toContain('Cancelled');
  await act(async () => {});
});

test('the ready list: open plans whose 24 hours have passed (PLAN-P1-002)', async () => {
  const sent = server({
    'GET /api/plans': [200, [plan(), plan({ id: 'p2' })]],
    'GET /api/plans?ready=true': [200, [plan({ id: 'p3', ready: true })]],
    'GET /api/setups': [200, { items: [] }],
  });
  render(<PlansPage />);
  await screen.findAllByTestId('plan-list-row');
  fireEvent.change(screen.getByTestId('plan-filter'), { target: { value: 'ready' } });
  const row = await screen.findByTestId('plan-list-row');
  expect(row.getAttribute('data-id')).toBe('p3');
  expect(within(row).getByTestId('plan-ready').textContent).toBe('Ready');
  expect(sent.calls.map((c) => c.path)).toContain('/api/plans?ready=true');
});

test('the plans are a table on a sheet, with each verdict as a tag', async () => {
  server({
    'GET /api/plans': [
      200,
      [plan(), plan({ id: 'p2', current: { ...plan().current, verdict: 'FAIL' } })],
    ],
    'GET /api/setups': [200, { items: [] }],
  });
  render(<PlansPage />);
  await screen.findAllByTestId('plan-list-row');
  expect(screen.getByRole('region', { name: 'List of plans' })).toBeTruthy();
  const verdicts = screen.getAllByTestId('plan-verdict');
  expect(verdicts[0].className).toContain('bg-warn-soft');
  expect(verdicts[1].className).toContain('bg-loss-soft');
});
