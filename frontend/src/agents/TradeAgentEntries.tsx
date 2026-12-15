/** On a trade: values agents offered for it that wait for the user. */
import { useSubmit } from '@/trades/useSubmit';
import { useAgentEntries } from './AgentEntriesPage';
import { decideOn, EntryRow, useLists } from './EntryRow';

export function TradeAgentEntries({
  tradeId,
  onChanged,
}: {
  tradeId: string;
  onChanged: () => void;
}) {
  const { data, error: loadError, reload } = useAgentEntries(tradeId);
  const lists = useLists();
  const { send, sending, error } = useSubmit();
  if (!data?.items.length && !loadError) return null;
  const decide = (path: string, body?: unknown) =>
    void send(async () => {
      try {
        await decideOn(path, body);
      } finally {
        await reload();
        onChanged();
      }
    });
  return (
    <section
      aria-labelledby="trade-agent-entries-heading"
      data-testid="trade-agent-entries"
      className="space-y-2 text-sm"
    >
      <h3 id="trade-agent-entries-heading" className="text-base font-semibold">
        Offered by agents
      </h3>
      {(error || loadError) && (
        <p role="alert" data-testid="trade-agent-entries-error" className="text-destructive">
          {error ?? loadError}
        </p>
      )}
      <ul>
        {data?.items.map((entry) => (
          <EntryRow key={entry.id} entry={entry} lists={lists} sending={sending} decide={decide} />
        ))}
      </ul>
    </section>
  );
}
