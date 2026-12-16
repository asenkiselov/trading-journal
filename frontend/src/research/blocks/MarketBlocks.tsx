/**
 * The drawn parts of a market update (D8bc-1, as in the mock-up). Every part is optional and is
 * drawn from data only: all text goes in as React text, never as HTML. Each number is shown as
 * signed text too, so no colour is needed to read it (D8bc-5).
 */
import type { MarketBlocks as Blocks } from '../types';

type Part<K extends keyof Blocks> = NonNullable<Blocks[K]>;

const list = <T,>(value: T[] | undefined): T[] => (Array.isArray(value) ? value : []);

/** "-1.3" → "−1.3", "0.4" → "+0.4", "0" → "0.0"; anything else as it came. */
export function signed(text: string | undefined) {
  if (typeof text !== 'string') return '—';
  const value = Number(text);
  if (!Number.isFinite(value)) return text;
  let digits = text.replace(/^[+-]/, '');
  if (!digits.includes('.')) digits += '.0';
  if (value === 0) return digits;
  return `${value > 0 ? '+' : '−'}${digits}`;
}

const tone = (text: string | undefined) => {
  const value = Number(text);
  if (!Number.isFinite(value) || value === 0) return 'text-foreground';
  return value > 0 ? 'text-gain' : 'text-loss';
};

const fill = (text: string | undefined) => {
  const value = Number(text);
  if (!Number.isFinite(value) || value === 0) return '';
  const strong = Math.abs(value) >= 1 ? ' font-semibold' : '';
  return (value > 0 ? 'bg-gain-soft text-gain' : 'bg-loss-soft text-loss') + strong;
};

const GATE_TONES = {
  RED: 'border-loss bg-loss-soft text-loss',
  YELLOW: 'border-warn bg-warn-soft text-warn',
  GREEN: 'border-gain bg-gain-soft text-gain',
};

function Gate({ gate }: { gate: Part<'gate'> }) {
  return (
    <section
      aria-label="Index gate"
      data-testid="market-gate"
      className={`flex flex-wrap items-center gap-6 rounded-xl border p-5 ${GATE_TONES[gate.status] ?? ''}`}
    >
      <div className="min-w-40">
        <p className="text-xs font-semibold tracking-wide">INDEX GATE</p>
        <p className="text-4xl leading-tight font-bold">{gate.status}</p>
        {gate.weeks != null && (
          <p className="text-sm">
            Held for {gate.weeks} week{gate.weeks === 1 ? '' : 's'}
          </p>
        )}
      </div>
      <div className="grid flex-[1_1_380px] gap-3 sm:grid-cols-2">
        {gate.toYellow && (
          <div className="bg-card text-card-foreground rounded-lg p-3 text-sm">
            <p className="text-warn font-semibold">To turn YELLOW</p>
            <p>{gate.toYellow}</p>
          </div>
        )}
        {gate.toGreen && (
          <div className="bg-card text-card-foreground rounded-lg p-3 text-sm">
            <p className="text-gain font-semibold">To turn GREEN</p>
            <p>{gate.toGreen}</p>
          </div>
        )}
      </div>
    </section>
  );
}

function Indexes({ indexes }: { indexes: Part<'indexes'> }) {
  return (
    <section
      aria-label="Indexes against their 50-day averages"
      className="grid grid-cols-[repeat(auto-fit,minmax(220px,1fr))] gap-4"
    >
      {indexes.map((index, place) => {
        const distance = Number(index.distance);
        // where the close sits against the average: the middle line, up to ±8% to the sides
        const left = Number.isFinite(distance)
          ? 50 + Math.max(-8, Math.min(8, distance)) * 6
          : null;
        return (
          <div
            key={place}
            data-testid="market-index-card"
            className="bg-card text-card-foreground space-y-2 rounded-xl border p-4"
          >
            <div className="flex items-baseline justify-between gap-2">
              <p className="text-lg font-bold">{index.symbol}</p>
              {index.distance != null && (
                <p className={`text-sm font-semibold ${tone(index.distance)}`}>
                  {signed(index.distance)}% vs 50-day
                </p>
              )}
            </div>
            <p className="text-2xl font-bold">{index.close}</p>
            {left != null && (
              <div className="bg-background relative h-2 rounded" aria-hidden="true">
                <div className="bg-muted-foreground absolute -top-1 left-1/2 h-4 w-0.5" />
                <div
                  className={`absolute -top-0.5 -ml-1.5 h-3 w-3 rounded-full ${distance < 0 ? 'bg-loss' : 'bg-gain'}`}
                  style={{ left: `${left}%` }}
                />
              </div>
            )}
            <p className="text-muted-foreground text-sm">
              50-day average {index.average50 ?? '—'}
              {index.slope && ` · average ${index.slope}`}
            </p>
          </div>
        );
      })}
    </section>
  );
}

const DISTRIBUTION_TONES = {
  NONE: 'bg-gain-soft text-gain',
  LIGHT: 'bg-warn-soft text-warn',
  HEAVY: 'bg-loss-soft text-loss',
  SEVERE: 'bg-loss-soft text-loss',
};

function State({ state }: { state: Part<'state'> }) {
  const chip = 'rounded-full px-3 py-1.5 text-sm font-semibold';
  return (
    <section aria-label="Market state" data-testid="market-state" className="flex flex-wrap gap-2">
      {state.distribution && (
        <span className={`${chip} ${DISTRIBUTION_TONES[state.distribution] ?? ''}`}>
          Distribution: {state.distribution}
          {state.distributionDays != null && ` (${state.distributionDays} days)`}
        </span>
      )}
      {state.rallyDay != null && (
        <span className={`${chip} bg-warn-soft text-warn`}>
          Rally attempt: day {state.rallyDay}
        </span>
      )}
      {state.followThrough && (
        <span className={`${chip} bg-card border`}>Follow-through day: {state.followThrough}</span>
      )}
      {state.exposure && (
        <span className={`${chip} bg-card text-long border`}>Exposure: {state.exposure}</span>
      )}
    </section>
  );
}

