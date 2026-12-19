import { Button } from '@/components/ui/button';
import { Table, Td, Th } from '@/components/ui/table';
import { money } from '@/money';
import type { CashItem } from './types';

const SOURCES: Record<string, string> = { manual: 'typed by you', ibkr: 'IBKR' };

export function CashList({
  items,
  onEdit,
  onVoid,
  sending,
}: {
  items: CashItem[];
  onEdit: (item: CashItem) => void;
  onVoid: (item: CashItem) => void;
  sending: boolean;
}) {
  return (
    <Table label="Cash items" data-testid="account-cash">
      <thead>
        <tr>
          <Th>Date</Th>
          <Th>Type</Th>
          <Th className="text-right">Amount</Th>
          <Th className="text-right">In USD</Th>
          <Th>Source</Th>
          <Th>Description</Th>
          <Th>
            <span className="sr-only">Actions</span>
          </Th>
        </tr>
      </thead>
      <tbody>
        {items.map((item, index) => (
          <tr
            key={item.id ?? index}
            data-testid="account-cash-row"
            className={item.counted ? undefined : 'text-muted-foreground'}
          >
            <Td>{item.day}</Td>
            <Td>
              {item.kind}
              {item.kind === 'other' && item.source !== 'manual' && ' (type not known)'}
              {item.kind === 'borrow' && ' (counted in trades)'}
            </Td>
            <Td className="text-right">
              {money(item.amount)} {item.currency}
            </Td>
            <Td className="text-right">{item.usd === null ? 'no rate' : money(item.usd)}</Td>
            <Td>
              {SOURCES[item.source] ?? item.source}
              {item.voided ? ', voided' : !item.counted && ', not counted twice'}
            </Td>
            <Td className="max-w-80 whitespace-normal">
              {item.symbol && `${item.symbol} `}
              {item.note}
            </Td>
            <Td>
              {item.id && !item.voided && (
                <span className="flex gap-1">
                  <Button
                    variant="secondary"
                    className="px-2 py-1 text-xs"
                    data-testid="account-cash-edit"
                    disabled={sending}
                    onClick={() => onEdit(item)}
                  >
                    Edit
                  </Button>
                  <Button
                    variant="secondary"
                    className="px-2 py-1 text-xs"
                    data-testid="account-cash-void"
                    disabled={sending}
                    onClick={() => onVoid(item)}
                  >
                    Void
                  </Button>
                </span>
              )}
            </Td>
          </tr>
        ))}
      </tbody>
    </Table>
  );
}
