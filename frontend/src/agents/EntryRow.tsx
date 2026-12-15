/** One value an agent offered, with the user's choices: confirm, replace or reject. */
import { useState } from 'react';
import { request } from '@/api';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Select } from '@/components/ui/select';
import { easternTime } from '@/easternTime';
import { tradeHref } from '@/routes';
import type { Setup as Named } from '@/types';
import { useLoad } from '@/useLoad';
import { type AgentEntry, FIELD_NAMES } from './types';

type Lists = { setups: Named[]; reasons: Named[]; tags: Named[] };

export function useLists(): Lists {
  const setups = useLoad<{ items: Named[] }>('/api/setups').data?.items ?? [];
  const reasons = useLoad<{ items: Named[] }>('/api/exit-reasons').data?.items ?? [];
  const tags = useLoad<{ items: Named[] }>('/api/mistake-tags').data?.items ?? [];
  return { setups, reasons, tags };
}

const nameOf = (items: Named[], id: unknown) =>
  items.find((item) => item.id === id)?.name ?? 'one no longer in the list';

/** The value as words; agent text is shown as text, never as markup. */
export function describe(entry: AgentEntry, lists: Lists) {
  const value = entry.value;
  switch (entry.field) {
    case 'setup':
      return value.setupId
        ? nameOf(lists.setups, value.setupId)
        : `"${String(value.text)}" (not in the list)`;
    case 'stop':
      return String(value.price);
    case 'exitReason':
      return nameOf(lists.reasons, value.exitReasonId);
    case 'mistakeTags':
      return ((value.ids as string[]) ?? []).map((id) => nameOf(lists.tags, id)).join(', ');
    case 'sector':
      return String(value.sector);
    default:
      return String(value.text);
  }
}

function Replacement({
  entry,
  lists,
  sending,
  onSubmit,
}: {
  entry: AgentEntry;
  lists: Lists;
  sending: boolean;
  onSubmit: (value: Record<string, unknown>) => void;
}) {
  const [typed, setTyped] = useState('');
  const options =
    entry.field === 'setup'
      ? lists.setups
      : entry.field === 'exitReason'
        ? lists.reasons
        : entry.field === 'mistakeTags'
          ? lists.tags
          : null;
  const value = (): Record<string, unknown> => {
    switch (entry.field) {
      case 'setup':
        return { setupId: typed };
      case 'exitReason':
        return { exitReasonId: typed };
      case 'mistakeTags':
        return { ids: [typed] };
      case 'stop':
        return { price: typed.trim() };
      case 'sector':
        return { sector: typed.trim() };
      default:
        return { text: typed };
    }
  };
  const label = `Your ${FIELD_NAMES[entry.field].toLowerCase()}`;
  return (
    <div className="flex flex-wrap items-end gap-2">
      {options ? (
        <Select
          aria-label={label}
          data-testid="agent-entry-value"
          value={typed}
          onChange={(event) => setTyped(event.target.value)}
        >
          <option value="">Choose…</option>
          {options
            .filter((o) => !o.retired)
            .map((o) => (
              <option key={o.id} value={o.id}>
                {o.name}
              </option>
            ))}
        </Select>
      ) : (
        <Input
          aria-label={label}
          data-testid="agent-entry-value"
          inputMode={entry.field === 'stop' ? 'decimal' : undefined}
          value={typed}
          onChange={(event) => setTyped(event.target.value)}
        />
      )}
      <Button
        data-testid="agent-entry-replace-save"
        disabled={sending || !typed.trim()}
        onClick={() => onSubmit(value())}
      >
        Save mine
      </Button>
    </div>
  );
}

export function EntryRow({
  entry,
  lists,
  sending,
  decide,
}: {
  entry: AgentEntry;
  lists: Lists;
  sending: boolean;
  decide: (path: string, body?: unknown) => void;
}) {
  const [replacing, setReplacing] = useState(false);
  const base = `/api/agent-entries/${encodeURIComponent(entry.id)}`;
  const where = entry.trade ? (
    <a className="underline" href={tradeHref(entry.trade.id)}>
      {entry.trade.symbol} {entry.trade.direction}
    </a>
  ) : (
    entry.symbol
  );
  return (
    <li data-testid="agent-entry-list-row" data-id={entry.id} className="space-y-1 border-t py-2">
      <p>
        {where && <>{where} · </>}
        <span className="font-semibold">{FIELD_NAMES[entry.field]}</span>:{' '}
        <span className="break-words whitespace-pre-wrap">{describe(entry, lists)}</span>
      </p>
      <p className="text-muted-foreground text-xs">
        offered by {entry.author} · {easternTime(entry.createdAt)}
      </p>
      <div className="flex flex-wrap gap-2">
        <Button
          data-testid="agent-entry-confirm"
          disabled={sending}
          onClick={() => decide(`${base}/confirm`)}
        >
          Confirm
        </Button>
        <Button
          data-testid="agent-entry-replace"
          aria-expanded={replacing}
          disabled={sending}
          onClick={() => setReplacing(!replacing)}
        >
          Replace
        </Button>
        <Button
          data-testid="agent-entry-reject"
          disabled={sending}
          onClick={() => decide(`${base}/reject`)}
        >
          Reject
        </Button>
      </div>
      {replacing && (
        <Replacement
          entry={entry}
          lists={lists}
          sending={sending}
          onSubmit={(value) => decide(`${base}/replace`, { value })}
        />
      )}
    </li>
  );
}

export async function decideOn(path: string, body?: unknown) {
  await request(path, 'POST', body);
}
