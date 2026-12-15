import { act, cleanup, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { request } from '@/api';
import { server } from '@/test/server';
import { RoomToday } from './RoomToday';
import type { AccountRoom, Room, RoomItem } from './types';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const item = (over: Partial<RoomItem> = {}): RoomItem => ({
  rule: 'openPositions',
  unit: 'count',
  limit: '3',
  used: '1',
  left: '2',
  usedUsd: null,
  leftUsd: null,
  full: false,
  missing: [],
  ...over,
});

const risk = (over: Partial<RoomItem> = {}) =>
  item({
    rule: 'totalOpenRisk',
    unit: 'percent',
    limit: '1.5',
    used: '0.5',
    left: '1',
    usedUsd: '50.00',
    leftUsd: '100.00',
    ...over,
  });

const account = (over: Partial<AccountRoom> = {}): AccountRoom => ({
  broker: 'ibkr',
  account: 'U0000001',
  state: 'room',
  items: [item(), risk()],
  missing: [],
  zero: [],
  pauseUntil: null,
  ...over,
});

const answer = (over: Partial<Room> = {}): [number, Room] => [
  200,
  {
    at: '2024-03-04T15:00:00+00:00',
    limitsSet: true,
    tier: 'drawdown',
    syncedAt: '2024-03-04T12:00:00+00:00',
    accounts: [account()],
    ...over,
  },
];
const show = (over: Partial<Room> = {}) => {
  const calls = server({ 'GET /api/rules/room': answer(over) });
  render(<RoomToday />);
  return calls;
};
const row = (rule: string) =>
  screen.getAllByTestId('room-item').find((r) => r.dataset.id === rule)!.textContent!;

test('shows what is left, what is used and the limit', async () => {
  show();
  await screen.findByTestId('room-state');
  expect(row('openPositions')).toContain('2 left');
  expect(row('openPositions')).toContain('1 of 3 used');
  expect(row('totalOpenRisk')).toContain('1% left');
  expect(row('totalOpenRisk')).toContain('100.00 USD');
  expect(row('totalOpenRisk')).toContain('0.5% of 1.5% used');
  expect(screen.getByTestId('room-state').textContent).toContain('There is room');
  const basis = screen.getByTestId('room-basis').textContent!;
  expect(basis).toContain('2024-03-04 07:00 ET');
  expect(basis).toContain('Later executions are not counted');
});

test('names every rule that a new trade would break, and the end of the pause', async () => {
  show({
    accounts: [
      account({
        state: 'blocked',
        items: [item({ used: '3', left: '0', full: true }), risk()],
        pauseUntil: '2024-03-05T15:00:00+00:00',
      }),
    ],
  });
  const state = (await screen.findByTestId('room-state')).textContent!;
  expect(state).toContain('A new trade now breaks');
  expect(state).toContain('Open positions');
  expect(state).toContain('2024-03-05 10:00 ET');
  expect(state).not.toContain('Total open risk');
  expect(row('openPositions')).toContain('0 left');
});

test('a limit of 0 for each trade is named as what a new trade breaks', async () => {
  show({ accounts: [account({ state: 'blocked', zero: ['positionSize'] })] });
  const state = (await screen.findByTestId('room-state')).textContent!;
  expect(state).toContain('A new trade now breaks: Position size (limit 0)');
});

test('what is not known is said with what is missing, not shown as zero', async () => {
  const missing = ['the stop of AAA is not set'];
  show({
    accounts: [
      account({
        state: 'unknown',
        items: [risk({ left: null, leftUsd: null, full: null, missing })],
      }),
    ],
  });
  expect((await screen.findByTestId('room-state')).textContent).toContain('cannot be told');
  expect(row('totalOpenRisk')).toContain('Not known');
  expect(row('totalOpenRisk')).toContain('the stop of AAA is not set');
  expect(row('totalOpenRisk')).toContain('at least 0.5%');
  expect(row('totalOpenRisk')).not.toContain('left');
});

test('a limit that is not set is not room', async () => {
  show({
    limitsSet: false,
    tier: null,
    syncedAt: null,
    accounts: [account({ state: 'no_limits', items: [item({ limit: null, left: null })] })],
  });
  expect(
    within(await screen.findByTestId('room-state'))
      .getByRole('link')
      .getAttribute('href'),
  ).toBe('#/limits');
  expect(row('openPositions')).toContain('No limit set');
  expect(row('openPositions')).toContain('1 now');
  expect(screen.getByTestId('room-basis').textContent).toContain('No sync has succeeded yet');
});

test('each account has its own room', async () => {
  show({ accounts: [account(), account({ account: 'U0000002' })] });
  expect(await screen.findAllByTestId('room-account')).toHaveLength(2);
  expect(screen.getByText(/U0000002/)).toBeTruthy();
});

test('nothing is shown before there is an account', async () => {
  const calls = show({ accounts: [] });
  await waitFor(() => expect(calls.sent('GET')).toHaveLength(1));
  await waitFor(() => expect(screen.queryByTestId('room-loading')).toBeNull());
  expect(screen.queryByTestId('room-today')).toBeNull();
});

test('reloads after a change, and marks old figures when that fails', async () => {
  const calls = server({
    'GET /api/rules/room': [answer(), [500, {}]],
    'POST /api/fills': [201, {}],
  });
  render(<RoomToday />);
  await screen.findByTestId('room-state');
  await act(() => request('/api/fills', 'POST', {}));
  expect((await screen.findByTestId('room-error')).textContent).toContain('out of date');
  expect(calls.sent('GET')).toHaveLength(2);
  expect(screen.queryByTestId('room-state')).toBeNull(); // old room could be wrong room
});
