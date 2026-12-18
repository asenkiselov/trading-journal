import { cn } from '@/lib/utils';
import { easternTime } from '@/easternTime';
import { useFresh } from '@/breaks/useBreaks';
import { figure, ruleOf } from '@/breaks/names';
import { money } from '@/money';
import type { AccountRoom, Room, RoomItem } from './types';

const NAMES: Record<string, string> = {
  newTradesPerDay: 'New trades today',
  openPositions: 'Open positions',
  totalOpenRisk: 'Open risk',
  lossPerDay: 'Loss limit, day',
  lossPerWeek: 'Loss limit, week',
  lossPerMonth: 'Loss limit, month',
};
const nameOf = (rule: string) => NAMES[rule] ?? ruleOf(rule).name;

/** How much room the next new trade has (RUL-P1-001). It only says, it never blocks. */
export function RoomToday() {
  const { data, error } = useFresh<Room>('/api/rules/room');
  if (!data && !error)
    return (
      <p data-testid="room-loading" className="sr-only">
        Loading…
      </p>
    );
  if (error)
    return (
      <p role="alert" data-testid="room-error" className="text-destructive mb-4 text-sm">
        The room for today could not be loaded{data && ', so it is out of date and not shown'}.{' '}
        {error}
      </p>
    );
  if (!data?.accounts?.length) return null;
  const several = data.accounts.length > 1;
  return (
    <section data-testid="room-today" aria-labelledby="room-heading" className="mb-8 space-y-4">
      <h2 id="room-heading" className="text-muted-foreground text-sm font-medium">
        Room today
      </h2>
      {data.accounts.map((account) => (
        <Account key={`${account.broker}-${account.account}`} room={account} named={several} />
      ))}
      <p data-testid="room-basis" className="text-muted-foreground max-w-[80ch] text-sm">
        {data.syncedAt
          ? `From the journal as of the last good sync, ${easternTime(data.syncedAt)}, and what you typed in. Later executions are not counted until the next sync.`
          : 'No sync has succeeded yet: only what you typed in is counted.'}{' '}
        Size, stop, sector and bans are judged for each trade.
      </p>
    </section>
  );
}

function Account({ room, named }: { room: AccountRoom; named: boolean }) {
  return (
    <div data-testid="room-account" className="space-y-4">
      {named && (
        <h3 className="text-sm font-semibold">
          {room.broker.toUpperCase()} {room.account}
        </h3>
      )}
      <Summary room={room} />
      <ul className="bg-card divide-y rounded-md border text-sm">
        {room.items.map((item) => (
          <Item key={item.rule} item={item} />
        ))}
      </ul>
    </div>
  );
}

function Summary({ room }: { room: AccountRoom }) {
  let text;
  if (room.state === 'blocked') {
    const rules = room.items.filter((i) => i.full).map((i) => nameOf(i.rule));
    rules.push(...room.zero.map((rule) => `${nameOf(rule)} (limit 0)`));
    if (room.pauseUntil)
      rules.push(`the pause after two losses, until ${easternTime(room.pauseUntil)}`);
    text = <>A new trade now breaks: {rules.join('; ')}.</>;
  } else if (room.state === 'unknown') {
    const missing = room.missing.length ? ` Missing: ${room.missing.join('; ')}.` : '';
    text = <>Whether a new trade has room cannot be told: something is missing.{missing}</>;
  } else if (room.state === 'no_limits') {
    text = (
      <>
        No limits are set, so nothing is checked.{' '}
        <a href="#/limits" className="underline">
          Set your limits
        </a>
      </>
    );
  } else text = <>There is room for a new trade within the limits below.</>;
  return (
    <p
      data-testid="room-state"
      className={cn(
        // the screen's one bold element: can a new trade be taken now?
        'max-w-[34ch] text-2xl leading-tight font-bold tracking-tight text-balance sm:text-3xl',
        room.state === 'blocked' && 'text-loss',
        room.state === 'unknown' && 'text-open',
      )}
    >
      {text}
    </p>
  );
}

/** How full a limit is, 0 to 1, for the bar only; null when it cannot be drawn. */
function share(item: RoomItem) {
  if (item.limit === null || item.used === null) return null;
  const limit = Number(item.limit);
  const used = Number(item.used);
  if (!(limit > 0) || !Number.isFinite(used)) return item.full ? 1 : null;
  return Math.min(1, Math.max(0, used / limit));
}

function Gauge({ item }: { item: RoomItem }) {
  const part = share(item);
  if (item.limit === null) return <div className="bg-gauge-track h-2 rounded-full opacity-50" />;
  if (part === null)
    // not known: hatched, so it never reads as empty
    return (
      <div
        className="h-2 rounded-full"
        style={{
          background:
            'repeating-linear-gradient(135deg, var(--warn) 0 1.5px, var(--warn-soft) 1.5px 6px)',
        }}
      />
    );
  return (
    <div className="bg-gauge-track h-2 overflow-hidden rounded-full">
      <div
        className={cn('h-full rounded-full', item.full ? 'bg-loss' : 'bg-gauge')}
        style={{ width: `${part * 100}%` }}
      />
    </div>
  );
}

function Item({ item }: { item: RoomItem }) {
  const percent = item.unit === 'percent';
  const value = (text: string | null) => figure(text, item.unit, null);
  let main;
  if (item.limit === null) main = 'No limit set';
  else if (item.left === null) main = 'Not known';
  else
    main = `${value(item.left)} left${percent && item.leftUsd ? ` (${money(item.leftUsd)} USD)` : ''}`;
  let used;
  const atLeast = item.missing.length > 0 ? 'at least ' : '';
  if (item.used === null) used = null;
  else if (item.limit === null) used = `${atLeast}${value(item.used)} now`;
  else used = `${atLeast}${value(item.used)} of ${value(item.limit)} used`;
  return (
    <li
      data-testid="room-item"
      data-id={item.rule}
      className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-1 px-4 py-2.5 sm:grid-cols-[11rem_minmax(6rem,1fr)_9rem_10rem]"
    >
      <div className="font-medium">{nameOf(item.rule)}</div>
      <div className="col-span-2 row-start-2 sm:col-span-1 sm:row-start-auto" aria-hidden="true">
        <Gauge item={item} />
      </div>
      <div
        className={cn(
          'text-right font-semibold sm:text-left',
          item.full && 'text-loss',
          item.limit !== null && item.left === null && 'text-open',
        )}
      >
        {main}
      </div>
      <div className="text-muted-foreground col-span-2 sm:col-span-1">{used}</div>
      {item.missing.length > 0 && (
        <div className="text-muted-foreground col-span-full">
          Missing: {item.missing.join('; ')}
        </div>
      )}
    </li>
  );
}
