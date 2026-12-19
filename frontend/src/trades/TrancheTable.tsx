import { useRef, useState } from 'react';
import { ApiError, messageOf, request } from '@/api';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { shown, trancheName } from '@/format';
import { money } from '@/money';
import type { TradeDetail, Tranche } from '@/types';
import { CorrectionDialog } from './CorrectionDialog';
import { type Regroup, RegroupDialog } from './RegroupDialog';
import { StopDialog, type StopValues } from './StopDialog';
import { StopHistory } from './StopHistory';

type Asking =
  | { kind: 'stop' | 'correct'; tranche: Tranche; name: string }
  | { kind: 'all' }
  | { kind: 'regroup'; tranche: Tranche | null }
  | null;

const path = (tranche: Tranche, what: string) => `/api/tranches/${tranche.id}/${what}`;

/** Each entry and add with its figures and stops (the plan calls these tranches). */
export function TrancheTable({
  trade,
  stale,
  reload,
}: {
  trade: TradeDetail;
  /** the page could not be refreshed, so what it shows may be out of date */
  stale: boolean;
  reload: () => Promise<boolean>;
}) {
  const [asking, setAsking] = useState<Asking>(null);
  const editable = trade.status !== 'voided';
  // entries already saved in the open "all" dialog, so a retry does not record them twice
  const saved = useRef(new Map<string, string>()); // tranche id -> its name
  const stillOpen = trade.tranches
    .map((tranche, index) => ({ tranche, name: trancheName(index) }))
    .filter(({ tranche }) => tranche.id && tranche.openQuantity !== '0');

  const [regroupError, setRegroupError] = useState<string | null>(null);
  const known = trade.tranches.filter((t) => t.id);
  const chosen = trade.tranches.some((t) => t.key.startsWith('group:'));

  async function regroup(values: Regroup) {
    if (values.kind === 'merge')
      await request(`/api/trades/${trade.id}/merge`, 'POST', { trancheIds: values.trancheIds });
    else
      await request(`/api/tranches/${values.trancheId}/split`, 'POST', {
        fillIds: values.fillIds,
      });
    await reload();
  }

  async function undoGrouping() {
    setRegroupError(null);
    try {
      await request(`/api/trades/${trade.id}/grouping/reset`, 'POST', {});
      await reload();
    } catch (problem) {
      setRegroupError(messageOf(problem));
    }
  }

  async function setStop(tranche: Tranche, values: StopValues) {
    await request(path(tranche, 'stops'), 'POST', values);
    await reload();
  }

  async function setAll(values: StopValues) {
    const failed: string[] = [];
    for (const { tranche, name } of stillOpen) {
      // a saved stop stays; changing it is a move of its own, never a side effect of a retry
      if (saved.current.has(tranche.id!)) continue;
      try {
        await request(path(tranche, 'stops'), 'POST', values);
        saved.current.set(tranche.id!, name);
      } catch (problem) {
        failed.push(`${name}: ${messageOf(problem)}`);
      }
    }
    await reload();
    if (!failed.length) return;
    const done = [...saved.current.values()];
    const already = done.length
      ? ` Saved for ${done.join(', ')}; trying again applies only to the rest.`
      : '';
    throw new ApiError(`Not saved for ${failed.join(' ')}${already}`, 422);
  }

  return (
    <div className="space-y-3">
      {editable && (known.length > 1 || chosen) && (
        <div className="flex flex-wrap gap-2">
          {known.length > 1 && (
            <Button
              data-testid="trade-detail-merge"
              disabled={stale}
              onClick={() => setAsking({ kind: 'regroup', tranche: null })}
            >
              Merge entries
            </Button>
          )}
          {chosen && (
            <Button
              data-testid="trade-detail-grouping-reset"
              disabled={stale}
              onClick={() => void undoGrouping()}
            >
              Undo merges and splits
            </Button>
          )}
        </div>
      )}
      {regroupError && (
        <p role="alert" data-testid="regroup-error" className="text-destructive text-sm">
          {regroupError}
        </p>
      )}
      {editable && stillOpen.length > 1 && (
        <Button
          data-testid="trade-stop-all"
          disabled={stale}
          onClick={() => {
            saved.current.clear();
            setAsking({ kind: 'all' });
          }}
        >
          One stop for all open entries
        </Button>
      )}
      {trade.tranches.map((tranche, index) => {
        const name = trancheName(index);
        return (
          <Card key={tranche.key} data-testid="tranche-card" className="p-4">
            <h3 className="text-base font-semibold">{name}</h3>
            {/* the position, then its stop and risk as one ruled strip */}
            <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-sm md:grid-cols-4">
              {[
                ['Shares', tranche.quantity],
                ['Still open', tranche.openQuantity],
                ['Average entry', money(tranche.avgEntry)],
                ['Net', money(tranche.net)],
              ].map(([label, value]) => (
                <div key={label}>
                  <dt className="text-muted-foreground">{label}</dt>
                  <dd className="font-medium">{value}</dd>
                </div>
              ))}
            </dl>
            <dl
              data-testid="tranche-stop-strip"
              className="bg-background mt-3 grid grid-cols-2 divide-x divide-y rounded-md border text-sm md:grid-cols-4 md:divide-y-0"
            >
              {[
                ['Original stop', money(tranche.originalStop)],
                ['Current stop', money(tranche.currentStop)],
                ['Initial risk', money(tranche.risk)],
                ['R', shown(tranche.r)],
              ].map(([label, value]) => (
                <div key={label} className="px-3 py-2">
                  <dt className="text-muted-foreground text-xs">{label}</dt>
                  <dd className="font-semibold">{value}</dd>
                </div>
              ))}
            </dl>
            {tranche.estimated && (
              <p className="text-sm">The stop is estimated, so it counts in no R figure.</p>
            )}
            <StopHistory stops={tranche.stops} />
            {editable && tranche.id && (
              <div className="mt-3 flex flex-wrap gap-2">
                {/* one button for both, so focus returns to it after the first stop */}
                <Button
                  data-testid={
                    tranche.originalStop === null ? 'tranche-stop-set' : 'tranche-stop-move'
                  }
                  disabled={stale}
                  aria-label={`${tranche.originalStop === null ? 'Set' : 'Move'} stop for ${name}`}
                  onClick={() => setAsking({ kind: 'stop', tranche, name })}
                >
                  {tranche.originalStop === null ? 'Set stop' : 'Move stop'}
                </Button>
                {tranche.fillIds.length > 1 && (
                  <Button
                    variant="secondary"
                    data-testid="trade-detail-split"
                    disabled={stale}
                    aria-label={`Split ${name}`}
                    onClick={() => setAsking({ kind: 'regroup', tranche })}
                  >
                    Split
                  </Button>
                )}
                {tranche.originalStop !== null && (
                  <Button
                    data-testid="tranche-stop-correct"
                    disabled={stale}
                    aria-label={`Correct original stop for ${name}`}
                    onClick={() => setAsking({ kind: 'correct', tranche, name })}
                  >
                    Correct original
                  </Button>
                )}
              </div>
            )}
          </Card>
        );
      })}

      {asking?.kind === 'stop' && (
        <StopDialog
          open
          title={`${asking.tranche.originalStop === null ? 'Set' : 'Move'} stop: ${asking.name}`}
          onClose={() => setAsking(null)}
          onSubmit={(values) => setStop(asking.tranche, values)}
        />
      )}
      {asking?.kind === 'regroup' && (
        <RegroupDialog
          open
          trade={trade}
          tranche={asking.tranche}
          onClose={() => setAsking(null)}
          onSubmit={regroup}
        />
      )}
      {asking?.kind === 'all' && (
        <StopDialog
          open
          title="One stop for all open entries"
          onClose={() => setAsking(null)}
          onSubmit={setAll}
        />
      )}
      {asking?.kind === 'correct' && (
        <CorrectionDialog
          open
          title={`Correct original stop: ${asking.name}`}
          onClose={() => setAsking(null)}
          onSubmit={async (values) => {
            await request(path(asking.tranche, 'stop-corrections'), 'POST', values);
            await reload();
          }}
        />
      )}
    </div>
  );
}
