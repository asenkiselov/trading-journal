import { Card } from '@/components/ui/card';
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
  if (!data || data.accounts.length === 0) return null;
  const several = data.accounts.length > 1;
  return (
    <section data-testid="room-today" aria-labelledby="room-heading" className="mb-4 space-y-3">
      <h2 id="room-heading" className="text-lg font-semibold">
        Room today
      </h2>
      {data.accounts.map((account) => (
        <Account key={`${account.broker}-${account.account}`} room={account} named={several} />
      ))}
      <p data-testid="room-basis" className="text-muted-foreground text-sm">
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
    <Card data-testid="room-account" className="space-y-3 p-4 text-sm">
      {named && (
        <h3 className="font-semibold">
          {room.broker.toUpperCase()} {room.account}
        </h3>
      )}
      <Summary room={room} />
      <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {room.items.map((item) => (
          <Item key={item.rule} item={item} />
        ))}
      </ul>
    </Card>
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
      className={room.state === 'blocked' ? 'text-loss font-semibold' : 'font-semibold'}
    >
      {text}
    </p>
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
    <li data-testid="room-item" data-id={item.rule} className="space-y-0.5">
      <div className="text-muted-foreground">{nameOf(item.rule)}</div>
      <div className={item.full ? 'text-loss font-semibold' : 'font-semibold'}>{main}</div>
      {used && <div>{used}</div>}
      {item.missing.length > 0 && (
        <div className="text-muted-foreground">Missing: {item.missing.join('; ')}</div>
      )}
    </li>
  );
}
