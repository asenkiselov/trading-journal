import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { api, whenSignedOut } from './api';
import App from './App';
import { ThemeProvider } from './theme';

let systemDark = false;

beforeEach(() => {
  systemDark = false;
  localStorage.clear();
  document.documentElement.className = '';
  location.hash = '';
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
const isDark = () => document.documentElement.classList.contains('dark');

type Reply = [status: number, body?: unknown];
const answer = ([status, body]: Reply) =>
  new Response(status === 204 ? null : JSON.stringify(body), { status });

/** Stubs the server: one reply per "METHOD /path". */
function server(replies: Record<string, Reply>) {
  const fetch = vi.fn(async (path: string, init?: RequestInit) =>
    answer(replies[`${init?.method ?? 'GET'} ${path}`] ?? [404, {}]),
  );
  vi.stubGlobal('fetch', fetch);
  return fetch;
}

const signedOut: Reply = [200, { username: null }];
const signedIn: Reply = [200, { username: 'ann' }];
const trades: Reply = [
  200,
  {
    items: [],
    notScored: [],
    totals: { closed: 0, net: '0.00', winRate: null, winLossRatio: null },
  },
];
const lists = { 'GET /api/trades': trades, 'GET /api/setups': [200, { items: [] }] as Reply };
const input = (id: string) => screen.getByTestId(id) as HTMLInputElement;

async function submit(password = 'made-up-password-1') {
  fireEvent.change(await screen.findByTestId('signin-username'), { target: { value: 'ann' } });
  fireEvent.change(input('signin-password'), { target: { value: password } });
  fireEvent.click(screen.getByTestId('signin-submit'));
}

test('shows only a loading line until the session is known', () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(() => new Promise<Response>(() => {})),
  );
  show();
  expect(screen.getByTestId('session-loading')).toBeTruthy();
  expect(screen.queryByTestId('signin-submit')).toBeNull();
  expect(screen.queryByTestId('nav-trades')).toBeNull();
});

test('signed out shows the form and no data', async () => {
  const fetch = server({ 'GET /api/sessions/current': signedOut });
  show();
  expect(await screen.findByTestId('signin-submit')).toBeTruthy();
  expect(screen.queryByTestId('nav-trades')).toBeNull();
  expect(fetch).toHaveBeenCalledTimes(1);
});

test('signing in shows the trades', async () => {
  const fetch = server({
    'GET /api/sessions/current': signedOut,
    'POST /api/sessions': signedIn,
    ...lists,
  });
  show();
  await submit();
  expect(await screen.findByTestId('trade-list-empty')).toBeTruthy();
  const post = fetch.mock.calls.find(([, init]) => init?.method === 'POST');
  expect(JSON.parse(post![1]!.body as string)).toEqual({
    username: 'ann',
    password: 'made-up-password-1',
  });
  expect(localStorage.getItem('theme')).toBe('system');
  expect(localStorage.length).toBe(1);
});

test('a refused sign-in says why and clears the password', async () => {
  server({
    'GET /api/sessions/current': signedOut,
    'POST /api/sessions': [401, { detail: 'Wrong username or password.' }],
  });
  show();
  await submit();
  const error = await screen.findByTestId('signin-error');
  expect(error.textContent).toContain('Wrong username or password.');
  expect(error.getAttribute('role')).toBe('alert');
  expect(input('signin-password').value).toBe('');
});

test('an unusable username gets a readable message', async () => {
  server({
    'GET /api/sessions/current': signedOut,
    'POST /api/sessions': [422, { detail: [] }],
  });
  show();
  await submit();
  expect((await screen.findByTestId('signin-error')).textContent).toContain('Check the username');
});

test('the button is disabled while sending', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn((_path: string, init?: RequestInit) =>
      init?.method === 'POST'
        ? new Promise<Response>(() => {})
        : Promise.resolve(answer(signedOut)),
    ),
  );
  show();
  await submit();
  await waitFor(() => expect(input('signin-submit').disabled).toBe(true));
});

test('says when the server cannot be reached', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => Promise.reject(new TypeError('offline'))),
  );
  show();
  expect((await screen.findByTestId('signin-error')).textContent).toContain('cannot be reached');
});

test('signing out returns to the form', async () => {
  server({
    'GET /api/sessions/current': signedIn,
    ...lists,
    'DELETE /api/sessions/current': [204],
  });
  show();
  fireEvent.click(await screen.findByTestId('account-signout'));
  expect(await screen.findByTestId('signin-submit')).toBeTruthy();
  expect(screen.queryByTestId('nav-trades')).toBeNull();
});

test('a 401 from any request returns to the form', async () => {
  server({ 'GET /api/sessions/current': signedIn, 'GET /api/trades': [401, {}] });
  show();
  expect(await screen.findByTestId('signin-submit')).toBeTruthy();
});

test('the address picks the screen', async () => {
  server({ 'GET /api/sessions/current': signedIn, ...lists });
  location.hash = '#/setups';
  show();
  expect(await screen.findByTestId('setup-list-empty')).toBeTruthy();
  expect(screen.getByTestId('nav-setups').getAttribute('aria-current')).toBe('page');
  location.hash = '#/trades';
  expect(await screen.findByTestId('trade-list-empty')).toBeTruthy();
});

test('follows the system theme by default', () => {
  systemDark = true;
  server({});
  show();
  expect(isDark()).toBe(true);
});

test('a manual theme choice wins and is remembered', () => {
  server({});
  show();
  fireEvent.change(screen.getByTestId('theme-select'), { target: { value: 'dark' } });
  expect(isDark()).toBe(true);
  cleanup();
  document.documentElement.className = '';
  show();
  expect(isDark()).toBe(true);
});

test('a refused sign-out stays signed in and says so', async () => {
  server({
    'GET /api/sessions/current': signedIn,
    ...lists,
    'DELETE /api/sessions/current': [500, {}],
  });
  show();
  fireEvent.click(await screen.findByTestId('account-signout'));
  expect((await screen.findByTestId('account-error')).textContent).toContain('Could not sign out');
  expect(screen.queryByTestId('signin-submit')).toBeNull();
});

test('a 401 from a later write also returns to the form', async () => {
  const handler = vi.fn();
  whenSignedOut(handler);
  server({ 'POST /api/things': [401, {}], 'POST /api/sessions': [401, {}] });
  await api('/api/sessions', 'POST', {});
  expect(handler).not.toHaveBeenCalled();
  await api('/api/things', 'POST', {});
  expect(handler).toHaveBeenCalledTimes(1);
});

test('an earlier error is gone after signing in', async () => {
  let calls = 0;
  vi.stubGlobal(
    'fetch',
    vi.fn(async (path: string) => {
      if (calls++ === 0) throw new TypeError('offline');
      if (path.startsWith('/api/sync')) return answer([404, {}]);
      return answer(path.startsWith('/api/trades') ? trades : signedIn);
    }),
  );
  show();
  await screen.findByTestId('signin-error');
  await submit();
  await screen.findByTestId('nav-trades');
  expect(screen.queryByTestId('account-error')).toBeNull();
});
