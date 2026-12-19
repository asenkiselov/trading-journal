import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { server } from '@/test/server';
import { AccountPage } from './AccountPage';
import type { Account, AccountState, CashItem } from './types';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const account = (over: Partial<Account> = {}): Account => ({
  broker: 'ibkr',
  account: 'U0000001',
  asOf: '2024-03-05',
  value: '1063.00',
  valueEur: '850.40',
  realized: '999.00',
  appValue: '1063.00',
  initialCapital: { date: '2024-03-04', amount: '1000.00' },
  netPutIn: '1000.00',
  result: '63.00',
  return: '0.063',
  approximate: false,
  difference: '0.00',
  matches: true,
  components: {
    realized: '999.00',
    unrealized: '60.00',
    dividendAccrual: '5.00',
    interestAccrual: '-1.00',
    revaluation: '0.00',
  },
  borrow: { fees: '0.00', charged: '0.00' },
  problems: [],
  ...over,
});

const item = (over: Partial<CashItem> = {}): CashItem => ({
  id: null,
  broker: 'ibkr',
  account: 'U0000001',
  kind: 'deposit',
  day: '2024-03-04',
  amount: '1000',
  currency: 'USD',
  usd: '1000.00',
  source: 'ibkr',
  note: '<img src=x>',
  symbol: '',
  voided: false,
  counted: true,
  ...over,
});

const state = (over: Partial<AccountState> = {}): AccountState => ({
  accounts: [account()],
  items: [item()],
  questions: [],
  ...over,
});

const reply = (over: Partial<AccountState> = {}) => ({
  'GET /api/account': [200, state(over)] as [number, unknown],
});

test('shows the figures with their date, and that they match', async () => {
  server(reply());
  render(<AccountPage />);
  const figures = (await screen.findByTestId('account-figures')).textContent!;
  for (const part of ['2024-03-05', '1,063.00', '850.40', '999.00', '6.3%', '63.00'])
    expect(figures).toContain(part);
  expect(screen.getByTestId('account-difference').textContent).toContain('Matches IBKR');
  expect(screen.getByTestId('account-cash').textContent).toContain('<img src=x>');
});

test('warns with every part of a difference and its problems', async () => {
  server(
    reply({
      accounts: [account({ difference: '23.00', matches: false, problems: ['No price for AAA.'] })],
    }),
  );
  render(<AccountPage />);
  const warning = await screen.findByRole('alert');
  for (const part of ['23.00', 'Realized', '60.00', '5.00', '-1.00', 'No price for AAA.'])
    expect(warning.textContent).toContain(part);
});

test('a figure that cannot be worked out is said, not shown as zero', async () => {
  server(
    reply({
      accounts: [
        account({
          value: null,
          valueEur: null,
          return: null,
          result: null,
          difference: null,
          matches: null,
        }),
      ],
    }),
  );
  render(<AccountPage />);
  const figures = (await screen.findByTestId('account-figures')).textContent!;
  expect(figures).toContain('not available');
  expect(screen.getByTestId('account-difference').textContent).toContain('cannot be checked');
});

test('adds an item, showing why the server refused it', async () => {
  const calls = server({
    ...reply(),
    'POST /api/account/cash': [
      [422, { detail: [] }],
      [201, state()],
    ],
  });
  render(<AccountPage />);
  fireEvent.click(await screen.findByTestId('account-add'));
  const modal = screen.getByTestId('account-cash-modal');
  fireEvent.change(within(modal).getByTestId('account-cash-kind'), {
    target: { value: 'dividend' },
  });
  fireEvent.change(within(modal).getByTestId('account-cash-day'), {
    target: { value: '2024-03-05' },
  });
  fireEvent.change(within(modal).getByTestId('account-cash-amount'), { target: { value: '12' } });
  fireEvent.click(within(modal).getByTestId('account-cash-save'));
  expect((await within(modal).findByTestId('account-cash-error')).textContent).toContain(
    'Check the values',
  );
  fireEvent.click(within(modal).getByTestId('account-cash-save'));
  await waitFor(() => expect(screen.queryByTestId('account-cash-modal')).toBeNull());
  expect(calls.sent('POST')[0].body).toEqual({
    broker: 'ibkr',
    account: 'U0000001',
    kind: 'dividend',
    day: '2024-03-05',
    amount: '12',
    currency: 'USD',
    note: '',
  });
});

test('only an item typed by hand can be edited or voided', async () => {
  const calls = server({
    ...reply({ items: [item(), item({ id: 'm1', source: 'manual', note: 'mine' })] }),
    'POST /api/account/cash/m1/void': [200, state()],
  });
  render(<AccountPage />);
  await screen.findByTestId('account-cash');
  expect(screen.getAllByTestId('account-cash-edit')).toHaveLength(1);
  fireEvent.click(screen.getByTestId('account-cash-void'));
  await waitFor(() => expect(calls.sent('POST')).toHaveLength(1));
});

test('asks once about a possible duplicate', async () => {
  const calls = server({
    ...reply({
      questions: [{ manualId: 'm1', reference: 'c1', item: item({ id: 'm1', source: 'manual' }) }],
    }),
    'POST /api/account/cash/m1/match': [200, state()],
  });
  render(<AccountPage />);
  fireEvent.click(await screen.findByTestId('account-match-same'));
  await waitFor(() => expect(calls.sent('POST')[0].body).toEqual({ reference: 'c1', same: true }));
});

test('says when there is nothing yet', async () => {
  server(reply({ accounts: [], items: [] }));
  render(<AccountPage />);
  expect(await screen.findByTestId('account-empty')).toBeTruthy();
});

test('shows each amount in dollars, or that there is no rate', async () => {
  server(reply({ items: [item({ currency: 'GBP', amount: '5', usd: null })] }));
  render(<AccountPage />);
  const list = await screen.findByTestId('account-cash');
  expect(list.textContent).toContain('no rate');
});

test('the figures are ruled rows with the value on the right; a missing value has no currency', async () => {
  server(reply({ accounts: [account({ value: null, valueEur: null })] }));
  render(<AccountPage />);
  const figures = await screen.findByTestId('account-figures');
  expect(figures.textContent).not.toContain('not available USD');
  const value = within(figures).getByText('not available', { selector: 'dd' });
  expect(value.className).toContain('text-right');
});

test('the row actions on cash items and duplicate questions are outlined', async () => {
  server(
    reply({
      items: [item({ id: 'c1', source: 'manual' })],
      questions: [
        {
          manualId: 'c1',
          reference: 'r1',
          item: item({ id: 'c1', source: 'manual' }),
        },
      ],
    }),
  );
  render(<AccountPage />);
  for (const id of ['account-cash-edit', 'account-cash-void', 'account-match-same'])
    expect((await screen.findByTestId(id)).className).toContain('border');
});
