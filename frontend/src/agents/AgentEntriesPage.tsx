/** Values agents offered for blank fields, waiting for the user (API-P0-012). */
import { useFresh } from '@/breaks/useBreaks';
import { useSubmit } from '@/trades/useSubmit';
import { decideOn, EntryRow, useLists } from './EntryRow';
import type { AgentEntryList } from './types';

export const useAgentEntries = (tradeId?: string) =>
  useFresh<AgentEntryList>(
    tradeId ? `/api/agent-entries?tradeId=${encodeURIComponent(tradeId)}` : '/api/agent-entries',
  );

export function AgentEntriesPage() {
  const { data, error: loadError, reload } = useAgentEntries();
  const lists = useLists();
  const { send, sending, error } = useSubmit();
  const decide = (path: string, body?: unknown) =>
    void send(async () => {
      try {
        await decideOn(path, body);
      } finally {
        await reload();
      }
    });

  return (
    <section aria-labelledby="agent-entries-heading" className="space-y-3 text-sm">
      <h2 id="agent-entries-heading" className="text-2xl font-semibold tracking-tight">
        From agents
      </h2>
      <p className="text-muted-foreground">
        Values agents offered for blank fields. None of them counts until you confirm it.
      </p>
      {(error || loadError) && (
        <p role="alert" data-testid="agent-entries-error" className="text-destructive">
          {error ?? loadError}
        </p>
      )}
      {!data && !loadError && <p>Loading…</p>}
      {data?.items.length === 0 && <p data-testid="agent-entries-empty">Nothing is waiting.</p>}
      {data && data.items.length > 0 && (
        <ul>
          {data.items.map((entry) => (
            <EntryRow
              key={entry.id}
              entry={entry}
              lists={lists}
              sending={sending}
              decide={decide}
            />
          ))}
        </ul>
      )}
    </section>
  );
}
