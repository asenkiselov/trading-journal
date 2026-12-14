import { cleanup, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { server } from '@/test/server';
import { BackupWarning } from './BackupWarning';
import { BackupStatus } from './BackupStatus';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const state = (over = {}) => ({
  enabled: true,
  overdue: false,
  lastSuccess: '2024-03-05T08:00:00+00:00',
  lastSize: 2_400_000,
  lastError: null,
  ...over,
});
const answer = (over = {}) => ({
  'GET /api/backup/status': [200, state(over)] as [number, unknown],
});

test('warns when the last good backup is too old (SYNC-P0-020)', async () => {
  server(answer({ overdue: true }));
  render(<BackupWarning />);
  const warning = await screen.findByTestId('backup-warning');
  expect(warning.textContent).toContain('2024-03-05 03:00 ET');
  expect(warning.getAttribute('role')).toBe('alert');
});

test('warns when there has never been one', async () => {
  server(answer({ overdue: true, lastSuccess: null, lastSize: null }));
  render(<BackupWarning />);
  expect((await screen.findByTestId('backup-warning')).textContent).toContain('never');
});

test('says nothing when backups are fine', async () => {
  const calls = server(answer());
  const { container } = render(<BackupWarning />);
  await waitFor(() => expect(calls).toBeTruthy());
  await new Promise((done) => setTimeout(done, 20));
  expect(container.textContent).toBe('');
});

test('the Sync screen shows the last backup and why the newest failed', async () => {
  server(answer({ lastError: 'The backup folder is not there.' }));
  render(<BackupStatus />);
  const shown = await screen.findByTestId('sync-backup');
  expect(shown.textContent).toContain('2024-03-05 03:00 ET');
  expect(shown.textContent).toContain('2.4 MB');
  expect(shown.textContent).toContain('The backup folder is not there.');
});

test('a copy that does not back up shows no section', async () => {
  server(answer({ enabled: false, lastSuccess: null }));
  const { container } = render(<BackupStatus />);
  await new Promise((done) => setTimeout(done, 20));
  expect(container.textContent).toBe('');
});
