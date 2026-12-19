import { type FormEvent, useState } from 'react';
import { request } from '@/api';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { useSubmit } from '@/trades/useSubmit';
import type { Setup } from '@/types';
import { useLoad } from '@/useLoad';

export function NameList({
  url,
  prefix,
  title,
  addLabel,
  empty,
}: {
  url: string;
  /** starts the list's test ids and element ids */
  prefix: string;
  title: string;
  addLabel: string;
  empty: string;
}) {
  const { data, error: loadError, reload } = useLoad<{ items: Setup[] }>(url);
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
    if (name.trim()) void change(url, 'POST', { name: name.trim() }, () => setName(''));
  }

  function rename(event: FormEvent) {
    event.preventDefault();
    if (!renaming?.name.trim()) return;
    const body = { name: renaming.name.trim() };
    void change(`${url}/${renaming.id}`, 'PATCH', body, () => setRenaming(null));
  }

  return (
    <section aria-labelledby={`${prefix}-heading`}>
      <h3 id={`${prefix}-heading`} className="mb-3 text-base font-semibold">
        {title}
      </h3>
      <form onSubmit={add} className="mb-4 flex items-end gap-2">
        <div className="flex-1">
          <Label htmlFor={`${prefix}-add`}>{addLabel}</Label>
          <Input
            id={`${prefix}-add`}
            data-testid={`${prefix}-add-name`}
            maxLength={60}
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
        </div>
        <Button type="submit" data-testid={`${prefix}-add-save`} disabled={sending}>
          Add
        </Button>
      </form>
      {(error ?? loadError) && (
        <p role="alert" data-testid={`${prefix}-error`} className="text-destructive mb-3">
          {error ?? loadError}
        </p>
      )}
      {!data && !loadError && <p data-testid={`${prefix}-list-loading`}>Loading…</p>}
      {data?.items.length === 0 && <p data-testid={`${prefix}-list-empty`}>{empty}</p>}
      <ul className="bg-card divide-y rounded-md border empty:hidden">
        {data?.items.map((setup) => (
          <li key={setup.id} data-testid={`${prefix}-list-row`} data-id={setup.id}>
            <div className="flex flex-wrap items-center gap-2 px-3 py-2">
              {renaming?.id === setup.id ? (
                <form onSubmit={rename} className="flex flex-1 flex-wrap gap-2">
                  <Input
                    aria-label={`New name for ${setup.name}`}
                    data-testid={`${prefix}-rename-name`}
                    className="flex-1"
                    maxLength={60}
                    autoFocus
                    value={renaming.name}
                    onChange={(event) => setRenaming({ id: setup.id, name: event.target.value })}
                  />
                  <Button type="submit" data-testid={`${prefix}-rename-save`} disabled={sending}>
                    Save name
                  </Button>
                  <Button
                    variant="secondary"
                    type="button"
                    data-testid={`${prefix}-rename-cancel`}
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
                    variant="secondary"
                    className="px-2 py-1 text-xs"
                    data-testid={`${prefix}-rename`}
                    aria-label={`Rename ${setup.name}`}
                    onClick={() => setRenaming({ id: setup.id, name: setup.name })}
                  >
                    Rename
                  </Button>
                  <Button
                    variant="secondary"
                    className="px-2 py-1 text-xs"
                    data-testid={`${prefix}-${setup.retired ? 'restore' : 'retire'}`}
                    aria-label={`${setup.retired ? 'Restore' : 'Retire'} ${setup.name}`}
                    disabled={sending}
                    onClick={() =>
                      change(`${url}/${setup.id}`, 'PATCH', { retired: !setup.retired })
                    }
                  >
                    {setup.retired ? 'Restore' : 'Retire'}
                  </Button>
                  <Button
                    variant="secondary"
                    className="px-2 py-1 text-xs"
                    data-testid={`${prefix}-delete`}
                    aria-label={`Delete ${setup.name}`}
                    disabled={sending}
                    onClick={() => change(`${url}/${setup.id}`, 'DELETE')}
                  >
                    Delete
                  </Button>
                </>
              )}
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}
