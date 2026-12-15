import { Card } from '@/components/ui/card';
import { useFresh } from '@/breaks/useBreaks';
import { cut } from '@/breaks/names';
import { percent } from '@/format';
import type { GoalState, Progress } from './types';

const STATES: Record<GoalState, string> = {
  met: 'Met',
  not_met: 'Not met yet',
  uncertain: 'Not certain',
};
const na = (value: string | null, other: string | null = null) =>
  value === null ? 'n/a' : cut(value, other);

/** The two goals before the normal tier (RUL-P1-003). Switching is the user's choice. */
export function TierProgress() {
  const { data, error } = useFresh<Progress>('/api/rules/progress');
  return (
    <Card data-testid="progress" className="space-y-3 p-4 text-sm">
      <h3 className="text-base font-semibold">On the way to the normal tier</h3>
      {error && (
        <p role="alert" data-testid="progress-error" className="text-destructive">
          The progress could not be loaded. {error}
        </p>
      )}
      {data && !error && <Goals data={data} />}
    </Card>
  );
}

function Goals({ data }: { data: Progress }) {
  const { days, results } = data;
  return (
    <>
      <div data-testid="progress-days">
        <p>
          <span className="font-semibold">Days without a break:</span>{' '}
          {days.days === null ? 'n/a' : `${days.days} of ${days.goal}`}
          {days.since && ` (since ${days.since})`}. {STATES[days.state]}.
        </p>
        {days.missing.length > 0 && (
          <p className="text-muted-foreground">{days.missing.join('; ')}.</p>
        )}
      </div>
      <div data-testid="progress-results">
        <p>
          <span className="font-semibold">Win rate × win/loss ratio:</span>{' '}
          {na(results.result, results.goal)}, should be above {results.goal}.{' '}
          {STATES[results.state]}.
        </p>
        <p className="text-muted-foreground">
          {results.trades < results.goalTrades
            ? `Only ${results.trades} of ${results.goalTrades} closed trades so far.`
            : `Over the last ${results.goalTrades} closed trades.`}{' '}
          Win rate {results.winRate === null ? 'n/a' : percent(results.winRate)}, win/loss ratio{' '}
          {na(results.ratio)}.{results.missing.length > 0 && ` ${results.missing.join('; ')}.`}
        </p>
      </div>
      {days.state === 'met' && results.state === 'met' && (
        <p data-testid="progress-ready" role="status" className="font-semibold">
          Both goals are met. You can switch to the normal tier above when you choose to.
        </p>
      )}
    </>
  );
}
