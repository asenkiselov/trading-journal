import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { server, setup } from '@/test/server';
import { AgentEntriesPage } from './AgentEntriesPage';
import type { AgentEntry } from './types';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const entry = (over: Partial<AgentEntry> = {}): AgentEntry => ({
  id: 'e1',
  tradeId: 't1',
  symbol: null,
  field: 'stop',
  value: { price: '48' },
  author: 'agent:desk',
  createdAt: '2026-12-01T15:00:00+00:00',
  state: 'pending',
  decidedAt: null,
  decidedBy: null,
  trade: { id: 't1', symbol: 'AAA', direction: 'long' },
  ...over,
});

const lists: Record<string, [number, unknown]> = {
  'GET /api/setups': [200, { items: [setup()] }],
  'GET /api/exit-reasons': [200, { items: [] }],
  'GET /api/mistake-tags': [200, { items: [] }],
};

test('lists waiting values as plain text, with a link to the trade', async () => {
  server({
    ...lists,
    'GET /api/agent-entries': [
      200,
      {
        pending: 2,
        items: [
          entry(),
          entry({ id: 'e2', field: 'lesson', value: { text: '<img src=x onerror=alert(1)>' } }),
        ],
      },
    ],
  });
  render(<AgentEntriesPage />);
  const rows = await screen.findAllByTestId('agent-entry-list-row');
  expect(rows[0].textContent).toContain('Original stop');
  expect(rows[0].textContent).toContain('48');
  expect(rows[0].textContent).toContain('agent:desk');
  expect(rows[0].querySelector('a')?.getAttribute('href')).toBe('#/trades/t1');
  expect(rows[1].textContent).toContain('<img src=x onerror=alert(1)>');
  expect(document.querySelector('img')).toBeNull();
});

test('names a setup by its list name', async () => {
  server({
    ...lists,
    'GET /api/agent-entries': [
      200,
      { pending: 1, items: [entry({ field: 'setup', value: { setupId: 's1' } })] },
    ],
  });
  render(<AgentEntriesPage />);
  expect((await screen.findByTestId('agent-entry-list-row')).textContent).toContain('Breakout');
});

test('says when nothing waits', async () => {
  server({ ...lists, 'GET /api/agent-entries': [200, { pending: 0, items: [] }] });
  render(<AgentEntriesPage />);
  expect(await screen.findByTestId('agent-entries-empty')).toBeTruthy();
});

test('confirms, and shows why a value could not be used', async () => {
  const calls = server({
    ...lists,
    'GET /api/agent-entries': [200, { pending: 1, items: [entry()] }],
    'POST /api/agent-entries/e1/confirm': [
      [409, { detail: 'The field is no longer blank, so the value was not used.', current: '47' }],
      [200, entry({ state: 'confirmed' })],
    ],
  });
  render(<AgentEntriesPage />);
  fireEvent.click(await screen.findByTestId('agent-entry-confirm'));
  expect((await screen.findByTestId('agent-entries-error')).textContent).toContain(
    'no longer blank',
  );
  fireEvent.click(screen.getByTestId('agent-entry-confirm'));
  await waitFor(() => expect(calls.sent('POST')).toHaveLength(2));
});

test('replaces with the user value', async () => {
  const calls = server({
    ...lists,
    'GET /api/agent-entries': [200, { pending: 1, items: [entry()] }],
    'POST /api/agent-entries/e1/replace': [200, entry({ state: 'replaced' })],
  });
  render(<AgentEntriesPage />);
  fireEvent.click(await screen.findByTestId('agent-entry-replace'));
  fireEvent.change(screen.getByTestId('agent-entry-value'), { target: { value: '47.5' } });
  fireEvent.click(screen.getByTestId('agent-entry-replace-save'));
  await waitFor(() => expect(calls.sent('POST')[0].body).toEqual({ value: { price: '47.5' } }));
});

test('rejects', async () => {
  const calls = server({
    ...lists,
    'GET /api/agent-entries': [200, { pending: 1, items: [entry()] }],
    'POST /api/agent-entries/e1/reject': [200, entry({ state: 'rejected' })],
  });
  render(<AgentEntriesPage />);
  fireEvent.click(await screen.findByTestId('agent-entry-reject'));
  await waitFor(() => expect(calls.sent('POST')).toHaveLength(1));
});
