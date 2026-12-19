import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Table, Td, Th } from '@/components/ui/table';
import { easternTime } from '@/easternTime';
import { money } from '@/money';
import type { FillView } from '@/types';

/** The value that counts, with the one received beside it when they differ. */
function Value({ now, was }: { now: string; was: string }) {
  return (
    <>
      {now}
      {now !== was && <span className="text-muted-foreground"> (was {was})</span>}
    </>
  );
}

export interface FillActions {
  disabled: boolean;
  onCorrect: (fill: FillView) => void;
  onVoid: (fill: FillView) => void;
}

export function FillTable({ fills, actions }: { fills: FillView[]; actions?: FillActions }) {
  return (
    <Table label="Executions">
      <thead>
        <tr>
          {['Time', 'Side', 'Shares', 'Price', 'Commission', 'Source'].map((name) => (
            <Th key={name}>{name}</Th>
          ))}
          {actions && <Th>Change</Th>}
        </tr>
      </thead>
      <tbody>
        {fills.map((f) => (
          <tr key={f.id} data-testid="fill-row" data-id={f.id}>
            <Td>
              <Value now={easternTime(f.executedAt)} was={easternTime(f.original.executedAt)} />
            </Td>
            <Td>{f.side === 'buy' ? 'Buy' : 'Sell'}</Td>
            <Td>
              <Value now={f.quantity} was={f.original.quantity} />
            </Td>
            <Td>
              <Value now={money(f.price)} was={money(f.original.price)} />
            </Td>
            <Td>
              <Value now={money(f.commission)} was={money(f.original.commission)} />
            </Td>
            <Td>
              {f.source === 'manual' ? <Badge>Manual</Badge> : 'Synced'}
              {f.adjustments.map((a) => (
                <span key={a.createdAt} className="text-muted-foreground block text-xs">
                  Corrected: {a.reason}
                </span>
              ))}
            </Td>
            {actions && (
              <Td>
                <div className="flex gap-2">
                  <Button
                    variant="secondary"
                    className="px-2 py-1 text-xs"
                    data-testid="fill-correct"
                    aria-label={`Correct ${f.side} of ${f.quantity} at ${f.price}`}
                    disabled={actions.disabled}
                    onClick={() => actions.onCorrect(f)}
                  >
                    Correct
                  </Button>
                  {f.source === 'manual' && (
                    <Button
                      variant="secondary"
                      className="px-2 py-1 text-xs"
                      data-testid="fill-void"
                      aria-label={`Void ${f.side} of ${f.quantity} at ${f.price}`}
                      disabled={actions.disabled}
                      onClick={() => actions.onVoid(f)}
                    >
                      Void
                    </Button>
                  )}
                </div>
              </Td>
            )}
          </tr>
        ))}
      </tbody>
    </Table>
  );
}
