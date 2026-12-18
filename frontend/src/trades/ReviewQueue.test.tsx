// Phase 10da: the needs-review queue with next and previous (TRD-P1-003)
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { listed, server, trade } from '@/test/server';
import { ReviewStart } from './ReviewQueue';
import { clearDrafts } from './drafts';
import { TradeDetail } from './TradeDetail';

beforeEach(() => {
  location.hash = '';
  sessionStorage.clear();
});
afterEach(() => {
  cleanup();
  clearDrafts();
  vi.unstubAllGlobals();
});

// made up: the list comes newest first, the queue goes oldest first
const waiting = (...ids: string[]) =>
  listed(ids.map((id) => trade({ id, needsReview: true })).reverse());

test('the queue opens the oldest trade that needs review', async () => {
  server({ 'GET /api/trades?status=needs-review': waiting('t1', 't2', 't3') });
  render(<ReviewStart />);
  await vi.waitFor(() => expect(location.hash).toBe('#/trades/t1?queue=review'));
});

test('nothing to review says so', async () => {
  server({ 'GET /api/trades?status=needs-review': waiting() });
  render(<ReviewStart />);
  expect((await screen.findByTestId('review-queue-empty')).textContent).toBe(
    'Nothing needs review.',
  );
});

function detail(id: string, list: ReturnType<typeof waiting>) {
  return server({
    [`GET /api/trades/${id}`]: [200, trade({ id, needsReview: true })],
    'GET /api/setups': [200, { items: [] }],
    'GET /api/trades?status=needs-review': list,
  } as never);
}

test('next and previous move through the queue without the list', async () => {
  sessionStorage.setItem('review-queue', JSON.stringify(['t1', 't2', 't3']));
  detail('t2', waiting('t1', 't2', 't3'));
  render(<TradeDetail id="t2" queue />);
  expect((await screen.findByTestId('review-queue-position')).textContent).toBe('2 of 3');
  fireEvent.click(screen.getByTestId('review-queue-next'));
  expect(location.hash).toBe('#/trades/t3?queue=review');
  fireEvent.click(screen.getByTestId('review-queue-previous'));
  expect(location.hash).toBe('#/trades/t1?queue=review');
});

test('a completed trade stays in place; with none after it, the queue says it is done', async () => {
  sessionStorage.setItem('review-queue', JSON.stringify(['t1', 't2', 't3']));
  // t2 is done and t3 was completed elsewhere: only t1 still waits
  detail('t2', waiting('t1'));
  render(<TradeDetail id="t2" queue />);
  expect((await screen.findByTestId('review-queue-position')).textContent).toBe('2 of 2');
  expect(screen.getByTestId('review-queue-next')).toHaveProperty('disabled', true);
  expect(screen.getByTestId('review-queue-done').textContent).toContain('Back to the trades');
});
