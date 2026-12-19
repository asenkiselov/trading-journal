import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { SideMenu } from '@/SideMenu';
import { server } from '@/test/server';
import { BreaksPage } from './BreaksPage';
import { figure, figureNames, ruleOf } from './names';
import type { Break, BreakList } from './types';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const broken = (over: Partial<Break> = {}): Break => ({
  id: 'b1',
  tradeId: 't1',
  symbol: 'AAA',
  rule: 'openPositions',
  unit: 'count',
  limit: '4',
  actual: '5',
  tranche: null,
  at: '2024-03-04T15:00:00+00:00',
  state: 'unexplained',
  reason: null,
  explainedAt: null,
  explainedActual: null,
  foundAt: '2024-03-05T08:00:00+00:00',
  clearedAt: null,
  ...over,
});

const list = (items: Break[] = [], over: Partial<BreakList> = {}): [number, BreakList] => {
  const counts = { unexplained: 0, explained: 0, cleared: 0, retrospective: 0 };
  for (const item of items) counts[item.state]++;
  return [
    200,
    { items, counts, checkedAt: '2024-03-05T08:00:00+00:00', failedAt: null, unknown: [], ...over },
  ];
};

const rows = () => screen.queryAllByTestId('break-row');
const type = (value: string) =>
  fireEvent.change(screen.getByTestId('break-reason'), { target: { value } });

test('opens on the unexplained breaks with their figures, time and trade', async () => {
  server({
    'GET /api/breaks': list([
      broken(),
      broken({ id: 'b2', state: 'explained', reason: 'why', explainedActual: '5' }),
    ]),
  });
  render(<BreaksPage />);
  await screen.findByTestId('break-row');
  expect(rows()).toHaveLength(1);
  const text = rows()[0].textContent!;
  expect(text).toContain('Too many open positions');
  expect(text).toContain('4');
  expect(text).toContain('5');
  expect(text).toContain('2024-03-04 10:00 ET');
  expect(within(rows()[0]).getByTestId('break-trade').getAttribute('href')).toBe('#/trades/t1');
  expect(screen.getByTestId('breaks-filter-unexplained').getAttribute('aria-pressed')).toBe('true');
});

test('the other states are one click away, and nothing dismisses a break', async () => {
  server({
    'GET /api/breaks': list([
      broken(),
      broken({ id: 'b2', state: 'explained', reason: '<img src=x>', explainedActual: '5' }),
      broken({ id: 'b3', state: 'cleared', clearedAt: '2024-03-06T08:00:00+00:00' }),
      broken({ id: 'b4', state: 'retrospective' }),
    ]),
  });
  render(<BreaksPage />);
  await screen.findByTestId('break-row');
  fireEvent.click(screen.getByTestId('breaks-filter-explained'));
  expect(rows().map((r) => r.dataset.id)).toEqual(['b2']);
  expect(rows()[0].textContent).toContain('<img src=x>');
  expect(rows()[0].querySelector('img')).toBeNull();
  fireEvent.click(screen.getByTestId('breaks-filter-cleared'));
  expect(rows()[0].textContent).toContain('Cleared by correction 2024-03-06 03:00 ET');
  expect(screen.queryByTestId('break-reason')).toBeNull();
  fireEvent.click(screen.getByTestId('breaks-filter-retrospective'));
  expect(rows().map((r) => r.dataset.id)).toEqual(['b4']);
  expect(screen.queryByTestId('break-reason')).toBeNull();
  expect(screen.queryByText(/dismiss|delete|remove/i)).toBeNull();
});

test('a reason is saved, and the list and the menu follow', async () => {
  const explained = broken({ state: 'explained', reason: 'too early', explainedActual: '5' });
  const calls = server({
    'GET /api/breaks': [list([broken()]), list([broken()]), list([explained])],
    'PUT /api/breaks/b1/reason': [200, explained],
  });
  render(
    <>
      <SideMenu current="breaks" />
      <BreaksPage />
    </>,
  );
  await screen.findByTestId('break-row');
  expect((await screen.findByTestId('nav-breaks-count')).textContent).toContain('1');
  type('too early');
  fireEvent.click(screen.getByTestId('break-save'));
  await waitFor(() => expect(rows()).toHaveLength(0));
  expect(calls.sent('PUT')[0].body).toEqual({ reason: 'too early' });
  expect(screen.getByTestId('breaks-done').textContent).toContain('saved');
  await waitFor(() => expect(screen.queryByTestId('nav-breaks-count')).toBeNull());
});

