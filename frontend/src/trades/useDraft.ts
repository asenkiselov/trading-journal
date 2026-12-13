import { useRef, useState } from 'react';
import { request } from '@/api';
import type { TradeDetail } from '@/types';
import { draftOf, type Edits, keepDraft, same, unsaved } from './drafts';
import { useSubmit } from './useSubmit';

/**
 * A form over some of a trade's fields. Only fields the user changed are sent, and what was typed
 * stays until the server has it.
 */
export function useDraft(
  trade: TradeDetail,
  key: string,
  storedIn: (trade: TradeDetail) => Edits,
  onSaved: (trade: TradeDetail) => void,
  /** drops what can no longer be saved, such as a choice deleted from its list */
  clean: (values: Required<Edits>) => Required<Edits> = (values) => values,
) {
  const stored = storedIn(trade);
  const [edits, setState] = useState<Edits>(() => unsaved(draftOf(key), stored));
  // the latest edits, also when read after waiting for the server
  const latest = useRef(edits);
  function setEdits(next: Edits) {
    latest.current = next;
    keepDraft(key, next);
    setState(next);
  }
  const { send, sending, error } = useSubmit();
  const now = clean({ ...stored, ...edits } as Required<Edits>);

  /** A value typed and taken back is no edit, unless a save is about to change what is stored. */
  function typed(change: Edits) {
    const next = { ...latest.current, ...change };
    setEdits(sending ? next : unsaved(next, stored));
  }

  function change(body: Edits | Record<string, unknown>) {
    const sent = { ...latest.current };
    void send(async () => {
      const answer = await request<TradeDetail>(`/api/trades/${trade.id}`, 'PATCH', body);
      onSaved(answer);
      // what was changed again while the answer was on its way stays unsaved
      const left = { ...latest.current };
      for (const name of Object.keys(body) as (keyof Edits)[])
        if (same(left[name], sent[name])) delete left[name];
      setEdits(unsaved(left, storedIn(answer)));
    });
  }

  /** Saves what differs from the stored values. */
  function save() {
    const body: Record<string, unknown> = {};
    for (const name of Object.keys(stored) as (keyof Edits)[])
      if (!same(now[name], stored[name])) body[name] = now[name] === '' ? emptied(name) : now[name];
    if (Object.keys(body).length) change(body);
  }

  const differs = (Object.keys(stored) as (keyof Edits)[]).some(
    (name) => !same(now[name], stored[name]),
  );
  const dirty = Object.keys(edits).length > 0 && (sending || differs);
  return { now, dirty, typed, change, save, sending, error };
}

/** An empty choice means "none"; an empty text is just empty. */
const emptied = (name: keyof Edits) => (name === 'setupId' || name === 'exitReasonId' ? null : '');
