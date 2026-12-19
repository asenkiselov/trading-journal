/** Is the app ready to be the only record? The workbook's figures against the app's (Phase 10a). */
import { type FormEvent, useId, useState } from 'react';
import { Amount } from '@/Amount';
import { request } from '@/api';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { Table, Th } from '@/components/ui/table';
import { easternTime } from '@/easternTime';
import { money } from '@/money';
import { tradeHref } from '@/routes';
import { useSubmit } from '@/trades/useSubmit';
import { useLoad } from '@/useLoad';
import type { Acceptance, Check, Compared, LeftOut, Readiness } from './types';

const STATES = { ok: 'Ready', attention: 'Look at this', missing: 'Not yet' } as const;
const MARKS = { ok: 'text-gain', attention: 'text-loss', missing: 'text-muted-foreground' };
const count = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
const LEFT: [keyof LeftOut, string][] = [
  ['open', 'open'],
  ['withoutNet', 'without a net result'],
  ['skipped', 'skipped'],
  ['unreadable', 'unreadable'],
  ['withoutFinalDate', 'without a stored final date'],
  ['finalDateUnreadable', 'with a final date that is not a date'],
];

function Headline({ items }: { items: Readiness[] }) {
  const ready = items.filter((item) => item.state === 'ok').length;
  const look = items.filter((item) => item.state === 'attention').length;
  return (
    <p data-testid="switchover-headline" className="text-3xl font-semibold tracking-tight">
      {`${ready} of ${count(items.length, 'check')} ready.`}
      {look > 0 && (
        <span className="text-loss">{` ${look} ${look === 1 ? 'needs' : 'need'} a look.`}</span>
      )}
    </p>
  );
}

function Checks({ items }: { items: Readiness[] }) {
  return (
    <Card className="space-y-2 p-4 text-sm">
      <h3 className="text-base font-semibold">Ready to retire the workbook?</h3>
      <p className="text-muted-foreground">
        These inform the decision; nothing is blocked by them.
      </p>
      <ul className="divide-y border-t">
        {items.map((item) => (
          <li key={item.key} data-testid="switchover-check" className="py-1.5">
            <span className={`font-semibold ${MARKS[item.state]}`}>{STATES[item.state]}:</span>{' '}
            {item.text}
          </li>
        ))}
      </ul>
    </Card>
  );
}

function Differences({ found }: { found: Compared }) {
  return (
    <ul className="space-y-2">
      {found.tradesDiffer.map((trade) => (
        <li key={trade.tradeId}>
          <a className="font-semibold underline" href={tradeHref(trade.tradeId)}>
            {trade.symbol}
          </a>
          : workbook {money(trade.workbook)}, app {money(trade.app)}
          {trade.difference !== null && (
            <>
              , difference <Amount value={trade.difference} />
            </>
          )}
          <span className="block">{trade.reasons.join('; ')}</span>
        </li>
      ))}
      {found.rowsWithoutTrade.map((row) => (
        <li key={`row-${row.number}`}>
          Row {row.number} {row.ticker} ({money(row.net)}): no trade in the app
        </li>
      ))}
      {found.tradesWithoutRow.map((trade) => (
        <li key={`trade-${trade.tradeId}`}>
          <a className="font-semibold underline" href={tradeHref(trade.tradeId)}>
            {trade.symbol}
          </a>{' '}
          ({money(trade.app)}): no row in the workbook
        </li>
      ))}
      {found.merged.map((trade) => (
        <li key={`merged-${trade.tradeId}`} className="text-muted-foreground">
          {trade.symbol}: {trade.rows} workbook rows are one trade in the app
        </li>
      ))}
    </ul>
  );
}

const pair = (workbook: number, app: number) => `${workbook} / ${app}`;
const HEADS = ['Month', 'Trades', 'Wins / losses', 'Net, workbook', 'Net, app', 'Difference', ''];

function Months({ data }: { data: Check }) {
  const rows = [...(data.months ?? []), { month: 'All', ...data.overall! }];
  return (
    <Card className="space-y-2 p-4 text-sm">
      <h3 className="text-base font-semibold">Month by month</h3>
      <p className="text-muted-foreground">
        The workbook's rows by the month of their final date against the app's closed trades by exit
        month. Trades and wins / losses are shown workbook / app.
      </p>
      <Table label="Month by month table">
        <caption className="sr-only">Month by month</caption>
        <thead>
          <tr>
            {HEADS.map((head, n) => (
              <Th key={n} className={n > 0 && n < 6 ? 'text-right' : undefined}>
                {head || <span className="sr-only">Agrees</span>}
              </Th>
            ))}
          </tr>
        </thead>
        {rows.map((found) => (
          <tbody key={found.month} data-testid="switchover-month" className="border-b">
            <tr>
              <th scope="row" className="px-2 py-1 text-left font-medium">
                {found.month}
              </th>
              <td className="px-2 py-1 text-right">
                {pair(found.workbook.trades, found.app.trades)}
              </td>
              <td className="px-2 py-1 text-right whitespace-nowrap">
                {`${pair(found.workbook.wins, found.app.wins)}, ${pair(found.workbook.losses, found.app.losses)}`}
              </td>
              <td className="px-2 py-1 text-right">
                <Amount value={found.workbook.net} />
              </td>
              <td className="px-2 py-1 text-right">
                <Amount value={found.app.net} />
              </td>
              <td className="px-2 py-1 text-right">
                <Amount value={found.difference.net} />
              </td>
              <td className="px-2 py-1 whitespace-nowrap">{found.agrees ? 'Agrees' : 'Differs'}</td>
            </tr>
            {(!found.agrees || found.merged.length > 0) && (
              <tr>
                <td colSpan={HEADS.length} className="px-2 pb-2">
                  <details>
                    <summary className="cursor-pointer underline">What differs</summary>
                    <Differences found={found} />
                  </details>
                </td>
              </tr>
            )}
          </tbody>
        ))}
      </Table>
    </Card>
  );
}

