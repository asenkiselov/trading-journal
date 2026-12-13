import { Badge } from '@/components/ui/badge';
import { Table, Td, Th } from '@/components/ui/table';
import { easternTime } from '@/easternTime';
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

export function FillTable({ fills }: { fills: FillView[] }) {
  return (
    <Table label="Executions">
      <thead>
        <tr>
          {['Time', 'Side', 'Shares', 'Price', 'Commission', 'Source'].map((name) => (
            <Th key={name}>{name}</Th>
          ))}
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
              <Value now={f.price} was={f.original.price} />
            </Td>
            <Td>
              <Value now={f.commission} was={f.original.commission} />
            </Td>
            <Td>
              {f.source === 'manual' ? <Badge>Manual</Badge> : 'Synced'}
              {f.adjustments.map((a) => (
                <span key={a.createdAt} className="text-muted-foreground block text-xs">
                  Corrected: {a.reason}
                </span>
              ))}
            </Td>
          </tr>
        ))}
      </tbody>
    </Table>
  );
}
