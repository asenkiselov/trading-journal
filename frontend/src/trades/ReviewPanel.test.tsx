import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { useState } from 'react';
import { afterEach, expect, test, vi } from 'vitest';
import { server, setup, trade } from '@/test/server';
import type { TradeDetail } from '@/types';
import { clearDrafts, keepDraft } from './drafts';
import { ReviewPanel } from './ReviewPanel';

afterEach(() => {
  cleanup();
  clearDrafts();
  vi.unstubAllGlobals();
});

const reasons = [
  200,
  {
    items: [
      setup({ id: 'r1', name: 'sell rule' }),
      setup({ id: 'r2', name: 'gone soon', retired: true }),
    ],
  },
] as [number, unknown];
const tags = [
  200,
  {
    items: [
      setup({ id: 'm1', name: 'oversized' }),
      setup({ id: 'm2', name: 'chased entry' }),
      setup({ id: 'm3', name: 'old one', retired: true }),
    ],
  },
] as [number, unknown];

function open(
  value: TradeDetail = trade(),
  patch: [number, unknown] = [200, trade()],
  stale = false,
) {
  const api = server({
    'GET /api/exit-reasons': reasons,
    'GET /api/mistake-tags': tags,
    'PATCH /api/trades/t1': patch,
  });
  function Page() {
    const [current, set] = useState(value);
    return <ReviewPanel trade={current} stale={stale} onSaved={set} />;
  }
  const view = render(<Page />);
  return { api, view };
}

const field = (id: string) => screen.getByTestId(id) as HTMLInputElement;
const tag = async (name: string) => (await screen.findByLabelText(name)) as HTMLInputElement;
const save = () => fireEvent.click(screen.getByTestId('review-save'));

test('saves only what was changed', async () => {
  const { api } = open(trade(), [200, trade({ lesson: 'wait', mistakeTagIds: ['m1'] })]);
  fireEvent.click(await tag('oversized'));
  fireEvent.change(field('review-lesson'), { target: { value: 'wait' } });
  expect(screen.getByTestId('review-unsaved')).toBeTruthy();
  save();
  await waitFor(() => expect(screen.queryByTestId('review-unsaved')).toBeNull());
  expect(api.sent('PATCH')[0].body).toEqual({ lesson: 'wait', mistakeTagIds: ['m1'] });
  expect((await tag('oversized')).checked).toBe(true);
});

test('offers retired entries only to a trade that has them', async () => {
  open();
  await tag('oversized');
  expect(screen.queryByLabelText('old one (retired)')).toBeNull();
  cleanup();
  open(trade({ mistakeTagIds: ['m3'] }));
  expect((await tag('old one (retired)')).checked).toBe(true);
});

test('chooses and clears the exit reason', async () => {
  const { api } = open(trade({ exitReasonId: 'r1', exitReason: 'sell rule' }));
  await tag('oversized');
  expect(field('review-exit-reason').value).toBe('r1');
  fireEvent.change(field('review-exit-reason'), { target: { value: '' } });
  save();
  await waitFor(() => expect(api.sent('PATCH')).toHaveLength(1));
  expect(api.sent('PATCH')[0].body).toEqual({ exitReasonId: null });
});

test('a failed save keeps what was typed, also after leaving the page', async () => {
  const { view } = open(trade(), [500, {}]);
  await tag('oversized');
  fireEvent.change(field('review-lesson'), { target: { value: 'keep me' } });
  save();
  await screen.findByTestId('review-error');
  view.unmount();
  open();
  await tag('oversized');
  expect(field('review-lesson').value).toBe('keep me');
});

test('an out of date page cannot be saved', async () => {
  open(trade({ changedSinceReview: true, lesson: 'x' }), [200, trade()], true);
  await tag('oversized');
  expect(field('review-save').disabled).toBe(true);
  expect(field('review-confirm').disabled).toBe(true);
});

test('a trade changed since its review can be confirmed', async () => {
  const { api } = open(trade({ changedSinceReview: true, lesson: 'x' }), [
    200,
    trade({ lesson: 'x' }),
  ]);
  await screen.findByTestId('review-changed');
  fireEvent.click(screen.getByTestId('review-confirm'));
  await waitFor(() => expect(screen.queryByTestId('review-changed')).toBeNull());
  expect(api.sent('PATCH')[0].body).toEqual({ reviewed: true });
});

test('confirming keeps what is being typed and leaves a disagreement', async () => {
  const changed = trade({
    changedSinceReview: true,
    lesson: 'early',
    conflict: { lesson: ['early', 'late'] },
  });
  const { api } = open(changed, [200, { ...changed, changedSinceReview: false }]);
  await tag('oversized');
  fireEvent.change(field('review-lesson'), { target: { value: 'a long new lesson' } });
  fireEvent.click(screen.getByTestId('review-confirm'));
  await waitFor(() => expect(screen.queryByTestId('review-changed')).toBeNull());
  expect(api.sent('PATCH')[0].body).toEqual({ reviewed: true });
  expect(field('review-lesson').value).toBe('a long new lesson');
  expect(screen.getByTestId('review-unsaved')).toBeTruthy();
});

test('a drafted tag that is gone or retired does not block saving', async () => {
  keepDraft('t1/review', { mistakeTagIds: ['m3', 'deleted'], exitReasonId: 'deleted' });
  const { api } = open();
  const old = await tag('old one (retired)');
  expect(old.checked).toBe(true);
  fireEvent.click(old);
  save();
  await waitFor(() => expect(screen.queryByTestId('review-unsaved')).toBeNull());
  expect(api.sent('PATCH')).toHaveLength(0);
});

test('a disagreement can offer a retired reason', async () => {
  open(trade({ exitReasonId: 'r1', conflict: { exitReasonId: ['r1', 'r2'] } }));
  await tag('oversized');
  const choices = [...field('review-exit-reason').querySelectorAll('option')];
  expect(choices.map((o) => o.textContent)).toContain('gone soon (retired)');
});

test('disagreements after a sync can be settled', async () => {
  const { api } = open(
    trade({
      lesson: 'early',
      exitReasonId: 'r1',
      conflict: { lesson: ['early', 'late'], exitReasonId: ['r1', 'gone'] },
    }),
  );
  await tag('oversized');
  expect(screen.getByTestId('review-conflict-lesson').textContent).toContain('late');
  expect(screen.getByTestId('review-conflict-reason').textContent).toContain('sell rule');
  fireEvent.click(screen.getByTestId('review-keep-lesson'));
  await waitFor(() => expect(api.sent('PATCH')).toHaveLength(1));
  expect(api.sent('PATCH')[0].body).toEqual({ lesson: 'early' });
});

test('a voided trade shows its review and offers no change', () => {
  open(
    trade({
      status: 'voided',
      lesson: 'typed twice',
      exitReason: 'sell rule',
      mistakeTags: ['oversized'],
    }),
  );
  const text = screen.getByTestId('review-voided').textContent!;
  for (const shown of ['typed twice', 'sell rule', 'oversized']) expect(text).toContain(shown);
  expect(screen.queryByTestId('review-save')).toBeNull();
});
