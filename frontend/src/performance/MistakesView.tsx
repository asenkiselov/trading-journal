/** What rule breaks and mistakes cost (PERF-P0-012, D-023). Nothing is worked out here. */
import { ruleOf } from '@/breaks/names';
import { useLoad } from '@/useLoad';
import { GroupTable } from './GroupTable';
import { Provisional } from './Provisional';
import { useSummaryFilter } from './StatisticsPage';
import type { Mistakes } from './types';

export function MistakesView() {
  const { path, bar } = useSummaryFilter('/api/statistics/mistakes');
  const { data, error } = useLoad<Mistakes>(path);
  return (
    <div className="space-y-6">
      {bar}
      {error && (
        <p data-testid="statistics-error" role="alert" className="text-loss">
          {error}
        </p>
      )}
      <Provisional state={data?.provisional} />
      {data && (
        <>
          <GroupTable
            title="Clean against with a break"
            csv={{ testId: 'mistakes-csv', id: 'overall', name: 'mistakes-overall' }}
            rows={data.overall}
            rowId="mistakes-row"
          >
            <p className="text-muted-foreground text-xs">
              Closed trades with at least one rule break, against those with none. Breaks from
              before you saved any limits do not count.
            </p>
          </GroupTable>
          <p data-testid="mistakes-overlap-note" className="text-muted-foreground text-xs">
            A trade with two breaks, or two mistake tags, is in more than one row below, so these
            rows are not added together.
          </p>
          {data.byRule.length === 0 ? (
            <p data-testid="mistakes-no-breaks" className="text-muted-foreground text-sm">
              No rule was broken on these trades.
            </p>
          ) : (
            <GroupTable
              title="By rule broken"
              csv={{ testId: 'mistakes-csv', id: 'rule', name: 'mistakes-rule' }}
              rows={data.byRule}
              rowId="mistakes-row"
              name={(row) => ruleOf(String(row.key)).broken}
            />
          )}
          {data.byTag.length === 0 ? (
            <p data-testid="mistakes-no-tags" className="text-muted-foreground text-sm">
              No mistake tags on these trades.
            </p>
          ) : (
            <GroupTable
              title="By mistake tag"
              csv={{ testId: 'mistakes-csv', id: 'tag', name: 'mistakes-tag' }}
              rows={data.byTag}
              rowId="mistakes-row"
            />
          )}
          <GroupTable
            title="Planned against unplanned"
            csv={{ testId: 'mistakes-csv', id: 'plans', name: 'mistakes-plans' }}
            rows={data.plans}
            rowId="mistakes-row"
          >
            <p data-testid="mistakes-plans-note" className="text-muted-foreground text-xs">
              Unplanned: entered with no plan, on a FAIL plan, or less than 24 hours after the plan.
              Planned: linked to a plan, with none of those. Not checked: neither, such as trades
              from before you saved any limits.
            </p>
          </GroupTable>
        </>
      )}
    </div>
  );
}
