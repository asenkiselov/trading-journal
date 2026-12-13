import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { server, trade } from '@/test/server';
import type { TradeDetail } from '@/types';
import { Screenshots } from './Screenshots';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const shot = { id: 'a1', contentType: 'image/png', size: 7, createdAt: '2024-03-05T10:00:00Z' };
const png = (name = 'chart.png', size = 7, type = 'image/png') =>
  new File([new Uint8Array(size)], name, { type });

function open(value: TradeDetail = trade(), post: unknown[] = [201, shot], stale = false) {
  const api = server({
    'POST /api/trades/t1/attachments': post as [number, unknown],
    'DELETE /api/attachments/a1': [204],
  });
  const reload = vi.fn(async () => true);
  render(<Screenshots trade={value} stale={stale} reload={reload} />);
  return { api, reload };
}

const choose = (...files: File[]) =>
  fireEvent.change(screen.getByTestId('screenshot-add'), { target: { files } });

const paste = (files: File[], text = '', target: Element = document.body) =>
  fireEvent.paste(target, {
    clipboardData: {
      files,
      types: [...(text ? ['text/plain'] : []), ...(files.length ? ['Files'] : [])],
    },
  });

test('sends each chosen image and reloads', async () => {
  const { api, reload } = open();
  choose(png('one.png'), png('two.png'));
  await waitFor(() => expect(api.sent('POST')).toHaveLength(2));
  expect((api.sent('POST')[0].body as File).name).toBe('one.png');
  await waitFor(() => expect(reload).toHaveBeenCalledTimes(2));
  expect(screen.queryByTestId('screenshot-upload')).toBeNull();
});

test('refuses the wrong kind or size before sending', () => {
  const { api } = open();
  choose(png('x.svg', 7, 'image/svg+xml'), png('big.png', 10 * 1024 * 1024 + 1));
  const said = screen.getAllByTestId('screenshot-error').map((e) => e.textContent);
  expect(said).toHaveLength(2);
  expect(said[0]).toContain('x.svg');
  expect(said[1]).toContain('10 MB');
  expect(api.sent('POST')).toHaveLength(0);
});

test("shows the server's refusal and goes on with the rest", async () => {
  const { api } = open(trade(), [
    [409, { detail: 'A trade can hold 20 screenshots.' }],
    [201, shot],
  ]);
  choose(png('one.png'), png('two.png'));
  await waitFor(() => expect(api.sent('POST')).toHaveLength(2));
  expect((await screen.findByTestId('screenshot-error')).textContent).toContain('one.png');
});

test('a pasted image is attached; pasted text is left alone', async () => {
  const { api } = open();
  expect(paste([], 'words')).toBe(true);
  expect(paste([png('image.png')])).toBe(false);
  await waitFor(() => expect(api.sent('POST')).toHaveLength(1));
  // copying cells gives text and a picture of it: in a box, the text is what was meant
  const box = document.body.appendChild(document.createElement('textarea'));
  expect(paste([png()], 'words', box)).toBe(true);
  box.remove();
  expect(api.sent('POST')).toHaveLength(1);
});

test('nothing is pasted while a pop-up is open', () => {
  const { api } = open(trade({ screenshots: [shot] }));
  fireEvent.click(screen.getByTestId('screenshot-open'));
  paste([png()]);
  expect(api.sent('POST')).toHaveLength(0);
});

test('nothing can be added while the page is out of date', () => {
  const { api } = open(trade({ screenshots: [shot] }), [201, shot], true);
  paste([png()]);
  expect(api.sent('POST')).toHaveLength(0);
  expect((screen.getByTestId('screenshot-add') as HTMLInputElement).disabled).toBe(true);
  expect((screen.getByTestId('screenshot-delete') as HTMLButtonElement).disabled).toBe(true);
});

test('a voided trade shows its screenshots and nothing else', () => {
  const { api } = open(trade({ status: 'voided', screenshots: [shot] }));
  paste([png()]);
  expect(screen.getByRole('img').getAttribute('src')).toBe('/api/attachments/a1');
  expect(screen.queryByTestId('screenshot-add')).toBeNull();
  expect(screen.queryByTestId('screenshot-delete')).toBeNull();
  expect(api.sent('POST')).toHaveLength(0);
});

test('opens larger, and removing asks first', async () => {
  const { api, reload } = open(trade({ screenshots: [shot] }));
  expect(screen.getByRole('img').getAttribute('alt')).toBe('Screenshot 1 of AAA');
  fireEvent.click(screen.getByTestId('screenshot-open'));
  expect(screen.getByTestId('screenshot-modal').querySelector('img')).toBeTruthy();
  fireEvent.click(screen.getByTestId('screenshot-close'));
  fireEvent.click(screen.getByTestId('screenshot-delete'));
  expect(screen.getByTestId('screenshot-delete-modal').textContent).toContain('file is deleted');
  expect(api.sent('DELETE')).toHaveLength(0);
  fireEvent.click(screen.getByTestId('screenshot-delete-save'));
  await waitFor(() => expect(reload).toHaveBeenCalled());
  expect(api.sent('DELETE')[0].path).toBe('/api/attachments/a1');
});

test('removing keeps to the chosen screenshot when the list changes', async () => {
  const api = server({ 'DELETE /api/attachments/a2': [204] });
  const two = [shot, { ...shot, id: 'a2' }];
  const view = render(
    <Screenshots trade={trade({ screenshots: two })} reload={async () => true} />,
  );
  fireEvent.click(screen.getAllByTestId('screenshot-delete')[1]);
  view.rerender(<Screenshots trade={trade({ screenshots: [two[1]] })} reload={async () => true} />);
  fireEvent.click(screen.getByTestId('screenshot-delete-save'));
  await waitFor(() => expect(api.sent('DELETE')).toHaveLength(1));
  expect(api.sent('DELETE')[0].path).toBe('/api/attachments/a2');
});

test('waiting files are not sent once the page cannot be refreshed', async () => {
  const api = server({ 'POST /api/trades/t1/attachments': [201, shot] });
  render(<Screenshots trade={trade()} reload={async () => false} />);
  choose(png('one.png'), png('two.png'));
  expect((await screen.findByTestId('screenshot-error')).textContent).toContain('two.png');
  expect(api.sent('POST')).toHaveLength(1);
});

test('waiting files are not sent once something else finds the page out of date', async () => {
  const api = server({ 'POST /api/trades/t1/attachments': [201, shot] });
  let finish = () => {};
  const reload = () => new Promise<boolean>((resolve) => (finish = () => resolve(true)));
  const view = render(<Screenshots trade={trade()} reload={reload} />);
  choose(png('one.png'), png('two.png'));
  await waitFor(() => expect(api.sent('POST')).toHaveLength(1));
  view.rerender(<Screenshots trade={trade()} stale reload={reload} />);
  finish();
  expect((await screen.findByTestId('screenshot-error')).textContent).toContain('two.png');
  expect(api.sent('POST')).toHaveLength(1);
});
