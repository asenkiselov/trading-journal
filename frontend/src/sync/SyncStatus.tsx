import { type ReactNode, useState } from 'react';
import { request } from '@/api';
import { BackupStatus } from '@/backup/BackupStatus';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { easternTime } from '@/easternTime';
import { money } from '@/money';
import { VoidDialog } from '@/trades/VoidDialog';
import type { Status } from '@/types';
import { useLoad } from '@/useLoad';
import { countsText } from './counts';
import { LoadFile } from './LoadFile';
import { needsLook } from './needsLook';
import { SplitDialog } from './SplitDialog';
import { SyncHistory } from './SyncHistory';
import { SyncNow } from './SyncNow';

function Section({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <Card data-testid={`sync-${id}`} className="p-4 text-sm">
      <h3 className="mb-1 text-base font-semibold">{title}</h3>
      {children}
    </Card>
  );
}

function Lines<T>({ items, line }: { items: T[]; line: (item: T) => ReactNode }) {
  return (
    <ul className="list-disc space-y-1 pl-5">
      {items.map((item, index) => (
        <li key={index}>{line(item)}</li>
      ))}
    </ul>
  );
}

type Duplicate = Status['warnings']['possibleDuplicates'][number];

export function SyncStatus() {
  const { data, error, reload } = useLoad<Status>('/api/sync/status');
  const [voiding, setVoiding] = useState<Duplicate | null>(null);
  const warnings = data?.warnings;
  // a loaded file adds a run: the history is read again
  const [loads, setLoads] = useState(0);
  const [splitting, setSplitting] = useState(false);
  const said = countsText(data?.counts ?? null);

  return (
    <section aria-labelledby="sync-heading" className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="sync-heading" className="text-2xl font-semibold tracking-tight">
          Sync
        </h2>
        <div className="flex items-center gap-2">
          <Button variant="secondary" data-testid="sync-split" onClick={() => setSplitting(true)}>
            Stock split
          </Button>
          {data?.connected && <SyncNow onDone={reload} />}
        </div>
      </div>
      {error && (
        <p role="alert" data-testid="sync-error" className="text-destructive">
          {error}
        </p>
      )}
      {!data && !error && <p data-testid="sync-loading">Loading…</p>}
      {data && !data.connected && (
        <Card data-testid="sync-empty" className="p-4 text-sm">
          No IBKR connection is set up. On the Mac, run <code>scripts/sync.sh real setup</code>; the
          README explains the steps. The token is never entered here.
        </Card>
      )}
      {data?.lastError && (
        <Section id="last-error" title="The last sync failed">
          <p>{data.lastError}</p>
        </Section>
      )}
      {data?.connected && (
        <Section id="summary" title="Last successful sync">
          {data.lastSuccess ? (
            <>
              <p>{easternTime(data.lastSuccess)}</p>
              <p>
                Covers {data.periodFrom} to {data.periodTo}.
              </p>
              <p>{said || 'Nothing new.'}</p>
            </>
          ) : (
            <p>No sync has succeeded yet.</p>
          )}
        </Section>
      )}
      {data?.connected && !needsLook(data) && (
        <p data-testid="sync-clear" className="text-sm">
          Nothing needs a look.
        </p>
      )}
      {warnings?.token && (
        <Section id="token" title="IBKR token">
          <p>
            {warnings.token.rejected
              ? 'IBKR rejected the token. Make a new one and store it in the Keychain.'
              : warnings.token.daysLeft! < 0
                ? 'The token has expired.'
                : `The token expires in ${warnings.token.daysLeft} days.`}
          </p>
        </Section>
      )}
      {!!warnings?.positions.length && (
        <Section id="positions" title="Positions that disagree">
          <Lines
            items={warnings.positions}
            line={(p) => `${p.symbol}: app ${p.app}, IBKR ${p.broker} on ${p.date} (${p.account})`}
          />
        </Section>
      )}
      {!!warnings?.possibleDuplicates.length && (
        <Section id="duplicates" title="Typed executions that the sync also brought">
          <Lines
            items={warnings.possibleDuplicates}
            line={(d) => (
              <>
                {d.symbol}: {d.side === 'buy' ? 'Buy' : 'Sell'} {d.quantity} at {money(d.price)},{' '}
                {easternTime(d.executedAt)}{' '}
                <Button
                  data-testid="sync-duplicate-void"
                  disabled={!!error}
                  aria-label={`Void typed ${d.side} of ${d.quantity} ${d.symbol}`}
                  onClick={() => setVoiding(d)}
                >
                  Void the typed one
                </Button>
              </>
            )}
          />
        </Section>
      )}
      {!!warnings?.unassignedFees.length && (
        <Section id="fees" title="Borrow fees with no short trade">
          <Lines
            items={warnings.unassignedFees}
            line={(f) => `${f.symbol}: ${money(f.amount)} USD on ${f.date} (${f.account})`}
          />
        </Section>
      )}
      {!!warnings?.hiddenTrades.length && (
        <Section id="hidden" title="Trades that a sync removed, with what you had put on them">
          <Lines
            items={warnings.hiddenTrades}
            line={(t) => (
              <>
                {t.symbol} ({t.account}){t.setup && `, setup ${t.setup}`}
                {t.stops.length > 0 && `, stops ${t.stops.join(', ')}`}
                {t.exitReason && `, exit reason ${t.exitReason}`}
                {t.mistakeTags.length > 0 && `, mistakes ${t.mistakeTags.join(', ')}`}
                {t.screenshots > 0 && `, screenshots: ${t.screenshots}`}
                {t.notes && <span className="block whitespace-pre-wrap">{t.notes}</span>}
                {t.lesson && <span className="block whitespace-pre-wrap">Lesson: {t.lesson}</span>}
              </>
            )}
          />
        </Section>
      )}
      {!!warnings?.skipped.length && (
        <Section id="skipped" title="Report lines that were not stored">
          <Lines items={warnings.skipped} line={(line) => line} />
        </Section>
      )}
      {data?.connected && (
        <LoadFile
          onLoaded={() => {
            setLoads((n) => n + 1);
            void reload();
          }}
        />
      )}
      {data?.connected && <SyncHistory key={loads} />}
      {splitting && (
        <SplitDialog open onClose={() => setSplitting(false)} onSubmit={() => void reload()} />
      )}
      <BackupStatus />
      {voiding && (
        <VoidDialog
          open
          title="Void execution"
          warning={`The typed ${voiding.side} of ${voiding.quantity} ${voiding.symbol} at ${money(voiding.price)}, ${easternTime(voiding.executedAt)}, leaves every figure.`}
          onClose={() => setVoiding(null)}
          onSubmit={async (values) => {
            await request(`/api/fills/${voiding.manualFillId}/void`, 'POST', values);
            await reload();
          }}
        />
      )}
    </section>
  );
}
