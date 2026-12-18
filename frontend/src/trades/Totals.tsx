import { Amount } from '@/Amount';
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
    <section data-testid="trade-totals" aria-label="Totals" className="mb-6">
      {/* one ruled strip, not three cards: the figures are what matter */}
      <dl className="bg-card grid grid-cols-1 divide-y rounded-md border sm:grid-cols-3 sm:divide-x sm:divide-y-0">
        {figures.map(([label, value]) => (
          <div key={label} className="px-4 py-3">
            <dt className="text-muted-foreground text-sm">{label}</dt>
            <dd className="text-2xl font-semibold tracking-tight">{value}</dd>
          </div>
        ))}
      </dl>
      <p className="text-muted-foreground mt-1.5 text-xs">
        From {count} in this list. Open and voided trades, deposits and unassigned borrow fees are
        not included.
      </p>
    </section>
  );
}
