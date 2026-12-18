/** Closed trades by setup, sector, direction, weekday of entry and holding time (PERF-P0-011). */
import { useLoad } from '@/useLoad';
import { GroupTable } from './GroupTable';
import { Provisional } from './Provisional';
import { useSummaryFilter } from './StatisticsPage';
import type { Breakdowns } from './types';

const TITLES = [
  ['setup', 'By setup'],
  ['sector', 'By sector'],
  ['direction', 'By direction'],
  ['weekday', 'By weekday of entry'],
  ['holding', 'By holding time'],
] as const;

export function BreakdownsView() {
  const { path, bar } = useSummaryFilter('/api/statistics/breakdowns');
  const { data, error } = useLoad<Breakdowns>(path);
  return (
    <div className="space-y-4">
      {bar}
      {error && (
        <p data-testid="statistics-error" role="alert" className="text-loss">
          {error}
        </p>
      )}
      <Provisional state={data?.provisional} />
      {data && (
        <>
          <p data-testid="breakdown-note" className="text-muted-foreground text-xs">
            Closed trades only. Each breakdown's groups add up to all of them. A group under 10
            trades is a small sample: too few to draw conclusions from.
          </p>
          {TITLES.map(([name, title]) => (
            <div key={name} data-testid="breakdown-table">
              <GroupTable
                title={title}
                rows={data.groups[name]}
                rowId="breakdown-row"
                csv={{ testId: 'breakdown-csv', id: name, name: `breakdown-${name}` }}
              />
            </div>
          ))}
        </>
      )}
    </div>
  );
}
