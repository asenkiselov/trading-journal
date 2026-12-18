import { useState } from 'react';
import { request } from '@/api';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { money } from '@/money';
import { tradesHref } from '@/routes';
import { useSubmit } from '@/trades/useSubmit';
import type { Imported, ImportRow, ImportState } from './types';

const described = (row: ImportRow) =>
  [
    `Row ${row.number}: ${row.ticker}`,
    row.direction,
    row.shares && `${row.shares} shares`,
    row.entryDate,
    row.entryPrice && `at ${money(row.entryPrice)}`,
  ]
    .filter(Boolean)
    .join(' · ');

/** The entries a row could be: each one, and all of a trade's together. */
function choices(row: ImportRow, data: Imported) {
  const same = Object.entries(data.entries).filter(
    ([, e]) => e.symbol === row.ticker && e.direction === row.direction,
  );
  // the likeliest first
  const rank = (ref: string) => {
    const found = row.suggestions.indexOf(ref);
    return found < 0 ? row.suggestions.length : found;
  };
  same.sort(([a, x], [b, y]) => rank(a) - rank(b) || x.date.localeCompare(y.date));
  const accounts = new Set(same.map(([, e]) => e.account)).size > 1;
  const single = same.map(([ref, e]) => ({
    refs: [ref],
    label: `${e.date}: ${e.quantity} at ${money(e.price)}${accounts ? ` (${e.account})` : ''}`,
  }));
  const trades = new Map<string, string[]>();
  for (const [ref, e] of same) trades.set(e.tradeId, [...(trades.get(e.tradeId) ?? []), ref]);
  const whole = [...trades.values()]
    .filter((refs) => refs.length > 1)
    .map((refs) => ({
      refs,
      label: `The whole trade from ${refs.map((r) => data.entries[r].date).sort()[0]} (${refs.length} entries)`,
    }));
  return [...single, ...whole];
}

function OpenRow({
  row,
  data,
  decide,
  sending,
}: {
  row: ImportRow;
  data: Imported;
  decide: (id: string, body: unknown) => void;
  sending: boolean;
}) {
  // by what it is, not where it stands: the list is sorted again after every decision
  const [chosen, setChosen] = useState<string | null>(null);
  const [note, setNote] = useState('');
  const options = choices(row, data);
  // until another is chosen, what the row already has, so that pressing Link changes nothing
  const current = [...row.entries].sort().join();
  const picked =
    options.find((o) => o.refs.join() === chosen) ??
    options.find((o) => [...o.refs].sort().join() === current) ??
    options[0];

  return (
    <li data-testid="import-open-row" className="space-y-2 border-t pt-2">
      <p>
        {described(row)}
        {row.entries.length > 0 &&
          ` · now: ${row.entries.map((ref) => `${data.entries[ref]?.date} ${data.entries[ref]?.quantity} at ${money(data.entries[ref]?.price ?? null)}`).join(' + ')}`}
      </p>
      {options.length > 0 ? (
        <div className="flex flex-wrap gap-2">
          <select
            aria-label={`Entry for row ${row.number}`}
            data-testid="import-entry"
            className="bg-card text-card-foreground max-w-full rounded-md border p-1"
            value={picked.refs.join()}
            onChange={(event) => setChosen(event.target.value)}
          >
            {options.map((option) => (
              <option key={option.refs.join()} value={option.refs.join()}>
                {option.label}
              </option>
            ))}
          </select>
          <Button
            data-testid="import-link"
            aria-label={`Link row ${row.number}`}
            disabled={sending}
            onClick={() => decide(row.id, { decision: 'link', entries: picked.refs })}
          >
            Link
          </Button>
        </div>
      ) : (
        <p className="text-muted-foreground">No {row.ticker} executions fit.</p>
      )}
      {row.status === 'unmatched' && (
        <p className="text-muted-foreground">
          If the broker missed an execution,{' '}
          <a
            data-testid="import-by-hand"
            className="underline"
            href={tradesHref({ symbol: row.ticker })}
          >
            add it by hand
          </a>{' '}
          and come back.
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <Input
          aria-label={`Why row ${row.number} is skipped`}
          data-testid="import-skip-note"
          className="min-w-0 flex-1"
          maxLength={500}
          placeholder="Why skip it?"
          value={note}
          onChange={(event) => setNote(event.target.value)}
        />
        <Button
          data-testid="import-skip"
          aria-label={`Skip row ${row.number}`}
          disabled={sending || !note.trim()}
          onClick={() => decide(row.id, { decision: 'skip', note: note.trim() })}
        >
          Skip
        </Button>
      </div>
    </li>
  );
}

export function RowList({
  data,
  onChanged,
}: {
  data: Imported;
  onChanged: (state: ImportState) => void;
}) {
  const { send, sending, error } = useSubmit();
  const of = (status: ImportRow['status']) => data.rows.filter((r) => r.status === status);
  const unmatched = of('unmatched');
  const unreadable = of('unreadable');
  const settled = data.rows.filter((r) => r.status === 'skipped' || r.how === 'linked');
  const automatic = data.rows.filter((r) => r.status === 'matched' && r.how === 'auto');

  function decide(id: string, body: unknown) {
    void send(async () => {
      onChanged(await request<ImportState>(`/api/import/rows/${id}`, 'PUT', body));
    });
  }

  return (
    <div className="space-y-3">
      {error && (
        <p role="alert" data-testid="import-rows-error" className="text-destructive text-sm">
          {error}
        </p>
      )}
      {unmatched.length > 0 && (
        <Card data-testid="import-unmatched" className="p-4 text-sm">
          <h3 className="mb-2 text-base font-semibold">Rows to decide about: {unmatched.length}</h3>
          <ul className="space-y-3">
            {unmatched.map((row) => (
              <OpenRow key={row.id} row={row} data={data} decide={decide} sending={sending} />
            ))}
          </ul>
        </Card>
      )}
      {automatic.length > 0 && (
        <Card data-testid="import-matched" className="p-4 text-sm">
          <details>
            <summary className="cursor-pointer font-semibold">
              Matched by themselves: {automatic.length}. Check or change
            </summary>
            <ul className="mt-2 space-y-3">
              {automatic.map((row) => (
                <OpenRow key={row.id} row={row} data={data} decide={decide} sending={sending} />
              ))}
            </ul>
          </details>
        </Card>
      )}
      {unreadable.length > 0 && (
        <Card data-testid="import-unreadable" className="p-4 text-sm">
          <h3 className="mb-2 text-base font-semibold">Rows that cannot be read</h3>
          <p className="mb-2">Fix them in the workbook and upload it again.</p>
          <ul className="list-disc pl-5">
            {unreadable.map((row) => (
              <li key={row.id}>
                Row {row.number} ({row.ticker}): {row.problem}
              </li>
            ))}
          </ul>
        </Card>
      )}
      {settled.length > 0 && (
        <Card data-testid="import-decided" className="p-4 text-sm">
          <h3 className="mb-2 text-base font-semibold">Your decisions</h3>
          <ul className="space-y-2">
            {settled.map((row) => (
              <li key={row.id} className="flex flex-wrap items-center gap-2">
                <span className="min-w-0 flex-1 break-words">
                  {described(row)}:{' '}
                  {row.status === 'skipped' ? `skipped (${row.skipNote})` : 'linked by you'}
                </span>
                <Button
                  data-testid="import-undo"
                  aria-label={`Undo row ${row.number}`}
                  disabled={sending}
                  onClick={() => decide(row.id, { decision: 'clear' })}
                >
                  Undo
                </Button>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </div>
  );
}
