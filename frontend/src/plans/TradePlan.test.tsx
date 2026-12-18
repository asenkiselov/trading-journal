import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { server } from '@/test/server';
import { TradePlan } from './TradePlan';
import type { Plan, PlanVersion, TradePlanView } from './types';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const version: PlanVersion = {
  number: 1,
  setupId: 's1',
  setupText: null,
  entry: '50',
  stop: '48',
  verdict: 'CONDITIONAL_PASS',
  conditions: '',
  analysisNote: '',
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
};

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
  state: 'linked',
  ready: false,
  tradeId: 't1',
  linkKind: 'auto',
  frozen: true,
  current: version,
  ...over,
});

const view = (over: Partial<TradePlanView> = {}): TradePlanView => ({
  plan: {
    ...plan(),
    version,
    // made up: bought at the plan's price, the stop not confirmed yet
    againstActual: {
      entry: { planned: '50', actual: '50', difference: '0', percent: '0' },
      stop: {
        planned: '48',
        actual: null,
        why: 'the stop of AAA is not set',
        difference: null,
        distance: null,
      },
      shares: { planned: 100, actual: '100', difference: '0' },
      adds: [],
    },
  },
  suggested: { setupId: 's1', stop: '48' },
  choices: [plan(), plan({ id: 'p0', state: 'open', tradeId: null, frozen: false })],
  ...over,
});

const setups = { items: [{ id: 's1', name: 'Breakout', retired: false }] };

test('shows the linked plan and what it suggests', async () => {
  server({ 'GET /api/trades/t1/plan': [200, view()], 'GET /api/setups': [200, setups] });
  render(<TradePlan tradeId="t1" onChanged={() => {}} />);
  const panel = await screen.findByTestId('trade-plan');
  await waitFor(() => expect(panel.textContent).toContain('CONDITIONAL PASS'));
  expect(panel.textContent).toContain('2026-12-01 10:00 ET');
  expect(panel.textContent).toContain('Suggested by the plan: setup Breakout');
  expect(panel.textContent).toContain('Suggested by the plan: stop 48');
  expect(within(panel).getByTestId('plan-actual').textContent).toContain('Entry5050as planned');
});

test('says when there is no plan', async () => {
  server({
    'GET /api/trades/t1/plan': [
      200,
      view({ plan: null, suggested: { setupId: null, stop: null }, choices: [] }),
    ],
    'GET /api/setups': [200, setups],
  });
  render(<TradePlan tradeId="t1" onChanged={() => {}} />);
  expect((await screen.findByTestId('trade-plan')).textContent).toContain('No plan');
  expect(screen.queryByTestId('trade-plan-unlink')).toBeNull();
});

test('confirms the suggestions', async () => {
  const changed = vi.fn();
  const calls = server({
    'GET /api/trades/t1/plan': [200, view()],
    'GET /api/setups': [200, setups],
    'POST /api/trades/t1/plan/confirm-stop': [
      200,
      view({ suggested: { setupId: 's1', stop: null } }),
    ],
    'PATCH /api/trades/t1': [200, {}],
  });
  render(<TradePlan tradeId="t1" onChanged={changed} />);
  fireEvent.click(await screen.findByTestId('trade-plan-confirm-stop'));
  await waitFor(() => expect(calls.sent('POST')).toHaveLength(1));
  fireEvent.click(screen.getByTestId('trade-plan-confirm-setup'));
  await waitFor(() => expect(calls.sent('PATCH')[0].body).toEqual({ setupId: 's1' }));
  await waitFor(() => expect(changed).toHaveBeenCalledTimes(2));
});

test('chooses another plan or none', async () => {
  const calls = server({
    'GET /api/trades/t1/plan': [200, view()],
    'GET /api/setups': [200, setups],
    'PUT /api/trades/t1/plan': [200, view({ plan: null })],
  });
  render(<TradePlan tradeId="t1" onChanged={() => {}} />);
  const panel = await screen.findByTestId('trade-plan');
  const choose = await within(panel).findByTestId('trade-plan-choose');
  // only other plans are offered
  expect(
    within(choose)
      .getAllByRole('option')
      .map((o) => o.getAttribute('value')),
  ).toEqual(['', 'p0']);
  fireEvent.change(choose, { target: { value: 'p0' } });
  await waitFor(() => expect(calls.sent('PUT')[0].body).toEqual({ planId: 'p0' }));
  fireEvent.click(within(panel).getByTestId('trade-plan-unlink'));
  await waitFor(() => expect(calls.sent('PUT')[1].body).toEqual({ planId: null }));
});
