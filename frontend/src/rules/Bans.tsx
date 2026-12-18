import { type FormEvent, useState } from 'react';
import { request } from '@/api';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Table, Td, Th } from '@/components/ui/table';
import { easternTime, wallClock } from '@/easternTime';
import { useSubmit } from '@/trades/useSubmit';
import type { Ban, RulesState } from './types';

const STATUS = { current: 'Current', upcoming: 'Not started', ended: 'Ended' } as const;
const today = () => wallClock(new Date()).slice(0, 10);

export function Bans({ bans, onSaved }: { bans: Ban[]; onSaved: (state: RulesState) => void }) {
  const empty = { symbol: '', fromDate: today(), untilDate: '', reason: '' };
  const [values, setValues] = useState(empty);
  const { send, sending, error } = useSubmit();

  const change = (path: string, body?: unknown, done?: () => void) =>
    send(async () => {
      onSaved(await request<RulesState>(path, 'POST', body));
      done?.();
    });
  const field = (name: keyof typeof empty, id: string) => ({
    id: `limits-ban-${id}`,
    'data-testid': `limits-ban-${id}`,
    required: true,
    value: values[name],
    onChange: (event: { target: { value: string } }) =>
      setValues((now) => ({ ...now, [name]: event.target.value })),
  });

  function add(event: FormEvent) {
    event.preventDefault();
    void change('/api/rules/bans', values, () => setValues(empty));
  }

  return (
    <section aria-labelledby="limits-bans-heading" className="space-y-3 text-sm">
      <h3 id="limits-bans-heading" className="text-base font-semibold">
        Banned tickers
      </h3>
      <form onSubmit={add} className="grid items-end gap-2 sm:grid-cols-2 lg:grid-cols-5">
        <div>
          <Label htmlFor="limits-ban-symbol">Ticker</Label>
          <Input maxLength={40} {...field('symbol', 'symbol')} />
        </div>
        <div>
          <Label htmlFor="limits-ban-from">From (today or later)</Label>
          <Input type="date" min={today()} {...field('fromDate', 'from')} />
        </div>
        <div>
          <Label htmlFor="limits-ban-until">Last day</Label>
          <Input type="date" min={values.fromDate} {...field('untilDate', 'until')} />
        </div>
        <div>
          <Label htmlFor="limits-ban-reason">Reason</Label>
          <Input maxLength={500} {...field('reason', 'reason')} />
        </div>
        <Button type="submit" data-testid="limits-ban-save" disabled={sending}>
          Add ban
        </Button>
      </form>
      {error && (
        <p role="alert" data-testid="limits-ban-error" className="text-destructive">
          {error}
        </p>
      )}
      {bans.length === 0 ? (
        <p data-testid="limits-ban-empty">No banned tickers.</p>
      ) : (
        <Table label="Banned tickers">
          <thead>
            <tr>
              <Th>Ticker</Th>
              <Th>Status</Th>
              <Th>From</Th>
              <Th>Last day</Th>
              <Th>Reason</Th>
              <Th>
                <span className="sr-only">Actions</span>
              </Th>
            </tr>
          </thead>
          <tbody>
            {bans.map((ban) => (
              <tr key={ban.id} data-testid="limits-ban-row" data-id={ban.id}>
                <Td>{ban.symbol}</Td>
                <Td>
                  <Badge data-testid="limits-ban-status">{STATUS[ban.status]}</Badge>
                </Td>
                <Td>{ban.fromDate}</Td>
                <Td>
                  {ban.untilDate}
                  {ban.endedAt && ` (ended early ${easternTime(ban.endedAt)})`}
                </Td>
                <Td className="max-w-80 whitespace-normal">{ban.reason}</Td>
                <Td>
                  {ban.status !== 'ended' && (
                    <Button
                      data-testid="limits-ban-end"
                      aria-label={`End the ban on ${ban.symbol} now`}
                      disabled={sending}
                      onClick={() => void change(`/api/rules/bans/${ban.id}/end`)}
                    >
                      End now
                    </Button>
                  )}
                </Td>
              </tr>
            ))}
          </tbody>
        </Table>
      )}
    </section>
  );
}
