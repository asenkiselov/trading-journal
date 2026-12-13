import { act, cleanup, renderHook, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { useLoad } from './useLoad';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test('a reload that was on its way when an answer was set cannot undo it', async () => {
  const answers: ((body: string) => void)[] = [];
  vi.stubGlobal(
    'fetch',
    () =>
      new Promise((resolve) => answers.push((body) => resolve(new Response(JSON.stringify(body))))),
  );
  const { result } = renderHook(() => useLoad<string>('/api/x'));
  await act(async () => answers[0]('first'));
  act(() => void result.current.reload());
  act(() => result.current.set('saved'));
  await act(async () => answers[1]('older'));
  expect(result.current.data).toBe('saved');
  // it asks again, so that nothing the reload would have brought is missed
  expect(answers).toHaveLength(3);
  await act(async () => answers[2]('saved and more'));
  await waitFor(() => expect(result.current.data).toBe('saved and more'));
});