function Left({ left }: { left: LeftOut }) {
  const parts = LEFT.filter(([key]) => left[key] > 0).map(
    ([key, words]) => `${left[key]} ${words}`,
  );
  return (
    <div className="space-y-1 text-sm">
      {parts.length > 0 && (
        <p data-testid="switchover-left-out">
          Workbook rows not in the figures: {parts.join(', ')}.
        </p>
      )}
      {left.appOutsidePeriod > 0 && (
        <p>
          {count(left.appOutsidePeriod, 'app trade')} closed in months with no workbook row, so they
          are not compared.
        </p>
      )}
      {left.withoutFinalDate > 0 && (
        <p data-testid="switchover-upload-again" className="font-semibold">
          {count(left.withoutFinalDate, 'row')} were stored before final dates were kept. Upload the
          workbook again on the Import screen.
        </p>
      )}
    </div>
  );
}

function Accepted({ acceptance }: { acceptance: Acceptance }) {
  return (
    <p data-testid="switchover-accepted">
      Accepted on {easternTime(acceptance.acceptedAt)}: workbook {money(acceptance.workbookNet)},
      app {money(acceptance.appNet)} USD, {count(acceptance.openDifferences, 'open difference')}
      {acceptance.note && ` (“${acceptance.note}”)`}.{' '}
      {acceptance.current
        ? 'This is for this file and these figures.'
        : 'This was for an earlier file or earlier figures.'}
    </p>
  );
}

function Accept({ data, onDone }: { data: Check; onDone: () => void }) {
  const id = useId();
  const [note, setNote] = useState('');
  const { send, sending, error } = useSubmit();
  const overall = data.overall!;
  const open =
    overall.tradesDiffer.length + overall.rowsWithoutTrade.length + overall.tradesWithoutRow.length;

  function submit(event: FormEvent) {
    event.preventDefault();
    void send(async () => {
      await request('/api/import/accept', 'POST', { note });
      setNote('');
      onDone();
    });
  }

  return (
    <Card data-testid="switchover-accept" className="space-y-2 p-4 text-sm">
      <h3 className="text-base font-semibold">Accept the check</h3>
      {data.acceptance && <Accepted acceptance={data.acceptance} />}
      <p>
        Accepting records that you understand the differences: workbook{' '}
        {money(overall.workbook.net)}, app {money(overall.app.net)} USD,{' '}
        {count(open, 'open difference')}. Every acceptance is kept.
      </p>
      <form onSubmit={submit} className="space-y-2">
        <Label htmlFor={id}>Note (optional)</Label>
        <textarea
          id={id}
          className="bg-card text-card-foreground border-input w-full rounded-md border px-2 py-1.5 text-sm focus-visible:outline-2 focus-visible:outline-offset-2"
          rows={2}
          maxLength={500}
          value={note}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? `${id}-error` : undefined}
          onChange={(event) => setNote(event.target.value)}
        />
        {error && (
          <p role="alert" id={`${id}-error`} className="text-destructive">
            {error}
          </p>
        )}
        <Button type="submit" disabled={sending}>
          Accept
        </Button>
      </form>
    </Card>
  );
}

export function SwitchoverPage() {
  const { data, error, reload } = useLoad<Check>('/api/import/check');
  return (
    <section className="space-y-4">
      <h2 className="text-2xl font-semibold tracking-tight">Switch-over</h2>
      {error && <p role="alert">{error}</p>}
      {data && (
        <>
          <Headline items={data.readiness} />
          <Checks items={data.readiness} />
          {data.uploaded ? (
            <>
              <Months data={data} />
              <Left left={data.leftOut!} />
              <Accept data={data} onDone={() => void reload()} />
            </>
          ) : (
            <p data-testid="switchover-no-upload" className="text-sm">
              Upload the workbook on the{' '}
              <a className="underline" href="#/import">
                Import
              </a>{' '}
              screen to check it against the app.
            </p>
          )}
        </>
      )}
    </section>
  );
}
