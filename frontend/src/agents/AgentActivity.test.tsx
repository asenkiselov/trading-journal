import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { server } from '@/test/server';
import { AgentActivity } from './AgentActivity';
import type { ActivityRow } from './types';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

// all made up
const row = (over: Partial<ActivityRow> = {}): ActivityRow => ({
  at: '2024-03-05T15:00:00+00:00',
  key: 'desk',
  method: 'POST',
  route: '/api/plans',
  status: 201,
  recordId: 'p1',
  ...over,
});

const PAGE = '/api/agent-activity?page=1';

test('each action in words, refused ones marked, newest first as sent', async () => {
  server({
    [`GET ${PAGE}`]: [
      200,
      {
        items: [
          row({ key: 'other', route: '/api/setups', status: 403, recordId: null }),
          row({ method: 'PUT', route: '/api/plans/{plan_id}', status: 422, recordId: null }),
          row(),
        ],
        next: null,
        keys: ['desk', 'other'],
      },
    ],
  });
  render(<AgentActivity />);
  const rows = await screen.findAllByTestId('agent-activity-row');
  const cells = rows.map((r) =>
    within(r)
      .getAllByRole('cell')
      .map((c) => c.textContent),
  );
  expect(cells[0].slice(1)).toEqual([
    'other',
    'POST /api/setups',
    'Refused: agents cannot do this',
  ]);
  expect(cells[1].slice(1)).toEqual([
    'desk',
    'Changed a plan',
    'Refused: what was sent was not valid',
  ]);
  expect(cells[2].slice(1)).toEqual(['desk', 'Added a plan', 'Done']);
  expect(cells[2][0]).toContain('2024-03-05');
  expect(rows[0].className).toContain('text-destructive');
});

test('the key filter asks for one key; pages go on', async () => {
  const api = server({
    [`GET ${PAGE}`]: [200, { items: [row()], next: 2, keys: ['desk', 'other'] }],
    'GET /api/agent-activity?page=2': [
      200,
      { items: [row({ key: 'other' })], next: null, keys: ['desk', 'other'] },
    ],
    'GET /api/agent-activity?page=1&keyName=other': [
      200,
      { items: [], next: null, keys: ['desk', 'other'] },
    ],
  });
  render(<AgentActivity />);
  await screen.findByTestId('agent-activity-row');
  fireEvent.click(screen.getByTestId('agent-activity-more'));
  await waitFor(() =>
    expect(screen.getByTestId('agent-activity-row').textContent).toContain('other'),
  );
  fireEvent.change(screen.getByTestId('agent-activity-filter'), { target: { value: 'other' } });
  expect(await screen.findByTestId('agent-activity-empty')).toBeTruthy();
  expect(api.calls.map((c) => c.path)).toContain('/api/agent-activity?page=1&keyName=other');
});

test('nothing yet is said', async () => {
  server({ [`GET ${PAGE}`]: [200, { items: [], next: null, keys: [] }] });
  render(<AgentActivity />);
  expect((await screen.findByTestId('agent-activity-empty')).textContent).toBe(
    'No agent has sent anything yet.',
  );
  expect(screen.queryByTestId('agent-activity-filter')).toBeNull();
});
