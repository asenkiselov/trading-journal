import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { csvLines, downloads } from '@/test/downloads';
import { server } from '@/test/server';
import { group } from './fixtures';
import { StatisticsPage } from './StatisticsPage';
import type { Mistakes } from './types';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

// all figures made up
const NOTHING = { provisional: false, reasons: [] };
const answer = (over: Partial<Mistakes> = {}): Mistakes => ({
  filter: { from: null, to: null, setupId: null, direction: null },
  overall: [
    group({ key: 'clean', label: 'Clean', net: '300.00', expectancy: '25.00' }),
    group({
      key: 'broken',
      label: 'With a break',
      trades: 4,
      net: '-80.00',
      expectancy: '-20.00',
      small: true,
    }),
  ],
  byRule: [group({ key: 'noStop', label: 'noStop', trades: 3, small: true })],
  byTag: [
    group({ key: 't1', label: 'Chased', trades: 2, small: true }),
    group({ key: null, label: 'No mistake tag' }),
  ],
  plans: [
    group({ key: 'planned', label: 'Planned' }),
    group({ key: 'unplanned', label: 'Unplanned', trades: 2, small: true }),
    group({ key: 'unchecked', label: 'Not checked', trades: 5, small: true }),
  ],
  provisional: NOTHING,
  ...over,
});

function open(body: Mistakes) {
  server({
    'GET /api/statistics': [200, { provisional: NOTHING }],
    'GET /api/setups': [200, { items: [] }],
    'GET /api/statistics/mistakes': [200, body],
  });
  render(<StatisticsPage />);
  fireEvent.click(screen.getByTestId('statistics-view-mistakes'));
}

const section = (name: string) => screen.getByRole('region', { name });
const labels = (name: string) =>
  within(section(name))
    .getAllByTestId('mistakes-row')
    .map((r) => within(r).getAllByRole('cell')[0].textContent);

test('clean against broken, then rules by their names, tags and plans', async () => {
  open(answer());
  await screen.findAllByTestId('mistakes-row');
  expect(labels('Clean against with a break')).toEqual(['Clean', 'With a breaksmall sample']);
  expect(labels('By rule broken')).toEqual(['No stopsmall sample']);
  expect(labels('By mistake tag')).toEqual(['Chasedsmall sample', 'No mistake tag']);
  expect(labels('Planned against unplanned')).toEqual([
    'Planned', 'Unplannedsmall sample', 'Not checkedsmall sample',
  ]); // prettier-ignore
  expect(screen.getByTestId('mistakes-overlap-note').textContent).toContain('more than one row');
  expect(screen.getByTestId('mistakes-plans-note').textContent).toContain('Not checked');
});

test('no breaks and no tags are said in words', async () => {
  open(answer({ byRule: [], byTag: [] }));
  expect((await screen.findByTestId('mistakes-no-breaks')).textContent).toContain('No rule');
  expect(screen.getByTestId('mistakes-no-tags').textContent).toContain('No mistake tags');
});

test('each mistakes table downloads with the names the screen shows', async () => {
  const saved = downloads();
  open(answer());
  await screen.findAllByTestId('mistakes-row');
  const buttons = screen.getAllByTestId('mistakes-csv');
  expect(buttons.map((b) => b.getAttribute('data-id'))).toEqual([
    'overall',
    'rule',
    'tag',
    'plans',
  ]);
  fireEvent.click(buttons[1]);
  expect(saved[0].name).toMatch(/^mistakes-rule-\d{4}-\d{2}-\d{2}\.csv$/);
  const [head, row] = await csvLines(saved[0]);
  expect(head.startsWith('Group,Trades,')).toBe(true);
  // the rule's name, as in the table, not its key
  const shown = within(screen.getAllByTestId('mistakes-row')[2]).getAllByRole('cell')[0];
  expect(row.split(',')[0]).toBe(shown.textContent!.replace('small sample', ''));
  expect(row.split(',')[0]).not.toBe('noStop');
});
