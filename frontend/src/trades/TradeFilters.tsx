import { type FormEvent, useState } from 'react';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Select } from '@/components/ui/select';
import { type Filters, tradesHref } from '@/routes';
import type { Setup } from '@/types';

/** Every filter lives in the address, so reload and back keep it. */
/** A date box keeps what is typed and applies it once it is empty or a whole date. */
function DateFilter({
  name,
  label,
  inAddress,
  apply,
}: {
  name: 'from' | 'to';
  label: string;
  inAddress: string;
  apply: (change: Filters) => void;
}) {
  const [date, setDate] = useState(inAddress);
  const [seen, setSeen] = useState(inAddress);
  if (seen !== inAddress) {
    setSeen(inAddress);
    setDate(inAddress);
  }
  return (
    <div>
      <Label htmlFor={name}>{label}</Label>
      <Input
        id={name}
        type="date"
        data-testid={`trade-filter-${name}`}
        value={date}
        onBlur={(event) => {
          // emptying the last part of a date by keyboard fires no change of its own
          const box = event.target;
          if (box.value === '' && !box.validity.badInput && inAddress) apply({ [name]: '' });
        }}
        onChange={(event) => {
          const next = event.target.value;
          setDate(next);
          // while the year is being typed it passes through 0002, 0020 and 0202
          if (event.target.validity.badInput) return;
          if (next === '' || /^(19|20)/.test(next)) apply({ [name]: next });
        }}
      />
    </div>
  );
}

export function TradeFilters({ filters, setups }: { filters: Filters; setups: Setup[] }) {
  const inAddress = filters.symbol ?? '';
  const [symbol, setSymbol] = useState(inAddress);
  const [seen, setSeen] = useState(inAddress);
  // the box follows the address (back, clear filters) without being rebuilt, so focus stays
  if (seen !== inAddress) {
    setSeen(inAddress);
    setSymbol(inAddress);
  }
  const apply = (change: Filters) => {
    location.hash = tradesHref({ ...filters, ...change });
  };

  function submit(event?: FormEvent) {
    event?.preventDefault();
    apply({ symbol: symbol.trim().toUpperCase() });
  }

  return (
    <form
      onSubmit={submit}
      data-testid="trade-filter-form"
      className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-6"
    >
      <div>
        <Label htmlFor="status">Status</Label>
        <Select
          id="status"
          data-testid="trade-filter-status"
          value={filters.status ?? ''}
          onChange={(event) => apply({ status: event.target.value })}
        >
          <option value="">All but voided</option>
          <option value="open">Open</option>
          <option value="closed">Closed</option>
          <option value="needs-review">Needs review</option>
          <option value="voided">Voided</option>
        </Select>
      </div>
      <div>
        <Label htmlFor="symbol">Ticker</Label>
        <Input
          id="symbol"
          data-testid="trade-filter-symbol"
          maxLength={20}
          autoCapitalize="characters"
          value={symbol}
          onChange={(event) => setSymbol(event.target.value)}
          onBlur={() => symbol.trim().toUpperCase() !== inAddress && submit()}
        />
      </div>
      <DateFilter name="from" label="Entered from" inAddress={filters.from ?? ''} apply={apply} />
      <DateFilter name="to" label="Entered to" inAddress={filters.to ?? ''} apply={apply} />
      <div>
        <Label htmlFor="direction">Direction</Label>
        <Select
          id="direction"
          data-testid="trade-filter-direction"
          value={filters.direction ?? ''}
          onChange={(event) => apply({ direction: event.target.value })}
        >
          <option value="">Both</option>
          <option value="long">Long</option>
          <option value="short">Short</option>
        </Select>
      </div>
      <div>
        <Label htmlFor="setup">Setup</Label>
        <Select
          id="setup"
          data-testid="trade-filter-setup"
          value={filters.setupId ?? ''}
          onChange={(event) => apply({ setupId: event.target.value })}
        >
          <option value="">Any</option>
          {filters.setupId && !setups.some((s) => s.id === filters.setupId) && (
            <option value={filters.setupId}>Chosen setup</option>
          )}
          {setups.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </Select>
      </div>
      <button type="submit" className="sr-only">
        Apply filters
      </button>
    </form>
  );
}
