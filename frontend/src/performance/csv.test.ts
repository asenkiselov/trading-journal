import { expect, test } from 'vitest';
import { exitCsv, groupCsv, monthCsv, percentNumber, toCsv, weekCsv } from './csv';
import { group } from './fixtures';
import type { ExitTrade, MonthRow, WeekRow } from './types';

// all figures made up
const BOM = '﻿';
const lines = (text: string) => text.replace(BOM, '').split('\r\n');

test('a CSV starts with a byte order mark and a header, lines end in CRLF', () => {
  const text = toCsv(
    ['A', 'B'],
    [
      ['1', 2],
      [null, 'x'],
    ],
  );
  expect(text.startsWith(BOM)).toBe(true);
  expect(lines(text)).toEqual(['A,B', '1,2', ',x', '']);
});

test('commas, quotes and line breaks are quoted', () => {
  const [, row] = lines(toCsv(['A', 'B', 'C'], [['a,b', 'say "hi"', 'two\nlines']]));
  expect(row).toBe('"a,b","say ""hi""","two\nlines"');
});

test('a cell a spreadsheet would run as a formula is made text', () => {
  const risky = ['=1+1', '@SUM(A1)', '+x', '-x', '\tx', '\rx', '=HYPERLINK("a")'];
  const [, row] = lines(
    toCsv(
      risky.map((_, i) => `C${i}`),
      [risky],
    ),
  );
  expect(row).toBe(`'=1+1,'@SUM(A1),'+x,'-x,'\tx,"'\rx","'=HYPERLINK(""a"")"`);
});

test('numbers, negative ones too, stay numbers', () => {
  const [, row] = lines(toCsv(['A', 'B', 'C', 'D'], [['-12.50', '0', '1234.5', -3]]));
  expect(row).toBe('-12.50,0,1234.5,-3');
});

test('a ratio becomes its percent figure with the same digits as the screen', () => {
  expect(percentNumber('0.6667')).toBe('66.67');
  expect(percentNumber('-0.0525')).toBe('-5.25');
  expect(percentNumber('1')).toBe('100');
  expect(percentNumber('0.123456')).toBe('12.3456');
  expect(percentNumber(null)).toBeNull();
});

const week: WeekRow = {
  week: '2024-03-04',
  trades: 3,
  wins: 2,
  losses: 1,
  breakEven: 0,
  net: '1030.00',
  winRate: '0.6667',
};

test('the weekly table: the columns of the screen, plain numbers, empty for n/a', () => {
  const empty: WeekRow = { ...week, week: '2024-03-11', trades: 0, wins: 0, losses: 0,
    net: '0.00', winRate: null }; // prettier-ignore
  expect(lines(weekCsv([empty, week]))).toEqual([
    'Week of,Trades,Wins,Losses,Break-even,Net P&L,Win rate (%)',
    '2024-03-11,0,0,0,0,0.00,',
    '2024-03-04,3,2,1,0,1030.00,66.67',
    '',
  ]);
});

const month: MonthRow = {
  month: '2024-03',
  trades: 4,
  wins: 2,
  losses: 1,
  breakEven: 1,
  net: '30.00',
  winRate: '0.6667',
  averageR: { average: '0.75', counted: 3, of: 4 },
  balance: {
    start: '10000.00',
    end: '11100.40',
    endDate: '2024-03-29',
    tradeNet: '30.00',
    deposits: '1000.00',
    withdrawals: '-200.00',
    other: '270.40',
    notYetValued: null,
  },
};

test('the monthly table: R split into its parts, balances as the screen shows them', () => {
  expect(lines(monthCsv([month], true))).toEqual([
    'Month,Trades,Wins,Losses,Break-even,Net P&L,Win rate (%),Average R,R counted,Trades for R,' +
      'Start,Deposits,Withdrawals,Trade net,Other,End',
    '2024-03,4,2,1,1,30.00,66.67,0.75,3,4,10000.00,1000.00,200.00,30.00,270.40,11100.40',
    '',
  ]);
});

test('without balances, the monthly table has no balance columns', () => {
  const [head, row] = lines(monthCsv([{ ...month, balance: null }], false));
  expect(head).toBe(
    'Month,Trades,Wins,Losses,Break-even,Net P&L,Win rate (%),Average R,R counted,Trades for R',
  );
  expect(row).toBe('2024-03,4,2,1,1,30.00,66.67,0.75,3,4');
});

test('a group table: the name the screen shows, and the small-sample mark', () => {
  const rows = [group(), group({ key: 'x', label: 'x', small: true, winRate: null,
    expectancy: null, averageR: { average: null, counted: 0, of: 2 } })]; // prettier-ignore
  expect(lines(groupCsv(rows, (row) => `named ${row.label}`))).toEqual([
    'Group,Trades,Wins,Losses,Win rate (%),Net P&L,Expectancy,Average R,R counted,' +
      'Trades for R,Small sample',
    'named Long,12,7,4,63.64,120.50,10.04,0.8,10,12,no',
    'named x,12,7,4,,120.50,,,0,2,yes',
    '',
  ]);
});

const exit = (over: Partial<ExitTrade> = {}): ExitTrade => ({
  id: 't1',
  symbol: 'ZZZ',
  direction: 'short',
  entryDate: '2024-03-01',
  exitDate: '2024-03-08',
  afterDate: '2024-03-22',
  countsForR: true,
  best: { state: 'ok', price: '45.00', move: '5.00', percent: '0.1', r: '2.5' },
  worst: { state: 'ok', price: '51.00', move: '-1.00', percent: '-0.02', r: '-0.5' },
  after: { state: 'not_yet' },
  splitCheck: false,
  ...over,
});

test('exit quality: each figure as price, percent and R, or why it is missing', () => {
  const missing = exit({ id: 't2', symbol: 'YYY', direction: 'long', splitCheck: true,
    best: { state: 'no_data' }, worst: { state: 'no_data' },
    after: { state: 'ok', price: '9.00', move: '1.00', percent: '0.125', r: null } }); // prettier-ignore
  expect(lines(exitCsv([exit(), missing]))).toEqual([
    'Symbol,Direction,Entry,Exit,Best price,Best (%),Best R,Worst price,Worst (%),Worst R,' +
      'After 10 days to,After price,After (%),After R,Note',
    'ZZZ,Short,2024-03-01,2024-03-08,45.00,10,2.5,51.00,-2,-0.5,2024-03-22,,,,' +
      'After 10 days: not yet',
    'YYY,Long,2024-03-01,2024-03-08,,,,,,,2024-03-22,9.00,12.5,,' +
      'Best: no data; Worst: no data; Check: split?',
    '',
  ]);
});

test('spaces, full-width signs and a sum written like a number do not get past the guard', () => {
  const risky = [' =1+1', '\u3000=1', '\uFF1D1+1', '\uFF20x', '\uFF0Bx', '-1+2', '  -x'];
  const [, row] = lines(
    toCsv(
      risky.map((_, i) => `C${i}`),
      [risky],
    ),
  );
  expect(row.split(',').every((cell) => cell.startsWith("'"))).toBe(true);
  // a plain name stays as it is
  expect(lines(toCsv(['A'], [['Made-up name']]))[1]).toBe('Made-up name');
});

test('a month without its balance keeps the columns, empty', () => {
  const [, row] = lines(monthCsv([{ ...month, balance: null }], true));
  expect(row).toBe('2024-03,4,2,1,1,30.00,66.67,0.75,3,4,,,,,,');
});
