import { type ChangeEvent, useState } from 'react';
import { request } from '@/api';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { Dialog } from '@/components/ui/dialog';
import { fileInput } from '@/lib/utils';
import { money } from '@/money';
import { tradeHref } from '@/routes';
import { useSubmit } from '@/trades/useSubmit';
import { useLoad } from '@/useLoad';
import { ImportReport } from './ImportReport';
import { RowList } from './RowList';
import { SetupMapping } from './SetupMapping';
import type { Imported, ImportState, PreviewTrade } from './types';

const count = (n: number, one: string) => `${n} ${one}${n === 1 ? '' : 's'}`;

function changes(trade: PreviewTrade) {
  const set = [
    trade.stops > 0 &&
      `${count(trade.stops, 'stop')}${trade.estimatedStops ? ` (${trade.estimatedStops} estimated)` : ''} at ${trade.stopPrices.map(money).join(', ')}`,
    trade.setup && `setup ${trade.setupName}`,
    trade.noPlan && '“no plan”',
    trade.notes && 'notes',
  ].filter(Boolean);
  return set.length ? `adds ${set.join(', ')}` : 'nothing to add';
}

function Preview({ data, onApply }: { data: Imported; onApply: () => void }) {
  const { trades, changes: total } = data.preview;
  const unmapped = data.setupTexts.some((t) => !t.mapped);
  const worth = trades.filter(
    (t) => t.stops || t.setup || t.noPlan || t.notes || t.kept.length || t.problems.length,
  );
  return (
    <Card data-testid="import-preview" className="space-y-2 p-4 text-sm">
      <h3 className="text-base font-semibold">What Apply would do</h3>
      {total === 0 && <p data-testid="import-nothing">Nothing left to add.</p>}
      <ul className="space-y-1">
        {worth.map((trade) => (
          <li key={trade.tradeId}>
            <a className="underline" href={tradeHref(trade.tradeId)}>
              {trade.symbol} {trade.entryDate}
            </a>{' '}
            (row {trade.rows.join(', ')}): {changes(trade)}
            {trade.kept.length > 0 && `; keeps your ${trade.kept.join(', ')}`}
            {trade.noteText && (
              <span className="text-muted-foreground block break-words whitespace-pre-wrap">
                {trade.noteText}
              </span>
            )}
            {trade.problems.map((problem) => (
              <span key={problem} className="text-destructive block">
                {problem}
              </span>
            ))}
          </li>
        ))}
      </ul>
      {unmapped && <p>Choose what every setup name means first.</p>}
      <Button data-testid="import-apply" disabled={unmapped || total === 0} onClick={onApply}>
        Apply
      </Button>
    </Card>
  );
}

export function ImportPage() {
  const { data, error: loadError, set } = useLoad<ImportState>('/api/import');
  const { send, sending, error } = useSubmit();
  const [confirming, setConfirming] = useState(false);

  function upload(event: ChangeEvent<HTMLInputElement>) {
    const input = event.target;
    const file = input.files?.[0];
    if (!file) return;
    void send(async () => {
      set(await request<ImportState>('/api/import/workbook', 'POST', file));
    }).then(() => {
      // so that the same file can be chosen again
      input.value = '';
    });
  }

  const loaded = data?.uploaded ? data : null;
  const changing = loaded
    ? loaded.preview.trades.filter((t) => t.stops || t.setup || t.noPlan || t.notes).length
    : 0;

  return (
    <section aria-labelledby="import-heading" className="space-y-3">
      <h2 id="import-heading" className="text-2xl font-semibold tracking-tight">
        Import the workbook
      </h2>
      <Card className="space-y-2 p-4 text-sm">
        <p>
          Adds setups, stops and notes from your trade log to the trades already here. Nothing you
          typed is replaced, and nothing changes until you press Apply.
        </p>
        <label className="block">
          Trade log (.xlsx)
          <input
            type="file"
            accept=".xlsx"
            data-testid="import-file"
            className={fileInput}
            disabled={sending}
            onChange={upload}
          />
        </label>
      </Card>
      {(error ?? loadError) && (
        <p role="alert" data-testid="import-error" className="text-destructive">
          {error ?? loadError}
        </p>
      )}
      {!data && !loadError && <p data-testid="import-loading">Loading…</p>}
      {loaded && (
        <>
          {loaded.warnings.length > 0 && (
            <Card role="alert" data-testid="import-warnings" className="p-4 text-sm">
              {loaded.warnings.map((warning) => (
                <p key={warning}>{warning}</p>
              ))}
            </Card>
          )}
          <SetupMapping texts={loaded.setupTexts} onChanged={set} />
          <RowList data={loaded} onChanged={set} />
          <Preview data={loaded} onApply={() => setConfirming(true)} />
          <ImportReport report={loaded.report} />
        </>
      )}
      {loaded && confirming && (
        <Dialog
          open
          title="Apply the import"
          testId="import-confirm-modal"
          onClose={() => !sending && setConfirming(false)}
        >
          <p className="mb-3 text-sm">
            This adds to {count(changing, 'trade')}. Back up first if you have not: it cannot be
            undone in one step.
          </p>
          <div className="flex justify-end gap-2">
            <Button
              variant="secondary"
              data-testid="import-confirm-cancel"
              disabled={sending}
              onClick={() => setConfirming(false)}
            >
              Cancel
            </Button>
            <Button
              data-testid="import-confirm-save"
              disabled={sending}
              onClick={() =>
                void send(async () => {
                  const token = loaded.preview.token;
                  set(await request<ImportState>('/api/import/apply', 'POST', { token }));
                }).then(() => setConfirming(false))
              }
            >
              Apply
            </Button>
          </div>
        </Dialog>
      )}
    </section>
  );
}
