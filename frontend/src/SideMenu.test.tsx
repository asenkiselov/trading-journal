import { afterEach, expect, test, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { SideMenu } from './SideMenu';
import { server } from './test/server';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const counts = (unexplained: number) => ({
  'GET /api/breaks': [200, { items: [], counts: { unexplained, explained: 0, corrected: 0 } }] as [
    number,
    unknown,
  ],
  'GET /api/agent-entries': [200, { items: [], pending: 0 }] as [number, unknown],
});

test('the screens are grouped by what you go to them for', () => {
  server(counts(0));
  render(<SideMenu current="trades" />);
  const nav = screen.getByRole('navigation', { name: 'Main' });
  const groups = within(nav).getAllByRole('list');
  expect(groups.map((g) => g.getAttribute('aria-label'))).toEqual(['Today', 'Analysis', 'Set-up']);
  expect(
    within(groups[0])
      .getAllByRole('link')
      .map((a) => a.textContent),
  ).toEqual(['Trades', 'Breaks', 'From agents']);
  expect(screen.getByTestId('nav-limits').closest('ul')).toBe(groups[2]);
});

test('on a narrow window the menu opens and closes, naming the screen you are on', async () => {
  server(counts(2));
  render(<SideMenu current="statistics" />);
  const toggle = screen.getByTestId('nav-toggle');
  expect(toggle.textContent).toContain('Statistics');
  expect(toggle.getAttribute('aria-expanded')).toBe('false');
  // a break without a reason is seen even with the menu closed
  expect(await within(toggle).findByText(/2/)).toBeTruthy();
  fireEvent.click(toggle);
  expect(toggle.getAttribute('aria-expanded')).toBe('true');
  expect(screen.getByTestId('nav-items').dataset.open).toBe('true');
  fireEvent.click(toggle);
  expect(screen.getByTestId('nav-items').dataset.open).toBe('false');
});
