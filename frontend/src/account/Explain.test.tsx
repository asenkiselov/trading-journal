import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { server } from '@/test/server';
import { Explain } from './Explain';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const PATH = 'GET /api/account/explain?broker=ibkr&account=U0000001';

test('says since when and what may make it up, closest first (CAP-P1-002)', async () => {
  server({
    [PATH]: [
      200,
      {
        since: '2024-03-05',
        change: '30.00',
        summary: 'Since 2024-03-05 the app is 30.00 USD above IBKR; that day it moved by 30.00.',
        suggestions: [
          {
            date: '2024-03-05',
            kind: 'deposit',
            amount: '30.00',
            text: 'deposit of 30 USD, added by hand',
            close: true,
          },
          {
            date: '2024-03-04',
            kind: 'commission',
            amount: '1.00',
            text: 'commission of 1 on buy 10 AAA',
            close: false,
          },
        ],
        notCounted: ['dividend of 5 GBP on 2024-03-05: no dollar rate'],
        skipped: ['AAA: something was not stored <b>'],
      },
    ],
  });
  render(<Explain broker="ibkr" account="U0000001" />);
  expect((await screen.findByTestId('explain-summary')).textContent).toContain('Since 2024-03-05');
  const rows = screen.getAllByTestId('explain-suggestion');
  expect(rows[0].textContent).toBe(
    '2024-03-05: deposit of 30 USD, added by hand (30.00 USD, about the same as the move)',
  );
  expect(rows[1].textContent).toBe('2024-03-04: commission of 1 on buy 10 AAA (1.00 USD)');
  // shown as text, never as markup
  expect(screen.getByTestId('explain-skipped').textContent).toContain('<b>');
  expect(screen.getByTestId('explain-skipped').textContent).toContain('for any of your accounts');
  expect(screen.getByTestId('explain-not-counted').textContent).toContain('no dollar rate');
  expect(screen.getByText(/Nothing is changed/)).toBeTruthy();
});

test('nothing to explain shows nothing', async () => {
  const sent = server({
    [PATH]: [
      200,
      { since: null, change: null, summary: null, suggestions: [], notCounted: [], skipped: [] },
    ],
  });
  const { container } = render(<Explain broker="ibkr" account="U0000001" />);
  await vi.waitFor(() => expect(sent.calls.length).toBe(1));
  expect(container.textContent).toBe('');
});
