import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import App from './App';
import { ThemeProvider } from './theme';

let systemDark = false;

beforeEach(() => {
  systemDark = false;
  localStorage.clear();
  document.documentElement.className = '';
  vi.stubGlobal('matchMedia', () => ({
    matches: systemDark,
    addEventListener: () => {},
    removeEventListener: () => {},
  }));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const show = () =>
  render(
    <ThemeProvider>
      <App />
    </ThemeProvider>,
  );
const reply = (status: number, body: unknown) =>
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => new Response(JSON.stringify(body), { status })),
  );
const isDark = () => document.documentElement.classList.contains('dark');

test('shows loading while waiting', () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(() => new Promise<Response>(() => {})),
  );
  show();
  expect(screen.getByTestId('health-loading')).toBeTruthy();
});

test('shows a healthy app and database', async () => {
  reply(200, { app: 'ok', database: 'ok' });
  show();
  expect((await screen.findByTestId('health-status')).textContent).toContain('Database: ok');
});

test('says when the database is down', async () => {
  reply(503, { app: 'ok', database: 'unavailable' });
  show();
  expect((await screen.findByTestId('health-status')).textContent).toContain('unavailable');
});

test('says when the server cannot be reached', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => Promise.reject(new TypeError('offline'))),
  );
  show();
  expect(await screen.findByTestId('health-error')).toBeTruthy();
});

test('follows the system theme by default', () => {
  systemDark = true;
  reply(200, {});
  show();
  expect(isDark()).toBe(true);
});

test('a manual choice wins and is remembered', () => {
  reply(200, {});
  show();
  fireEvent.change(screen.getByTestId('theme-select'), { target: { value: 'dark' } });
  expect(isDark()).toBe(true);
  cleanup();
  document.documentElement.className = '';
  show();
  expect(isDark()).toBe(true);
});
