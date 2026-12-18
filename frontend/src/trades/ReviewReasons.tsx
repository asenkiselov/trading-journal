import { Card } from '@/components/ui/card';
import { trancheName } from '@/format';
import type { TradeDetail } from '@/types';

function reasons(trade: TradeDetail) {
  const found: string[] = [];
  if (!trade.noPlan && !trade.setup) found.push('No setup chosen, and not marked as no plan.');
  if (!trade.noPlan && trade.setup && !trade.setup.confirmed)
    found.push('The setup is not confirmed.');
  trade.tranches.forEach((t, index) => {
    if (t.originalStop === null) found.push(`${trancheName(index)} has no stop.`);
    else if (!t.stopConfirmed) found.push(`${trancheName(index)} has a stop to confirm.`);
  });
  if (trade.conflict?.setupId) found.push('After a sync, two setups disagree.');
  if (trade.conflict?.notes) found.push('After a sync, two sets of notes disagree.');
  if (trade.conflict?.exitReasonId) found.push('After a sync, two exit reasons disagree.');
  if (trade.conflict?.lesson) found.push('After a sync, two lessons disagree.');
  for (const stop of trade.conflict?.stops ?? []) {
    const index = trade.tranches.findIndex((t) => t.id !== null && t.id === stop.tranche);
    const which = index < 0 ? '' : ` for ${trancheName(index)}`;
    found.push(
      `After a sync, stops disagree${which}: ${stop.prices.join(', ')}. Correct or set the original stop there.`,
    );
  }
  if (trade.error) found.push(trade.error);
  return found;
}

export function ReviewReasons({ trade }: { trade: TradeDetail }) {
  return (
    <Card data-testid="trade-review-reasons" className="p-4">
      <h3 className="mb-1 text-base font-semibold">Needs review</h3>
      <p className="text-muted-foreground mb-2 text-sm">No R is counted until this is settled.</p>
      <ul className="list-disc pl-5 text-sm">
        {reasons(trade).map((reason) => (
          <li key={reason}>{reason}</li>
        ))}
      </ul>
    </Card>
  );
}