function Days({ days }: { days: Part<'days'> }) {
  const symbols = [...new Set(days.flatMap((day) => list(day.moves).map((m) => m.symbol)))];
  return (
    <section
      aria-labelledby="market-days-heading"
      data-testid="market-days"
      className="bg-card text-card-foreground min-w-0 flex-[999_1_520px] space-y-3 rounded-xl border p-4"
    >
      <h3 id="market-days-heading" className="text-base font-semibold">
        Day by day
      </h3>
      <div className="overflow-x-auto">
        <table className="w-full min-w-max border-separate border-spacing-0 text-sm">
          <thead>
            <tr>
              <th
                scope="col"
                className="text-muted-foreground border-b px-3 py-2 text-left font-semibold"
              >
                Day
              </th>
              {symbols.map((symbol) => (
                <th
                  key={symbol}
                  scope="col"
                  className="text-muted-foreground border-b px-3 py-2 text-right font-semibold"
                >
                  {symbol}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {days.map((day, place) => (
              <tr key={place}>
                <th scope="row" className="border-b px-3 py-2 text-left font-semibold">
                  {day.date}
                  {day.note && (
                    <span className="text-muted-foreground font-normal"> · {day.note}</span>
                  )}
                </th>
                {symbols.map((symbol) => {
                  const move = list(day.moves).find((m) => m.symbol === symbol);
                  return (
                    <td
                      key={symbol}
                      className={`border-b px-3 py-2 text-right ${fill(move?.change)}`}
                    >
                      {move ? `${signed(move.change)}%` : '—'}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

const MARK_TONES = { long: 'bg-long text-long', short: 'bg-short text-short', none: 'bg-input' };

function Sectors({ sectors }: { sectors: Part<'sectors'> }) {
  const largest = Math.max(1, ...sectors.map((s) => Math.abs(Number(s.change)) || 0));
  return (
    <section
      aria-labelledby="market-sectors-heading"
      className="bg-card text-card-foreground space-y-2 rounded-xl border p-4"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 id="market-sectors-heading" className="text-base font-semibold">
          Sectors
        </h3>
        <p className="text-muted-foreground text-sm">Long candidates in blue, short in orange</p>
      </div>
      {sectors.map((sector, place) => {
        const value = Number(sector.change) || 0;
        const width = (Math.abs(value) / largest) * 50;
        const [bar, text] = (MARK_TONES[sector.mark] ?? MARK_TONES.none).split(' ');
        return (
          <div
            key={place}
            data-testid="market-sector-row"
            className="grid grid-cols-[minmax(88px,150px)_minmax(0,1fr)_56px_44px] items-center gap-2 text-sm"
          >
            <p className="truncate" title={sector.name}>
              {sector.name}
            </p>
            <div className="bg-background relative h-4 rounded" aria-hidden="true">
              <div className="bg-muted-foreground absolute inset-y-0 left-1/2 w-px" />
              <div
                className={`absolute inset-y-0.5 rounded-sm ${bar}`}
                style={{ left: value >= 0 ? '50%' : `${50 - width}%`, width: `${width}%` }}
              />
            </div>
            <p className="text-right font-semibold">{signed(sector.change)}%</p>
            <p className={`text-xs font-semibold ${text ?? ''}`}>
              {sector.mark === 'none' ? '' : sector.mark}
            </p>
          </div>
        );
      })}
    </section>
  );
}

const IMPORTANCE_TONES = {
  high: 'bg-loss-soft text-loss',
  medium: 'border',
  low: 'text-muted-foreground border',
};

function Events({ events }: { events: Part<'events'> }) {
  return (
    <section
      aria-labelledby="market-events-heading"
      className="bg-card text-card-foreground min-w-0 flex-[1_1_300px] space-y-2 rounded-xl border p-4"
    >
      <h3 id="market-events-heading" className="text-base font-semibold">
        Coming up
      </h3>
      <ul>
        {events.map((event, place) => (
          <li
            key={place}
            data-testid="market-event"
            className="flex items-start gap-3 border-t py-2 text-sm"
          >
            <span className="text-muted-foreground w-24 flex-none font-semibold">{event.date}</span>
            <span className="flex-1">{event.what}</span>
            <span
              className={`flex-none rounded-full px-2 py-0.5 text-xs font-semibold ${IMPORTANCE_TONES[event.importance] ?? ''}`}
            >
              {event.importance}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function MarketBlocks({ blocks }: { blocks: Blocks | null }) {
  if (!blocks || typeof blocks !== 'object') return null;
  const indexes = list(blocks.indexes);
  const days = list(blocks.days);
  const sectors = list(blocks.sectors);
  const events = list(blocks.events);
  return (
    <div className="space-y-5">
      {blocks.gate?.status && <Gate gate={blocks.gate} />}
      {indexes.length > 0 && <Indexes indexes={indexes} />}
      {blocks.state && typeof blocks.state === 'object' && <State state={blocks.state} />}
      {(days.length > 0 || events.length > 0) && (
        <div className="flex flex-wrap gap-5">
          {days.length > 0 && <Days days={days} />}
          {events.length > 0 && <Events events={events} />}
        </div>
      )}
      {sectors.length > 0 && <Sectors sectors={sectors} />}
    </div>
  );
}
