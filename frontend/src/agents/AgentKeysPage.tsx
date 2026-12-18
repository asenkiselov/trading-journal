/** Agent keys (API-P0-002): made here, kept in the Keychain, never shown. */
import { useState } from 'react';
import { request } from '@/api';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { easternTime } from '@/easternTime';
import { useSubmit } from '@/trades/useSubmit';
import { useLoad } from '@/useLoad';
import { AgentActivity } from './AgentActivity';
import type { AgentKey } from './types';

function Revoke({ row, onDone }: { row: AgentKey; onDone: () => Promise<unknown> }) {
  const [asking, setAsking] = useState(false);
  const [typed, setTyped] = useState('');
  const { send, sending, error } = useSubmit();
  if (!asking)
    return (
      <Button data-testid="agent-key-revoke" onClick={() => setAsking(true)}>
        Revoke<span className="sr-only"> {row.name}</span>
      </Button>
    );
  const revoke = () =>
    void send(async () => {
      await request(`/api/agent-keys/${encodeURIComponent(row.id)}/revoke`, 'POST');
      await onDone();
    });
  return (
    <div className="space-y-1">
      <label className="block text-xs">
        Type {row.name} to revoke. Agents using it stop working at once.
        <Input
          data-testid="agent-key-revoke-name"
          value={typed}
          onChange={(event) => setTyped(event.target.value)}
        />
      </label>
      <div className="flex gap-2">
        <Button
          data-testid="agent-key-revoke-confirm"
          disabled={typed !== row.name || sending}
          onClick={revoke}
        >
          Revoke for good
        </Button>
        <Button
          variant="secondary"
          data-testid="agent-key-revoke-cancel"
          onClick={() => setAsking(false)}
        >
          Keep it
        </Button>
      </div>
      {error && (
        <p role="alert" data-testid="agent-key-revoke-error" className="text-destructive">
          {error}
        </p>
      )}
    </div>
  );
}

/** The Agents screen: the keys, then what agents sent with them. */
export function AgentKeysPage() {
  return (
    <div className="space-y-8">
      <AgentKeys />
      <AgentActivity />
    </div>
  );
}

function AgentKeys() {
  const { data, error: loadError, reload } = useLoad<{ items: AgentKey[] }>('/api/agent-keys');
  const { send, sending, error } = useSubmit();
  const [name, setName] = useState('');
  const [made, setMade] = useState<AgentKey | null>(null);

  const add = () =>
    void send(async () => {
      setMade(await request<AgentKey>('/api/agent-keys', 'POST', { name: name.trim() }));
      setName('');
      await reload();
    });

  return (
    <section aria-labelledby="agent-keys-heading" className="space-y-3 text-sm">
      <h2 id="agent-keys-heading" className="text-2xl font-semibold tracking-tight">
        Agent keys
      </h2>
      <p className="text-muted-foreground">
        A key lets a desk agent on this Mac read the journal and offer plans and values. The key is
        saved straight into the Keychain (or this copy&apos;s secrets folder) and is never shown
        here.
      </p>
      <form
        className="flex flex-wrap items-end gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          add();
        }}
      >
        <label className="block">
          Name (lowercase letters, digits and dashes)
          <Input
            data-testid="agent-key-name"
            value={name}
            maxLength={32}
            onChange={(event) => setName(event.target.value)}
          />
        </label>
        <Button type="submit" data-testid="agent-key-add" disabled={sending || !name.trim()}>
          Make a key
        </Button>
      </form>
      {error && (
        <p role="alert" data-testid="agent-keys-error" className="text-destructive">
          {error}
        </p>
      )}
      {made && (
        <p role="status" data-testid="agent-key-made">
          Key {made.name} is saved as {made.item}.
        </p>
      )}
      {loadError && (
        <p role="alert" data-testid="agent-keys-load-error" className="text-destructive">
          {loadError}
        </p>
      )}
      {!data && !loadError && <p>Loading…</p>}
      {data?.items.length === 0 && <p data-testid="agent-keys-empty">No keys yet.</p>}
      {data && data.items.length > 0 && (
        <table className="w-full">
          <thead>
            <tr className="text-left">
              <th scope="col">Name</th>
              <th scope="col">Starts with</th>
              <th scope="col">Keychain item</th>
              <th scope="col">Last used</th>
              <th scope="col">
                <span className="sr-only">State</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {data.items.map((row) => (
              <tr
                key={row.id}
                data-testid="agent-key-list-row"
                data-id={row.id}
                className="border-t"
              >
                <td className="font-semibold">{row.name}</td>
                <td>{row.prefix}…</td>
                <td className="break-all">{row.item ?? '—'}</td>
                <td>{row.lastUsedAt ? easternTime(row.lastUsedAt) : 'never'}</td>
                <td>
                  {row.revokedAt ? (
                    `revoked ${easternTime(row.revokedAt)}`
                  ) : (
                    <Revoke row={row} onDone={reload} />
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
