import { type FormEvent, useState } from 'react';
import { request } from '@/api';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { useSubmit } from '@/trades/useSubmit';
import type { Setup } from '@/types';
import { useLoad } from '@/useLoad';

export function SetupList() {
  const { data, error: loadError, reload } = useLoad<{ items: Setup[] }>('/api/setups');
  const [name, setName] = useState('');
  const [renaming, setRenaming] = useState<{ id: string; name: string } | null>(null);
  const { send, sending, error } = useSubmit();

  const change = (path: string, method: string, body?: unknown, done?: () => void) =>
    send(async () => {
      await request(path, method, body);
      done?.();
      await reload();
    });

  function add(event: FormEvent) {
    event.preventDefault();
    if (name.trim()) void change('/api/setups', 'POST', { name: name.trim() }, () => setName(''));
  }

  function rename(event: FormEvent) {
    event.preventDefault();
    if (!renaming?.name.trim()) return;
    const body = { name: renaming.name.trim() };
    void change(`/api/setups/${renaming.id}`, 'PATCH', body, () => setRenaming(null));
  }

  return (
    <section aria-labelledby="setups-heading">
      <h2 id="setups-heading" className="mb-3 text-lg font-semibold">
        Setups
      </h2>
      <form onSubmit={add} className="mb-4 flex max-w-md items-end gap-2">
        <div className="flex-1">
          <Label htmlFor="setup-add">New setup</Label>
          <Input
            id="setup-add"
            data-testid="setup-add-name"
            maxLength={60}
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
        </div>
        <Button type="submit" data-testid="setup-add-save" disabled={sending}>
          Add
        </Button>
      </form>
      {(error ?? loadError) && (
        <p role="alert" data-testid="setup-error" className="text-destructive mb-3">
          {error ?? loadError}
        </p>
      )}
      {!data && !loadError && <p data-testid="setup-list-loading">Loading…</p>}
      {data?.items.length === 0 && (
        <p data-testid="setup-list-empty">No setups yet. Add the ones you trade.</p>
      )}
      <ul className="space-y-2">
        {data?.items.map((setup) => (
          <li key={setup.id} data-testid="setup-list-row" data-id={setup.id}>
            <Card className="flex flex-wrap items-center gap-2 p-3">
              {renaming?.id === setup.id ? (
                <form onSubmit={rename} className="flex flex-1 flex-wrap gap-2">
                  <Input
                    aria-label={`New name for ${setup.name}`}
                    data-testid="setup-rename-name"
                    className="flex-1"
                    maxLength={60}
                    autoFocus
                    value={renaming.name}
                    onChange={(event) => setRenaming({ id: setup.id, name: event.target.value })}
                  />
                  <Button type="submit" data-testid="setup-rename-save" disabled={sending}>
                    Save name
                  </Button>
                  <Button
                    type="button"
                    data-testid="setup-rename-cancel"
                    onClick={() => setRenaming(null)}
                  >
                    Cancel
                  </Button>
                </form>
              ) : (
                <>
                  <span className="flex-1">
                    {setup.name}
                    {setup.retired && <Badge className="ml-2">Retired</Badge>}
                  </span>
                  <Button
                    data-testid="setup-rename"
                    aria-label={`Rename ${setup.name}`}
                    onClick={() => setRenaming({ id: setup.id, name: setup.name })}
                  >
                    Rename
                  </Button>
                  <Button
                    data-testid={setup.retired ? 'setup-restore' : 'setup-retire'}
                    aria-label={`${setup.retired ? 'Restore' : 'Retire'} ${setup.name}`}
                    disabled={sending}
                    onClick={() =>
                      change(`/api/setups/${setup.id}`, 'PATCH', { retired: !setup.retired })
                    }
                  >
                    {setup.retired ? 'Restore' : 'Retire'}
                  </Button>
                  <Button
                    data-testid="setup-delete"
                    aria-label={`Delete ${setup.name}`}
                    disabled={sending}
                    onClick={() => change(`/api/setups/${setup.id}`, 'DELETE')}
                  >
                    Delete
                  </Button>
                </>
              )}
            </Card>
          </li>
        ))}
      </ul>
    </section>
  );
}
