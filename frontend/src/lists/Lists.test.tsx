import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { server, setup } from '@/test/server';
import { Lists } from './Lists';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const items = (...names: string[]) =>
  [200, { items: names.map((name, i) => setup({ id: `i${i}`, name })) }] as [number, unknown];

test('shows the three lists and adds to the right one', async () => {
  const api = server({
    'GET /api/setups': items('Breakout'),
    'GET /api/exit-reasons': items('sell rule'),
    'GET /api/mistake-tags': items(),
    'POST /api/mistake-tags': [201, setup({ name: 'rushed' })],
  });
  render(<Lists />);
  await screen.findByText('Breakout');
  await screen.findByText('sell rule');
  expect(screen.getAllByRole('heading').map((h) => h.textContent)).toEqual([
    'Lists',
    'Setups',
    'Exit reasons',
    'Mistake tags',
  ]);
  await screen.findByTestId('mistake-tag-list-empty');
  fireEvent.change(screen.getByTestId('mistake-tag-add-name'), { target: { value: ' rushed ' } });
  fireEvent.click(screen.getByTestId('mistake-tag-add-save'));
  await waitFor(() => expect(api.sent('POST')).toHaveLength(1));
  expect(api.sent('POST')[0]).toMatchObject({
    path: '/api/mistake-tags',
    body: { name: 'rushed' },
  });
});

test('a refused delete is shown under its own list', async () => {
  server({
    'GET /api/setups': items(),
    'GET /api/exit-reasons': items('sell rule'),
    'GET /api/mistake-tags': items(),
    'DELETE /api/exit-reasons/i0': [409, { detail: 'Trades use this exit reason.' }],
  });
  render(<Lists />);
  const row = await screen.findByTestId('exit-reason-list-row');
  fireEvent.click(within(row).getByTestId('exit-reason-delete'));
  expect((await screen.findByTestId('exit-reason-error')).textContent).toContain('Trades use');
});
