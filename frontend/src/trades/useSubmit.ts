import { useRef, useState } from 'react';
import { messageOf } from '@/api';

/** Sends once at a time, however often the button is pressed. */
export function useSubmit() {
  const busy = useRef(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function send(action: () => Promise<void>) {
    if (busy.current) return;
    busy.current = true;
    setSending(true);
    setError(null);
    try {
      await action();
    } catch (problem) {
      setError(messageOf(problem));
    }
    busy.current = false;
    setSending(false);
  }

  return { send, sending, error, setError };
}
