import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { fill, server, trade, tranche } from '@/test/server';
import { clearDrafts } from './drafts';
import { TradeDetail } from './TradeDetail';

afterEach(() => {
  cleanup();
  clearDrafts();
  vi.unstubAllGlobals();
});

const open = (value: unknown, status = 200) => {
  server({
    'GET /api/trades/t1': [status, value],
    'GET /api/setups': [200, { items: [] }],
  });
  render(<TradeDetail id="t1" />);
};

test('shows the figures, each entry and add, and every fill', async () => {
  open(
    trade({
      tranches: [tranche(), tranche({ id: 'tr2', key: 'o2', quantity: '5' })],
      fills: [1, 2, 3, 4, 5, 6].map((n) => fill({ id: `f${n}`, side: n > 1 ? 'sell' : 'buy' })),
    }),
  );
  expect((await screen.findByTestId('trade-detail-summary')).textContent).toContain('4%');
  const parts = screen.getAllByTestId('tranche-card');
  expect(parts.map((p) => p.querySelector('h3')!.textContent)).toEqual(['Entry', 'Add 1']);
  expect(screen.getAllByTestId('fill-row')).toHaveLength(6);
});

test('a corrected fill shows the original too, and a typed one is marked', async () => {
  open(
    trade({
      fills: [
        fill({
          price: '51',
          adjustments: [
            {
              quantity: null,
              price: '51',
              commission: null,
              executedAt: null,
              reason: 'typo',
              createdAt: '2024-03-05T10:00:00+00:00',
            },
          ],
        }),
        fill({ id: 'f2', source: 'manual' }),
      ],
    }),
  );
  const [corrected, typed] = await screen.findAllByTestId('fill-row');
  expect(corrected.textContent).toContain('51');
  expect(corrected.textContent).toContain('was 50');
  expect(corrected.textContent).toContain('typo');
  expect(typed.textContent).toContain('Manual');
});

test('says why it needs review', async () => {
  open(
    trade({
      tranches: [
        tranche({ originalStop: '45', currentStop: '45', stopConfirmed: true }),
        tranche({ id: 'tr2', key: 'o2' }),
      ],
      conflict: { stops: [{ tranche: 'tr1', prices: ['44', '45'] }], notes: ['one', 'two'] },
      error: 'The stop must be below the entry price.',
    }),
  );
  const text = (await screen.findByTestId('trade-review-reasons')).textContent!;
  expect(text).toContain('No setup');
  expect(text).toContain('Add 1 has no stop');
  expect(text).not.toContain('Entry has no stop');
  expect(text).toContain('44, 45');
  expect(text).toContain('notes disagree');
  expect(text).toContain('must be below');
});

test('a trade that is not there has a way back', async () => {
  open({ detail: 'Not found.' }, 404);
  const missing = await screen.findByTestId('trade-detail-empty');
  expect(missing.querySelector('a')!.getAttribute('href')).toBe('#/trades');
});

test('notes are shown as text, never as markup', async () => {
  open(trade({ notes: '<img src=x onerror=alert(1)>' }));
  const notes = (await screen.findByTestId('complete-notes')) as HTMLTextAreaElement;
  expect(notes.value).toBe('<img src=x onerror=alert(1)>');
  expect(document.querySelector('img')).toBeNull();
});

test('a disagreement about stops names the entry it is about', async () => {
  open(
    trade({
      tranches: [tranche(), tranche({ id: 'tr2', key: 'o2' })],
      conflict: { stops: [{ tranche: 'tr2', prices: ['44', '45'] }] },
    }),
  );
  expect((await screen.findByTestId('trade-review-reasons')).textContent).toContain(
    'stops disagree for Add 1',
  );
});

test('a voided trade still shows what the user wrote', async () => {
  open(trade({ status: 'voided', voidReason: 'twice', notes: 'what I saw', noPlan: true }));
  const kept = await screen.findByTestId('trade-voided');
  expect(kept.textContent).toContain('what I saw');
  expect(kept.textContent).toContain('No plan');
});

test('an address that is not a trade is not found, and dates are labelled Eastern', async () => {
  open({ detail: [] }, 422);
  expect(await screen.findByTestId('trade-detail-empty')).toBeTruthy();
  cleanup();
  open(trade());
  expect((await screen.findByTestId('trade-detail-summary')).textContent).toContain(
    'Entered (US Eastern)',
  );
});

test('leads with the result: net, its share of the entry value and R', async () => {
  open(trade({ net: '-96.00', netPercent: '-0.0183', r: '-0.48', result: 'loss' }));
  const result = await screen.findByTestId('trade-detail-result');
  expect(result.textContent).toContain('-96.00');
  expect(result.textContent).toContain('-1.83%');
  expect(result.textContent).toContain('-0.48 R');
  // the figures sit in named groups, so each can be found by what it is about
  const summary = screen.getByTestId('trade-detail-summary');
  expect([...summary.querySelectorAll('h3')].map((h) => h.textContent)).toEqual([
    'Dates',
    'Size',
    'Money',
    'Risk',
  ]);
});

test('an open trade says how much is still open instead of a result', async () => {
  open(trade({ status: 'open', result: 'open', openQuantity: '40', exitDate: null }));
  expect((await screen.findByTestId('trade-detail-result')).textContent).toContain(
    '40 shares still open',
  );
});

test('what needs review is a list of things to settle', async () => {
  open(trade({ tranches: [tranche({ originalStop: null })] }));
  const reasons = await screen.findByTestId('trade-review-reasons');
  expect(reasons.querySelectorAll('li[data-testid="review-reason"]').length).toBe(2);
  expect(reasons.textContent).toContain('2 things to settle');
});
