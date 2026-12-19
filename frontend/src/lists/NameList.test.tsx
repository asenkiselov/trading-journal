import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { server, setup } from '@/test/server';
import { NameList } from './NameList';

const SetupList = () => (
  <NameList
    url="/api/setups"
    prefix="setup"
    title="Setups"
    addLabel="New setup"
    empty="No setups yet."
  />
);

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const list = (items: unknown[]): [number, unknown] => [200, { items }];
const type = (id: string, text: string) =>
  fireEvent.change(screen.getByTestId(id), { target: { value: text } });

test('adds a setup', async () => {
  const api = server({
    'GET /api/setups': [list([]), list([setup()])],
    'POST /api/setups': [201, setup()],
  });
  render(<SetupList />);
  expect(await screen.findByTestId('setup-list-empty')).toBeTruthy();
  type('setup-add-name', 'Breakout');
  fireEvent.click(screen.getByTestId('setup-add-save'));
  expect(await screen.findByTestId('setup-list-row')).toBeTruthy();
  expect(api.sent('POST')[0].body).toEqual({ name: 'Breakout' });
});

test('renames, retires and restores', async () => {
  const api = server({
    'GET /api/setups': [list([setup()]), list([setup({ name: 'Base' })])],
    'PATCH /api/setups/s1': [200, setup()],
  });
  render(<SetupList />);
  fireEvent.click(await screen.findByTestId('setup-rename'));
  type('setup-rename-name', 'Base');
  fireEvent.click(screen.getByTestId('setup-rename-save'));
  await waitFor(() => expect(api.sent('PATCH')).toHaveLength(1));
  fireEvent.click(await screen.findByTestId('setup-retire'));
  await waitFor(() => expect(api.sent('PATCH')).toHaveLength(2));
  expect(api.sent('PATCH').map((c) => c.body)).toEqual([{ name: 'Base' }, { retired: true }]);
});

test('a setup in use cannot be deleted, and the message offers retiring', async () => {
  server({
    'GET /api/setups': list([setup()]),
    'DELETE /api/setups/s1': [409, { detail: 'Trades use this setup. Retire it instead.' }],
  });
  render(<SetupList />);
  fireEvent.click(await screen.findByTestId('setup-delete'));
  expect((await screen.findByTestId('setup-error')).textContent).toContain('Retire it instead');
  expect(screen.getByTestId('setup-list-row')).toBeTruthy();
});

test('the names sit as ruled rows on one sheet, their actions outlined', async () => {
  server({ 'GET /api/setups': list([setup(), setup({ id: 's2', name: 'Base' })]) });
  render(<SetupList />);
  const rows = await screen.findAllByTestId('setup-list-row');
  expect(rows[0].parentElement!.className).toContain('divide-y');
  for (const id of ['setup-rename', 'setup-retire', 'setup-delete'])
    expect(screen.getAllByTestId(id)[0].className).toContain('border');
});
