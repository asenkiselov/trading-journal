import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { server } from '@/test/server';
import { SplitDialog } from './SplitDialog';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const found = {
  reason: 'Split 2 for 1 on 2024-03-10',
  fills: [
    { fillId: 'f1', quantity: { before: '10', after: '20' }, price: { before: '50', after: '25' } },
  ],
  refused: [
    {
      fillId: 'f2',
      why: 'Its trade has an execution already corrected, so it is left for you to correct by hand.',
    },
  ],
  stops: [
    {
      id: 's1',
      trancheId: 't1',
      kind: 'original',
      price: '47',
      effectiveAt: '2024-03-04T15:00:00+00:00',
      typedAfter: true,
    },
  ],
};

function fill() {
  const field = (name: string, value: string) =>
    fireEvent.change(screen.getByLabelText(name), { target: { value } });
  field('Ticker', 'aaa');
  field('Account', 'A1');
  field('Split day', '2024-03-10');
  field('New shares', '2');
  field('For old shares', '1');
}

test('previews the adjustments, then confirms exactly those (SYNC-P1-003)', async () => {
  const sent = server({
    'POST /api/splits/preview': [200, found],
    'POST /api/splits': [201, found],
  });
  const onClose = vi.fn();
  const onSubmit = vi.fn();
  render(<SplitDialog open onClose={onClose} onSubmit={onSubmit} />);
  expect((screen.getByTestId('split-save') as HTMLButtonElement).disabled).toBe(true);
  fill();
  fireEvent.click(screen.getByTestId('split-preview'));
  const row = await screen.findByTestId('split-row');
  expect(row.textContent).toContain('10 → 20');
  expect(row.textContent).toContain('50 → 25');
  expect(screen.getByTestId('split-refused').textContent).toBe(
    '1 execution not adjusted. Its trade has an execution already corrected, so it is left for you to correct by hand.',
  );
  expect(screen.getByTestId('split-stop').textContent).toContain('47');
  expect(screen.getByTestId('split-stop').textContent).toContain('may be in new prices already');
  expect(screen.getByTestId('split-effect').textContent).toBe(
    'Split 2 for 1 on 2024-03-10: 1 execution gets an adjustment you can correct later. ' +
      'Executions themselves do not change. Stops are not changed: move or correct them.',
  );
  expect(sent.sent('POST')[0].body).toEqual({
    broker: 'ibkr',
    account: 'A1',
    symbol: 'AAA',
    day: '2024-03-10',
    newShares: 2,
    oldShares: 1,
  });
  fireEvent.click(screen.getByTestId('split-save'));
  await vi.waitFor(() => expect(onClose).toHaveBeenCalled());
  expect(sent.sent('POST')[1].path).toBe('/api/splits');
  expect(sent.sent('POST')[1].body).toEqual({
    ...(sent.sent('POST')[0].body as object),
    fillIds: ['f1'],
  });
  expect(onSubmit).toHaveBeenCalled();
});

test('changing a value after the preview asks for a new preview', async () => {
  server({ 'POST /api/splits/preview': [200, found] });
  render(<SplitDialog open onClose={() => {}} onSubmit={() => {}} />);
  fill();
  fireEvent.click(screen.getByTestId('split-preview'));
  await screen.findByTestId('split-row');
  fireEvent.change(screen.getByLabelText('New shares'), { target: { value: '3' } });
  expect(screen.queryByTestId('split-row')).toBeNull();
  expect((screen.getByTestId('split-save') as HTMLButtonElement).disabled).toBe(true);
});

test('nothing to adjust keeps confirm off', async () => {
  server({ 'POST /api/splits/preview': [200, { ...found, fills: [], refused: [], stops: [] }] });
  render(<SplitDialog open onClose={() => {}} onSubmit={() => {}} />);
  fill();
  fireEvent.click(screen.getByTestId('split-preview'));
  expect((await screen.findByTestId('split-effect')).textContent).toBe(
    'No execution of this ticker and account was held across the split day.',
  );
  expect((screen.getByTestId('split-save') as HTMLButtonElement).disabled).toBe(true);
});

test('a refused value is shown by its field', async () => {
  server({
    'POST /api/splits/preview': [
      422,
      { detail: [{ loc: ['body', 'newShares'], type: 'less_than_equal' }] },
    ],
  });
  render(<SplitDialog open onClose={() => {}} onSubmit={() => {}} />);
  fill();
  fireEvent.click(screen.getByTestId('split-preview'));
  expect((await screen.findByTestId('split-error-newShares')).textContent).toBe(
    'A whole number from 1 to 1000.',
  );
});

test('only refused trades: says they need correcting by hand', async () => {
  server({ 'POST /api/splits/preview': [200, { ...found, fills: [], stops: [] }] });
  render(<SplitDialog open onClose={() => {}} onSubmit={() => {}} />);
  fill();
  fireEvent.click(screen.getByTestId('split-preview'));
  expect((await screen.findByTestId('split-refused')).textContent).toContain('not adjusted');
  expect(screen.getByTestId('split-effect').textContent).toBe(
    'Nothing can be adjusted here: the trades below need correcting by hand.',
  );
});

test('a confirm refused as out of date asks for a new preview', async () => {
  server({
    'POST /api/splits/preview': [200, found],
    'POST /api/splits': [
      409,
      { detail: 'The executions changed since the preview; preview again.' },
    ],
  });
  render(<SplitDialog open onClose={() => {}} onSubmit={() => {}} />);
  fill();
  fireEvent.click(screen.getByTestId('split-preview'));
  await screen.findByTestId('split-row');
  fireEvent.click(screen.getByTestId('split-save'));
  expect((await screen.findByTestId('split-error')).textContent).toBe(
    'The executions changed since the preview; preview again.',
  );
  expect(screen.queryByTestId('split-row')).toBeNull();
  expect((screen.getByTestId('split-save') as HTMLButtonElement).disabled).toBe(true);
});
