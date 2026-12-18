import { useLoad } from '@/useLoad';
import { Bans } from './Bans';
import { LimitsForm } from './LimitsForm';
import { Sectors } from './Sectors';
import { TierProgress } from '@/room/TierProgress';
import type { RulesState } from './types';

/** The user's own limits, banned tickers and sectors (RUL-P0-015, 016, 020). */
export function LimitsPage() {
  const { data, error, set } = useLoad<RulesState>('/api/rules');
  return (
    <section aria-labelledby="limits-heading" className="space-y-6">
      <h2 id="limits-heading" className="text-2xl font-semibold tracking-tight">
        Limits
      </h2>
      {error && (
        <p role="alert" data-testid="limits-load-error" className="text-destructive">
          {error}
        </p>
      )}
      {!data && !error && <p data-testid="limits-loading">Loading…</p>}
      {data && (
        <>
          <LimitsForm saved={data.limits} onSaved={set} />
          {data.limits?.active === 'drawdown' && <TierProgress />}
          <Bans bans={data.bans} onSaved={set} />
          <Sectors sectors={data.sectors} onSaved={set} />
        </>
      )}
    </section>
  );
}
