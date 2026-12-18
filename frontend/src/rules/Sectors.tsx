import { type FormEvent, useState } from 'react';
import { request } from '@/api';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Table, Td, Th } from '@/components/ui/table';
import { useSubmit } from '@/trades/useSubmit';
import type { RulesState, TickerSector } from './types';

function SectorRow({
  ticker,
  onSaved,
}: {
  ticker: TickerSector;
  onSaved: (state: RulesState) => void;
}) {
  const [name, setName] = useState(ticker.sector ?? '');
  const { send, sending, error } = useSubmit();

  function save(event: FormEvent) {
    event.preventDefault();
    const body = { symbol: ticker.symbol, sector: name.trim() };
    void send(async () => onSaved(await request<RulesState>('/api/rules/sectors', 'PUT', body)));
  }

  return (
    <tr data-testid="limits-sector-row">
      <Td>{ticker.symbol}</Td>
      <Td>{ticker.sector ?? 'none'}</Td>
      <Td>
        <form onSubmit={save} className="flex gap-2">
          <Input
            aria-label={`Sector of ${ticker.symbol}`}
            data-testid="limits-sector-name"
            list="limits-sector-names"
            maxLength={60}
            className="min-w-32"
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
          <Button
            type="submit"
            data-testid="limits-sector-save"
            aria-label={`Save the sector of ${ticker.symbol}`}
            disabled={sending || name.trim() === (ticker.sector ?? '')}
          >
            Save
          </Button>
        </form>
        {error && (
          <p role="alert" data-testid="limits-sector-error" className="text-destructive">
            {error}
          </p>
        )}
      </Td>
    </tr>
  );
}

export function Sectors({
  sectors,
  onSaved,
}: {
  sectors: TickerSector[];
  onSaved: (state: RulesState) => void;
}) {
  const names = [...new Set(sectors.flatMap((s) => s.sector ?? []))].sort();
  return (
    <section aria-labelledby="limits-sectors-heading" className="space-y-3 text-sm">
      <h3 id="limits-sectors-heading" className="text-base font-semibold">
        Sectors
      </h3>
      <datalist id="limits-sector-names">
        {names.map((name) => (
          <option key={name} value={name} />
        ))}
      </datalist>
      {sectors.length === 0 ? (
        <p data-testid="limits-sector-empty">No tickers traded yet.</p>
      ) : (
        <Table label="Sector of each ticker">
          <thead>
            <tr>
              <Th>Ticker</Th>
              <Th>Sector</Th>
              <Th>Change</Th>
            </tr>
          </thead>
          <tbody>
            {sectors.map((ticker) => (
              <SectorRow key={ticker.symbol} ticker={ticker} onSaved={onSaved} />
            ))}
          </tbody>
        </Table>
      )}
    </section>
  );
}
