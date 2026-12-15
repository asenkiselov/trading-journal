import { useEffect, useRef, useState } from 'react';
import { announceChange, messageOf, request } from '@/api';
import { Button } from '@/components/ui/button';
import type { Status } from '@/types';

const EVERY = 3_000;
const GIVE_UP = 120_000;

type State = 'idle' | 'running' | 'finished' | 'late';

const SAID: Record<Exclude<State, 'idle'>, string> = {
  running: 'Syncing with IBKR… This can take a minute.',
  finished: 'The sync has finished.',
  late: 'No result yet. The sync may still be running; look again later.',
};

/** Asks the worker to sync and waits for a newer result (SYNC-P0-004). */
export function SyncNow({ onDone }: { onDone: () => void }) {
  const [state, setState] = useState<State>('idle');
  const [error, setError] = useState<string | null>(null);
  const left = useRef(false);
  const timer = useRef<number>(undefined);
  const done = useRef(onDone);
  done.current = onDone;

  useEffect(() => {
    left.current = false;
    return () => {
      left.current = true;
      clearTimeout(timer.current);
    };
  }, []);

  async function start() {
    setState('running');
    setError(null);
    try {
      const asked = await request<{ at: string }>('/api/sync', 'POST');
      const since = Date.parse(asked.at);
      const deadline = Date.now() + GIVE_UP;
      const look = async () => {
        // a failed look is not the end: the next one may work
        const now = await request<Status>('/api/sync/status').catch(() => null);
        if (left.current) return;
        // only a sync that began after the press is the answer to it
        if (now?.lastStarted && Date.parse(now.lastStarted) >= since) {
          setState('finished');
          announceChange(); // breaks and room follow what the sync brought
          done.current();
        } else if (Date.now() >= deadline) setState('late');
        else timer.current = window.setTimeout(look, EVERY);
      };
      if (!left.current) timer.current = window.setTimeout(look, EVERY);
    } catch (problem) {
      if (left.current) return;
      setState('idle');
      setError(messageOf(problem));
    }
  }

  return (
    <div className="flex flex-wrap items-center gap-2">
      {state !== 'idle' && (
        <span role="status" data-testid="sync-progress" className="text-muted-foreground text-sm">
          {SAID[state]}
        </span>
      )}
      {error && (
        <span role="alert" data-testid="sync-now-error" className="text-destructive text-sm">
          {error}
        </span>
      )}
      <Button data-testid="sync-now" disabled={state === 'running'} onClick={start}>
        Sync now
      </Button>
    </div>
  );
}
