import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { server } from '@/test/server';
import { LoadFile } from './LoadFile';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const report = () => new File(['<FlexQueryResponse/>'], 'made-up.xml', { type: 'text/xml' });

test('loads a downloaded Flex file and says what it brought (SYNC-P1-001)', async () => {
  const sent = server({
    'POST /api/sync/file': [
      201,
      { status: 'ok', counts: { newFills: 3, cashItems: 0 }, skipped: [] },
    ],
  });
  const loaded = vi.fn();
  render(<LoadFile onLoaded={loaded} />);
  expect((screen.getByTestId('sync-file-load') as HTMLButtonElement).disabled).toBe(true);
  fireEvent.change(screen.getByTestId('sync-file-input'), { target: { files: [report()] } });
  fireEvent.click(screen.getByTestId('sync-file-load'));
  expect((await screen.findByTestId('sync-file-result')).textContent).toBe(
    'Loaded: 3 new executions.',
  );
  expect(sent.sent('POST')[0].body).toBeInstanceOf(File);
  expect(loaded).toHaveBeenCalled();
  // the file is not sent twice by mistake
  expect((screen.getByTestId('sync-file-load') as HTMLButtonElement).disabled).toBe(true);
});

test('a file that brought nothing new says so', async () => {
  server({ 'POST /api/sync/file': [201, { status: 'ok', counts: { newFills: 0 }, skipped: [] }] });
  render(<LoadFile onLoaded={() => {}} />);
  fireEvent.change(screen.getByTestId('sync-file-input'), { target: { files: [report()] } });
  fireEvent.click(screen.getByTestId('sync-file-load'));
  expect((await screen.findByTestId('sync-file-result')).textContent).toBe(
    'Loaded: nothing new; the journal already had all of it.',
  );
});

test('a refused file shows why, and the status is read again', async () => {
  server({
    'POST /api/sync/file': [422, { detail: 'The report holds no statements.' }],
  });
  const loaded = vi.fn();
  render(<LoadFile onLoaded={loaded} />);
  fireEvent.change(screen.getByTestId('sync-file-input'), { target: { files: [report()] } });
  fireEvent.click(screen.getByTestId('sync-file-load'));
  expect((await screen.findByTestId('sync-file-error')).textContent).toBe(
    'The report holds no statements.',
  );
  // the refusal is recorded as a failed run, so the history and status are read again
  await waitFor(() => expect(loaded).toHaveBeenCalled());
  expect(screen.queryByTestId('sync-file-result')).toBeNull();
});
