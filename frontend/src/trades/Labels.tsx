import { Badge } from '@/components/ui/badge';
import { DIRECTIONS, RESULTS } from '@/format';
import type { TradeSummary } from '@/types';

const TONES = { win: 'gain', loss: 'loss', be: 'none', open: 'open' } as const;

/** Win, Loss, Break even, Open or Voided, in words and colour. */
export function ResultLabel({ trade }: { trade: TradeSummary }) {
  if (trade.status === 'voided') return <Badge>Voided</Badge>;
  return <Badge tone={TONES[trade.result]}>{RESULTS[trade.result]}</Badge>;
}

export function SideLabel({ direction }: { direction: TradeSummary['direction'] }) {
  // long and short are directions, not results: their own colours, no fill
  return <Badge tone={direction}>{DIRECTIONS[direction]}</Badge>;
}
