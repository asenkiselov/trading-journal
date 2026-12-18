import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { server } from '@/test/server';
import { PeriodReturn, periodOf } from './PeriodReturn';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test('month, quarter and year are calendar bounds around the day chosen', () => {
  expect(periodOf('month', '2024-02-10')).toEqual({ from: '2024-02-01', to: '2024-02-29' });
  expect(periodOf('quarter', '2024-05-31')).toEqual({ from: '2024-04-01', to: '2024-06-30' });
  expect(periodOf('quarter', '2024-12-01')).toEqual({ from: '2024-10-01', to: '2024-12-31' });
  expect(periodOf('year', '2024-07-04')).toEqual({ from: '2024-01-01', to: '2024-12-31' });
});

const answer = (over = {}) => ({
  from: '2024-01-01',
  to: '2024-03-31',
  firstDay: '2024-01-02',
  lastDay: '2024-03-28',
  baseDay: '2023-12-29',
  return: '0.0525',
  approximate: false,
  why: null,
  ...over,
});

test('shows the return of the period picked (CAP-P1-001)', async () => {
  const sent = server({
    'GET /api/account/returns?broker=ibkr&account=U0000001&from=2024-01-01&to=2024-03-31': [
      200,
      answer(),
    ],
  });
  render(<PeriodReturn broker="ibkr" account="U0000001" today="2024-02-15" />);
  fireEvent.change(screen.getByLabelText('Period'), { target: { value: 'quarter' } });
  expect((await screen.findByTestId('period-return-value')).textContent).toBe('5.25%');
  expect(screen.getByTestId('period-return-days').textContent).toBe(
    'From the close of 2023-12-29 to 2024-03-28.',
  );
  expect(sent.calls.at(-1)!.path).toContain('from=2024-01-01&to=2024-03-31');
});

test('no figure says why; an approximate one says so', async () => {
  server({
    'GET /api/account/returns?broker=ibkr&account=U0000001&from=2024-02-01&to=2024-02-29': [
      200,
      answer({ return: null, why: 'There is no account value in this period.' }),
    ],
    'GET /api/account/returns?broker=ibkr&account=U0000001&from=2024-01-01&to=2024-12-31': [
      200,
      answer({ approximate: true }),
    ],
  });
  render(<PeriodReturn broker="ibkr" account="U0000001" today="2024-02-15" />);
  expect((await screen.findByTestId('period-return-why')).textContent).toBe(
    'There is no account value in this period.',
  );
  fireEvent.change(screen.getByLabelText('Period'), { target: { value: 'year' } });
  expect((await screen.findByTestId('period-return-value')).textContent).toBe(
    '5.25% (approximate)',
  );
});

test('a custom period uses the days given', async () => {
  const sent = server({
    'GET /api/account/returns?broker=ibkr&account=U0000001&from=2024-02-01&to=2024-02-29': [
      200,
      answer(),
    ],
    'GET /api/account/returns?broker=ibkr&account=U0000001&from=2024-01-05&to=2024-01-20': [
      200,
      answer({ return: '-0.01' }),
    ],
  });
  render(<PeriodReturn broker="ibkr" account="U0000001" today="2024-02-15" />);
  fireEvent.change(screen.getByLabelText('Period'), { target: { value: 'custom' } });
  fireEvent.change(screen.getByLabelText('From'), { target: { value: '2024-01-05' } });
  fireEvent.change(screen.getByLabelText('To'), { target: { value: '2024-01-20' } });
  expect((await screen.findByTestId('period-return-value')).textContent).toBe('-1%');
  expect(sent.calls.at(-1)!.path).toContain('from=2024-01-05&to=2024-01-20');
});

test('a backwards custom period says so and asks for nothing', async () => {
  const sent = server({
    'GET /api/account/returns?broker=ibkr&account=U0000001&from=2024-02-01&to=2024-02-29': [
      200,
      answer(),
    ],
  });
  render(<PeriodReturn broker="ibkr" account="U0000001" today="2024-02-15" />);
  expect(screen.getByTestId('period-return-bounds').textContent).toBe('2024-02-01 to 2024-02-29');
  await screen.findByTestId('period-return-value');
  const before = sent.calls.length;
  fireEvent.change(screen.getByLabelText('Period'), { target: { value: 'custom' } });
  fireEvent.change(screen.getByLabelText('From'), { target: { value: '2024-01-20' } });
  fireEvent.change(screen.getByLabelText('To'), { target: { value: '2024-01-05' } });
  expect(screen.getByRole('alert').textContent).toBe('The first day comes after the last.');
  expect(sent.calls.length).toBe(before);
});
