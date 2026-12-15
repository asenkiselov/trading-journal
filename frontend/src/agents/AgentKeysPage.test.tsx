import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { server } from '@/test/server';
import { AgentKeysPage } from './AgentKeysPage';
import type { AgentKey } from './types';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const key = (over: Partial<AgentKey> = {}): AgentKey => ({
  id: 'k1',
  name: 'desk',
  author: 'agent:desk',
  prefix: 'tj_abcde',
  item: 'trading-journal-agent-desk',
  createdAt: '2026-12-01T15:00:00+00:00',
  lastUsedAt: null,
  revokedAt: null,
  ...over,
});

test('lists keys without the key itself', async () => {
  server({
    'GET /api/agent-keys': [
      200,
      { items: [key(), key({ id: 'k2', name: 'old', revokedAt: '2026-12-02T15:00:00+00:00' })] },
    ],
  });
  render(<AgentKeysPage />);
  const rows = await screen.findAllByTestId('agent-key-list-row');
  expect(rows.map((r) => r.getAttribute('data-id'))).toEqual(['k1', 'k2']);
  expect(rows[0].textContent).toContain('trading-journal-agent-desk');
  expect(rows[0].textContent).toContain('never');
  expect(rows[1].textContent).toContain('revoked');
  expect(screen.getAllByTestId('agent-key-revoke')).toHaveLength(1);
});

test('says when there are no keys', async () => {
  server({ 'GET /api/agent-keys': [200, { items: [] }] });
  render(<AgentKeysPage />);
  expect(await screen.findByTestId('agent-keys-empty')).toBeTruthy();
});

test('makes a key and shows a refusal', async () => {
  const calls = server({
    'GET /api/agent-keys': [200, { items: [] }],
    'POST /api/agent-keys': [
      [409, { detail: 'A key with this name exists, or existed. Choose another name.' }],
      [201, key()],
    ],
  });
  render(<AgentKeysPage />);
  await screen.findByTestId('agent-keys-empty');
  fireEvent.change(screen.getByTestId('agent-key-name'), { target: { value: 'desk' } });
  fireEvent.click(screen.getByTestId('agent-key-add'));
  expect((await screen.findByTestId('agent-keys-error')).textContent).toContain('another name');
  fireEvent.click(screen.getByTestId('agent-key-add'));
  expect((await screen.findByTestId('agent-key-made')).textContent).toContain(
    'trading-journal-agent-desk',
  );
  expect(calls.sent('POST')[1].body).toEqual({ name: 'desk' });
});

test('revokes only after the name is typed', async () => {
  const calls = server({
    'GET /api/agent-keys': [200, { items: [key()] }],
    'POST /api/agent-keys/k1/revoke': [200, key({ revokedAt: '2026-12-02T15:00:00+00:00' })],
  });
  render(<AgentKeysPage />);
  fireEvent.click(await screen.findByTestId('agent-key-revoke'));
  const confirm = screen.getByTestId('agent-key-revoke-confirm') as HTMLButtonElement;
  expect(confirm.disabled).toBe(true);
  fireEvent.change(screen.getByTestId('agent-key-revoke-name'), { target: { value: 'desk' } });
  fireEvent.click(confirm);
  await waitFor(() => expect(calls.sent('POST')).toHaveLength(1));
});
