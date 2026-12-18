import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { server } from '@/test/server';
import { ResearchPanel } from './ResearchPanel';
import type { AnalysisDetail, AnalysisItem } from './types';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const LIST = '/api/analyses?subject=ticker&symbol=AAA';

const item = (over: Partial<AnalysisItem> = {}): AnalysisItem => ({
  id: 'a1',
  key: 'k',
  subject: 'ticker',
  symbol: 'AAA',
  type: 'setup',
  period: null,
  planId: 'p1',
  tradeId: null,
  versions: 2,
  author: 'agent:desk',
  newTicker: true,
  mine: true,
  shared: false,
  sharedBy: null,
  latest: {
    number: 2,
    date: '2024-01-02',
    verdict: 'FAIL',
    title: 'Made-up setup',
    author: 'agent:desk',
    createdAt: '2024-01-02T15:00:00+00:00',
    files: [],
  },
  ...over,
});

const version = (
  number: number,
  markdown: string,
  files: AnalysisDetail['versions'][0]['files'] = [],
) => ({
  ...item().latest,
  number,
  markdown,
  files,
  blocks: null,
  shareProposed: false,
});

const detail: AnalysisDetail = {
  ...item(),
  count: 2,
  note: 'Stored content',
  versions: [
    version(2, '## Newer\n\n<script>alert(1)</script>', [
      { id: 'f1', name: 'chart.png', contentType: 'image/png', size: 10 },
      { id: 'f2', name: 'report.pdf', contentType: 'application/pdf', size: 2048 },
    ]),
    version(1, 'the first text'),
  ],
};

test('lists research with its type, date, author, verdict and versions', async () => {
  server({ [`GET ${LIST}`]: [200, { items: [item()], note: '' }] });
  render(<ResearchPanel symbol="AAA" planId="p1" />);
  const row = await screen.findByTestId('research-list-row');
  expect(row.textContent).toContain('Made-up setup');
  expect(row.textContent).toContain('Setup · 2024-01-02 · agent:desk · FAIL · 2 versions');
  expect(row.textContent).toContain('new ticker');
  expect(row.textContent).toContain('on this plan');
});

test('opens the latest version safely, with files, and older versions on request', async () => {
  server({
    [`GET ${LIST}`]: [200, { items: [item()], note: '' }],
    'GET /api/analyses/a1': [200, detail],
  });
  const { container } = render(<ResearchPanel symbol="AAA" />);
  fireEvent.click(await screen.findByTestId('research-open'));
  const shown = await screen.findByTestId('research-version');
  expect(shown.dataset.number).toBe('2');
  // the Markdown is loaded when first shown
  expect(await within(shown).findByRole('heading', { name: 'Newer' })).toBeTruthy();
  expect(container.querySelector('script')).toBeNull();
  const image = within(shown).getByRole('img', { name: 'chart.png' });
  expect(image.getAttribute('src')).toBe('/api/analysis-files/f1');
  const pdf = within(shown).getByRole('link', { name: /report\.pdf/ });
  expect(pdf.getAttribute('href')).toBe('/api/analysis-files/f2');
  expect(pdf.hasAttribute('download')).toBe(true);
  fireEvent.click(screen.getByRole('button', { name: 'Version 1' }));
  await waitFor(() =>
    expect(screen.getByTestId('research-version').textContent).toContain('the first text'),
  );
});

test('says when there is no research, and shows a failure', async () => {
  server({ [`GET ${LIST}`]: [200, { items: [], note: '' }] });
  render(<ResearchPanel symbol="AAA" />);
  expect(await screen.findByTestId('research-empty')).toBeTruthy();
  cleanup();
  server({ [`GET ${LIST}`]: [500, { detail: 'Broken.' }] });
  render(<ResearchPanel symbol="AAA" />);
  expect(await screen.findByTestId('research-error')).toBeTruthy();
});

test('words search the research; nothing found is said; clearing shows all again', async () => {
  const found = item({ id: 'a2', latest: { ...item().latest, title: 'Made-up flag' } });
  const api = server({
    [`GET ${LIST}`]: [200, { items: [item(), found], note: '' }],
    [`GET ${LIST}&q=made-up%20flag`]: [200, { items: [found], note: '' }],
    [`GET ${LIST}&q=nowhere`]: [200, { items: [], note: '' }],
  });
  render(<ResearchPanel symbol="AAA" />);
  expect(await screen.findAllByTestId('research-list-row')).toHaveLength(2);
  const box = screen.getByRole('searchbox', { name: 'Search research on AAA' });
  fireEvent.change(box, { target: { value: '  made-up   flag ' } });
  fireEvent.submit(box);
  await waitFor(() => expect(screen.getAllByTestId('research-list-row')).toHaveLength(1));
  fireEvent.change(box, { target: { value: 'nowhere' } });
  fireEvent.submit(box);
  expect((await screen.findByTestId('research-search-empty')).textContent).toBe(
    'Nothing found for “nowhere”.',
  );
  expect(screen.queryByTestId('research-empty')).toBeNull();
  fireEvent.click(screen.getByTestId('research-search-clear'));
  await waitFor(() => expect(screen.getAllByTestId('research-list-row')).toHaveLength(2));
  expect((box as HTMLInputElement).value).toBe('');
  expect(api.calls.filter((c) => c.path.includes('q=')).length).toBe(2);
});

test('a search of more than 10 words is held back with a reason', async () => {
  const api = server({ [`GET ${LIST}`]: [200, { items: [item()], note: '' }] });
  render(<ResearchPanel symbol="AAA" />);
  await screen.findByTestId('research-list-row');
  const box = screen.getByTestId('research-search');
  fireEvent.change(box, {
    target: { value: Array.from({ length: 11 }, (_, i) => `w${i}`).join(' ') },
  });
  fireEvent.submit(box);
  expect((await screen.findByTestId('research-search-error')).textContent).toBe(
    'Search for 1 to 10 words.',
  );
  expect(api.calls.some((c) => c.path.includes('q='))).toBe(false);
});

test('a search over 200 characters says so, and typing again clears it', async () => {
  const api = server({ [`GET ${LIST}`]: [200, { items: [item()], note: '' }] });
  render(<ResearchPanel symbol="AAA" />);
  await screen.findByTestId('research-list-row');
  const box = screen.getByTestId('research-search');
  fireEvent.change(box, { target: { value: 'x'.repeat(201) } });
  fireEvent.submit(box);
  expect((await screen.findByTestId('research-search-error')).textContent).toBe(
    'Search for at most 200 characters.',
  );
  expect(box.getAttribute('aria-invalid')).toBe('true');
  fireEvent.change(box, { target: { value: 'x' } });
  expect(screen.queryByTestId('research-search-error')).toBeNull();
  expect(api.calls.some((c) => c.path.includes('q='))).toBe(false);
});
