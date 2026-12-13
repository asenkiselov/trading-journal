import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { server, setup, trade } from '@/test/server';
import { clearDrafts } from './drafts';
import { TradeDetail } from './TradeDetail';

afterEach(() => {
  cleanup();
  clearDrafts();
  vi.unstubAllGlobals();
});

const setups = [
  setup(),
  setup({ id: 's2', name: 'Pullback' }),
  setup({ id: 's3', name: 'Old one', retired: true }),
];
const chosen = { id: 's1', name: 'Breakout', author: 'ann', confirmed: true };

function show(first = trade(), saved: [number, unknown] = [200, trade()]) {
  const api = server({
    'GET /api/trades/t1': [200, first],
    'GET /api/setups': [200, { items: setups }],
    'PATCH /api/trades/t1': saved,
  });
  render(<TradeDetail id="t1" />);
  return api;
}

const value = (id: string) => (screen.getByTestId(id) as HTMLInputElement).value;
const pick = async (id: string) => {
  await screen.findByText('Pullback');
  fireEvent.change(screen.getByTestId('complete-setup'), { target: { value: id } });
};

test('only what changed is sent, and the answer updates the page', async () => {
  const api = show(trade(), [200, trade({ needsReview: false, setup: chosen })]);
  await pick('s1');
  fireEvent.click(screen.getByTestId('complete-save'));
  await waitFor(() => expect(screen.queryByTestId('trade-review-reasons')).toBeNull());
  expect(api.sent('PATCH')[0].body).toEqual({ setupId: 's1' });
});

test('no plan and notes, with or without a setup', async () => {
  const api = show();
  fireEvent.click(await screen.findByTestId('complete-noplan'));
  fireEvent.change(screen.getByTestId('complete-notes'), { target: { value: 'chased it' } });
  fireEvent.click(screen.getByTestId('complete-save'));
  await waitFor(() => expect(api.sent('PATCH')).toHaveLength(1));
  expect(api.sent('PATCH')[0].body).toEqual({ noPlan: true, notes: 'chased it' });
});

test('a retired setup is not offered, but stays on a trade that has it', async () => {
  show();
  await screen.findByText('Pullback');
  expect(screen.queryByText('Old one', { exact: false })).toBeNull();
  cleanup();
  show(trade({ setup: { ...chosen, id: 's3', name: 'Old one' } }));
  expect(await screen.findByText('Old one (retired)')).toBeTruthy();
  expect(value('complete-setup')).toBe('s3');
});

test('a failed save keeps what was typed', async () => {
  show(trade(), [409, { detail: 'That setup is retired.' }]);
  fireEvent.change(await screen.findByTestId('complete-notes'), { target: { value: 'keep me' } });
  fireEvent.click(screen.getByTestId('complete-save'));
  expect((await screen.findByTestId('complete-error')).textContent).toContain('retired');
  expect(value('complete-notes')).toBe('keep me');
});

test('a disagreement is shown until the user keeps a choice', async () => {
  const api = show(
    trade({ notes: 'first', conflict: { notes: ['first', 'second'], setupId: ['s1', 's2'] } }),
    [200, trade({ notes: 'first' })],
  );
  const disagreement = await screen.findByTestId('complete-conflict-notes');
  expect(disagreement.textContent).toContain('second');
  await screen.findByText('Pullback');
  expect(screen.getByTestId('complete-conflict-setup').textContent).toContain('Pullback');
  fireEvent.click(screen.getByTestId('complete-keep-notes'));
  await waitFor(() => expect(api.sent('PATCH')).toHaveLength(1));
  expect(api.sent('PATCH')[0].body).toEqual({ notes: 'first' });
});

test('what is typed while a save is on its way is kept', async () => {
  show();
  const notes = await screen.findByTestId('complete-notes');
  let finish = () => {};
  vi.stubGlobal(
    'fetch',
    () =>
      new Promise<Response>((resolve) => {
        finish = () => resolve(new Response(JSON.stringify(trade({ notes: 'first' }))));
      }),
  );
  fireEvent.change(notes, { target: { value: 'first' } });
  fireEvent.click(screen.getByTestId('complete-save'));
  fireEvent.change(notes, { target: { value: 'first and more' } });
  finish();
  await waitFor(() =>
    expect((screen.getByTestId('complete-save') as HTMLButtonElement).disabled).toBe(false),
  );
  expect(value('complete-notes')).toBe('first and more');
});

test('unsaved notes survive the page being rebuilt, as after signing in again', async () => {
  show();
  fireEvent.change(await screen.findByTestId('complete-notes'), { target: { value: 'long note' } });
  cleanup();
  show();
  expect(((await screen.findByTestId('complete-notes')) as HTMLTextAreaElement).value).toBe(
    'long note',
  );
  expect(screen.getByTestId('complete-unsaved')).toBeTruthy();
});

test('says when the setups cannot be loaded', async () => {
  server({ 'GET /api/trades/t1': [200, trade()], 'GET /api/setups': [500, {}] });
  render(<TradeDetail id="t1" />);
  expect((await screen.findByTestId('complete-setups-error')).textContent).toContain('setups');
});

test('something typed and taken back is not an unsaved change', async () => {
  show();
  const notes = await screen.findByTestId('complete-notes');
  fireEvent.change(notes, { target: { value: 'x' } });
  expect(screen.getByTestId('complete-unsaved')).toBeTruthy();
  fireEvent.change(notes, { target: { value: '' } });
  fireEvent.click(screen.getByTestId('complete-noplan'));
  fireEvent.click(screen.getByTestId('complete-noplan'));
  expect(screen.queryByTestId('complete-unsaved')).toBeNull();
  cleanup();
  show(trade({ notes: 'written elsewhere' }));
  expect(((await screen.findByTestId('complete-notes')) as HTMLTextAreaElement).value).toBe(
    'written elsewhere',
  );
});

test('going back to the old text while it is being replaced is kept', async () => {
  show();
  const notes = await screen.findByTestId('complete-notes');
  let finish = () => {};
  vi.stubGlobal(
    'fetch',
    () =>
      new Promise<Response>((resolve) => {
        finish = () => resolve(new Response(JSON.stringify(trade({ notes: 'first' }))));
      }),
  );
  fireEvent.change(notes, { target: { value: 'first' } });
  fireEvent.click(screen.getByTestId('complete-save'));
  fireEvent.change(notes, { target: { value: '' } });
  finish();
  await waitFor(() =>
    expect((screen.getByTestId('complete-save') as HTMLButtonElement).disabled).toBe(false),
  );
  expect(value('complete-notes')).toBe('');
  expect(screen.getByTestId('complete-unsaved')).toBeTruthy();
});
