import { Amount } from '@/Amount';
import { Card } from '@/components/ui/card';
import { percent, shown } from '@/format';
import type { Totals as Figures } from '@/types';

export function Totals({ totals }: { totals: Figures }) {
  const count = totals.closed === 1 ? '1 closed trade' : `${totals.closed} closed trades`;
  const figures = [
    ['Net profit', <Amount value={totals.net} />],
    ['Win rate', percent(totals.winRate)],
    ['Win/loss ratio', totals.winLossRatio ? `${totals.winLossRatio} : 1` : shown(null)],
  ] as const;

  return (
    <section data-testid="trade-totals" aria-label="Totals" className="mb-4">
      <dl className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        {figures.map(([label, value]) => (
          <Card key={label} className="p-4">
            <dt className="text-muted-foreground text-sm">{label}</dt>
            <dd className="text-2xl font-semibold">{value}</dd>
          </Card>
        ))}
      </dl>
      <p className="text-muted-foreground mt-1 text-xs">
        From {count} in this list. Open and voided trades, deposits and unassigned borrow fees are
        not included.
      </p>
    </section>
  );
}