test('a blank reason is not sent, and a refused one keeps the text', async () => {
  const calls = server({
    'GET /api/breaks': list([broken()]),
    'PUT /api/breaks/b1/reason': [500, {}],
  });
  render(<BreaksPage />);
  await screen.findByTestId('break-row');
  type('   ');
  fireEvent.click(screen.getByTestId('break-save'));
  expect((await screen.findByTestId('break-error')).textContent).toContain('Write');
  expect(calls.sent('PUT')).toHaveLength(0);
  type('my words');
  fireEvent.click(screen.getByTestId('break-save'));
  await waitFor(() =>
    expect(screen.getByTestId('break-error').textContent).toContain('went wrong'),
  );
  expect((screen.getByTestId('break-reason') as HTMLTextAreaElement).value).toBe('my words');
});

test('a reason can be reworded, and shows the figure it was written for', async () => {
  const before = broken({ state: 'explained', reason: 'one', explainedActual: '5', actual: '6' });
  const calls = server({
    'GET /api/breaks': list([before]),
    'PUT /api/breaks/b1/reason': [200, { ...before, reason: 'two', explainedActual: '6' }],
  });
  render(<BreaksPage />);
  fireEvent.click(await screen.findByTestId('breaks-filter-explained'));
  expect(rows()[0].textContent).toContain('written when the figure was 5');
  fireEvent.click(screen.getByTestId('break-reword'));
  expect((screen.getByTestId('break-reason') as HTMLTextAreaElement).value).toBe('one');
  type('two');
  fireEvent.click(screen.getByTestId('break-save'));
  await waitFor(() => expect(calls.sent('PUT')[0].body).toEqual({ reason: 'two' }));
});

test('says when the list may be out of date and what could not be checked', async () => {
  server({
    'GET /api/breaks': list([], {
      failedAt: '2024-03-06T08:00:00+00:00',
      unknown: [{ tradeId: 't9', symbol: 'BBB', rules: ['positionsPerSector', 'noPlan'] }],
    }),
  });
  render(<BreaksPage />);
  expect((await screen.findByTestId('breaks-stale')).textContent).toContain('out of date');
  expect(screen.getByTestId('breaks-empty')).toBeTruthy();
  const unknown = screen.getByTestId('breaks-unknown');
  expect(unknown.textContent).toContain('not counted as passed');
  expect(within(unknown).getByRole('link').getAttribute('href')).toBe('#/trades/t9');
  expect(unknown.textContent).toContain('Positions per sector');
});

test('before the first check nothing claims that all is well', async () => {
  server({ 'GET /api/breaks': list([], { checkedAt: null }) });
  render(<BreaksPage />);
  expect((await screen.findByTestId('breaks-checked')).textContent).toContain('not been checked');
  expect(screen.queryByTestId('breaks-empty')).toBeNull();
});

test('a failure to load is said', async () => {
  server({ 'GET /api/breaks': [500, {}] });
  render(<BreaksPage />);
  expect(await screen.findByTestId('breaks-load-error')).toBeTruthy();
});

test('long figures are cut, but never so that a break looks like the limit', () => {
  expect(figure('33.33333333', 'percent', '20')).toBe('33.3333%');
  expect(figure('0.40001', 'percent', '0.4')).toBe('0.40001%');
  expect(figure('20', 'percent', '33.1')).toBe('20%');
  expect(figure('1234.5', 'price', null)).toBe('1,234.5');
  expect(figure('1', 'days', '7')).toBe('1 day');
  expect(figure('5', 'hours', '24')).toBe('5 hours');
  expect(figure(null, 'count', null)).toBe('—');
});

test('the plan rules have plain names', () => {
  expect(ruleOf('planFail').broken).toBe('Entered a plan that failed');
  expect(ruleOf('planTooSoon').broken).toBe('Entered less than 24 hours after the plan');
  expect(figureNames('planTooSoon')).toEqual(['Wait at least', 'Waited']);
});

test('leads with how many breaks wait for a reason', async () => {
  server({ 'GET /api/breaks': list([broken(), broken({ id: 'b2' })]) });
  render(<BreaksPage />);
  const headline = await screen.findByTestId('breaks-headline');
  expect(headline.textContent).toBe('2 breaks wait for a reason.');
  expect(headline.className).toContain('text-loss');
});

test('with none waiting, the headline says so calmly', async () => {
  server({ 'GET /api/breaks': list([broken({ state: 'explained', reason: 'why' })]) });
  render(<BreaksPage />);
  const headline = await screen.findByTestId('breaks-headline');
  expect(headline.textContent).toBe('No break waits for a reason.');
  expect(headline.className).not.toContain('text-loss');
});
