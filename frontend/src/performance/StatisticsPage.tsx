/** Every trade figure with the trades it rests on, and the account figures (spec 6, PERF-P0-001 to
 * 004, 007, 009). Nothing here does arithmetic: the server works every figure out. */
import { type ReactNode, useState } from 'react';
import { Amount } from '@/Amount';
import { Button } from '@/components/ui/button';
import { cn } from '@/lib/utils';
import { Card } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Select } from '@/components/ui/select';
import { percent } from '@/format';
import { money } from '@/money';
import type { Setup } from '@/types';
import { useLoad } from '@/useLoad';
import { BreakdownsView } from './BreakdownsView';
import { EquityView } from './EquityChart';
import { ExitQualityView } from './ExitQualityView';
import { MistakesView } from './MistakesView';
import { PeriodsView } from './PeriodsView';
import { Provisional } from './Provisional';
import type { AccountFigures, RGroup, Statistics } from './types';

const NA = 'n/a';
type Filter = { from: string; to: string; setupId: string; direction: string };
const NO_FILTER: Filter = { from: '', to: '', setupId: '', direction: '' };

function address(base: string, filter: Filter) {
  const params = new URLSearchParams();
  for (const [name, value] of Object.entries(filter)) if (value) params.set(name, value);
  const text = params.toString();
  return `${base}${text ? `?${text}` : ''}`;
}

/** The summary's filters: what is typed, and the last filter that makes sense, which is loaded. */
export function useSummaryFilter(base: string) {
  const [draft, setDraft] = useState<Filter>(NO_FILTER);
  const [filter, setFilter] = useState<Filter>(NO_FILTER);
  const backwards = Boolean(draft.from && draft.to && draft.to < draft.from);
  const change = (next: Filter) => {
    setDraft(next);
    if (!(next.from && next.to && next.to < next.from)) setFilter(next);
    // a backwards range holds only the dates back; setup and direction still apply
    else setFilter((loaded) => ({ ...loaded, setupId: next.setupId, direction: next.direction }));
  };
  const setups = useLoad<{ items: Setup[] }>('/api/setups').data?.items ?? [];
  const bar = (
    <>
      <Filters filter={draft} setups={setups} set={change} />
      {backwards && (
        <p data-testid="statistics-filter-problem" role="alert" className="text-loss text-sm">
          "Closed to" is before "Closed from"; the figures below are for the last range that made
          sense.
        </p>
      )}
    </>
  );
  return { path: address(base, filter), bar };
}

const plural = (count: number, one: string, many = `${one}s`) =>
  `${count} ${count === 1 ? one : many}`;
const ratio = (value: string | null) => (value === null ? NA : `${value} : 1`);
const days = (value: string | null) => (value === null ? NA : plural(Number(value), 'day'));
const cash = (value: string | null) => (value === null ? NA : <Amount value={value} />);
const sample = (group: RGroup) => `${group.counted} of ${plural(group.of, 'trade')}`;

function Figure({ label, value, note }: { label: string; value: ReactNode; note?: string }) {
  return (
    <div data-testid="statistics-figure" className="border-r border-b px-4 py-3">
      <dt className="text-muted-foreground text-sm">{label}</dt>
      <dd className="text-xl font-semibold tracking-tight">{value}</dd>
      {note && <dd className="text-muted-foreground text-xs">{note}</dd>}
    </div>
  );
}

function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section aria-label={title} className="space-y-2">
      <h3 className="text-base font-semibold">{title}</h3>
      {/* one ruled sheet: each cell rules its right and bottom edge; the outer edge is cut off */}
      <div className="bg-card overflow-hidden rounded-md border">
        <dl className="-mr-px -mb-px grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4">{children}</dl>
      </div>
    </section>
  );
}

function Account({ account }: { account: AccountFigures }) {
  const rows: [string, ReactNode][] = [
    [
      'Initial capital',
      account.initialCapital
        ? `${money(account.initialCapital.amount)} on ${account.initialCapital.date}`
        : NA,
    ],
    ['First trade', account.firstTradeDate ?? NA],
    ['Last trade', account.lastTradeDate ?? NA],
    ['Deposits', money(account.deposits)],
    // shown as an amount taken out, so without the minus the server keeps
    ['Withdrawals', money(account.withdrawals.replace(/^-/, ''))],
    ['Net put in', money(account.netPutIn)],
    ['Trading P&L', cash(account.result)],
    ['Balance', account.value === null ? NA : money(account.value)],
    ['Return', account.return === null ? NA : percent(account.return)],
  ];
  return (
    <Card data-testid="statistics-account" className="space-y-2 p-4">
      <h3 className="text-base font-semibold">
        {account.broker} {account.account}
      </h3>
      <p className="text-muted-foreground text-xs">
        Filters do not apply to account figures. As of {account.asOf}
        {account.approximate ? '; approximate.' : '.'}
      </p>
      <dl className="grid grid-cols-1 gap-x-6 gap-y-1 text-sm sm:grid-cols-3">
        {rows.map(([label, value]) => (
          <div key={label} className="flex justify-between gap-2">
            <dt className="text-muted-foreground">{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
    </Card>
  );
}

function Filters({
  filter,
  setups,
  set,
}: {
  filter: Filter;
  setups: Setup[];
  set: (f: Filter) => void;
}) {
  const change = (name: keyof Filter) => (value: string) => set({ ...filter, [name]: value });
  return (
    <form
      className="grid grid-cols-2 gap-3 md:grid-cols-5"
      aria-label="Filters"
      onSubmit={(event) => event.preventDefault()}
    >
      {(['from', 'to'] as const).map((name) => (
        <div key={name}>
          <Label htmlFor={`statistics-${name}`}>
            {name === 'from' ? 'Closed from' : 'Closed to'}
          </Label>
          <Input
            id={`statistics-${name}`}
            type="date"
            data-testid={`statistics-filter-${name}`}
            value={filter[name]}
            onChange={(event) => {
              // a year being typed passes through 0002 and 0020; wait for a whole date
              const next = event.target.value;
              if (next === '' || /^(19|20)\d\d-/.test(next)) change(name)(next);
            }}
          />
        </div>
      ))}
      <div>
        <Label htmlFor="statistics-setup">Setup</Label>
        <Select
          id="statistics-setup"
          data-testid="statistics-filter-setup"
          value={filter.setupId}
          onChange={(event) => change('setupId')(event.target.value)}
        >
          <option value="">All setups</option>
          {setups.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </Select>
      </div>
      <div>
        <Label htmlFor="statistics-direction">Direction</Label>
        <Select
          id="statistics-direction"
          data-testid="statistics-filter-direction"
          value={filter.direction}
          onChange={(event) => change('direction')(event.target.value)}
        >
          <option value="">Long and short</option>
          <option value="long">Long</option>
          <option value="short">Short</option>
        </Select>
      </div>
      <div className="flex items-end">
        <Button
          variant="secondary"
          type="button"
          data-testid="statistics-filter-clear"
          onClick={() => set(NO_FILTER)}
        >
          Clear filters
        </Button>
      </div>
    </form>
  );
}

function SummaryView() {
  const { path, bar } = useSummaryFilter('/api/statistics');
  const { data, error } = useLoad<Statistics>(path);
  const t = data?.trades;
  const c = t?.counts;
  const left = t?.r.leftOut;
  const out = left
    ? [
        left.needsReview &&
          `${left.needsReview} ${left.needsReview === 1 ? 'needs' : 'need'} review`,
        left.estimatedStop && `${left.estimatedStop} with an estimated stop`,
      ].filter(Boolean)
    : [];

  return (
    <div className="space-y-4">
      {bar}
      {error && (
        <p data-testid="statistics-error" role="alert" className="text-loss">
          {error}
        </p>
      )}
      <Provisional state={data?.provisional} />
      {t && c && (
        <>
          {c.closed > 0 && (
            <div
              data-testid="statistics-headline"
              className="flex flex-wrap items-baseline gap-x-6 gap-y-1"
            >
              <p className="text-4xl font-bold tracking-tight">
                <Amount value={t.net} />
              </p>
              <p className="text-muted-foreground text-lg">
                net from {plural(c.closed, 'closed trade')}
              </p>
              <p className="text-lg">
                <span className="font-semibold">
                  {t.winRate === null ? NA : percent(t.winRate)}
                </span>{' '}
                <span className="text-muted-foreground">win rate</span>
              </p>
              <p className="text-lg">
                <span className="font-semibold">{cash(t.expectancy)}</span>{' '}
                <span className="text-muted-foreground">expectancy</span>
              </p>
            </div>
          )}
          {c.closed === 0 && (
            <p data-testid="statistics-empty" className="text-muted-foreground">
              No closed trades for these filters.
            </p>
          )}
          <Group title="Trades">
            <Figure label="Closed trades" value={c.closed} />
            <Figure label="Open trades" value={c.open} note="Open now; dates do not apply." />
            <Figure
              label="Wins and losses"
              value={`${c.wins} / ${c.losses}`}
              note={`${plural(c.breakEven, 'break-even trade')}`}
            />
            <Figure
              label="Net P&L"
              value={<Amount value={t.net} />}
              note={`From ${plural(c.closed, 'closed trade')}.`}
            />
          </Group>
          <Group title="Results">
            <Figure
              label="Win rate"
              value={t.winRate === null ? NA : percent(t.winRate)}
              note={`${plural(c.wins, 'win')}, ${plural(c.losses, 'loss', 'losses')}; break-even left out.`}
            />
            <Figure
              label="Average winner"
              value={cash(t.averageWinner)}
              note={plural(c.wins, 'trade')}
            />
            <Figure
              label="Average loser"
              value={cash(t.averageLoser)}
              note={plural(c.losses, 'trade')}
            />
            <Figure label="Win/loss ratio" value={ratio(t.winLossRatio)} />
            <Figure label="Biggest winner" value={cash(t.biggestWinner)} />
            <Figure label="Biggest loser" value={cash(t.biggestLoser)} />
            <Figure
              label="Expectancy"
              value={cash(t.expectancy)}
              note="Net P&L per closed trade."
            />
            <Figure
              label="Profitability"
              value={t.profitability ?? NA}
              note="Win rate × win/loss ratio; above 1 is profitable."
            />
            <Figure label="Days held, winners" value={days(t.holdDaysWinners)} />
            <Figure label="Days held, losers" value={days(t.holdDaysLosers)} />
          </Group>
          <Group title="R multiples">
            <Figure label="Average R" value={t.r.all.average ?? NA} note={sample(t.r.all)} />
            <Figure
              label="Average R, winners"
              value={t.r.winners.average ?? NA}
              note={sample(t.r.winners)}
            />
            <Figure
              label="Average R, losers"
              value={t.r.losers.average ?? NA}
              note={sample(t.r.losers)}
            />
          </Group>
          {out.length > 0 && (
            <p className="text-muted-foreground text-xs">
              Left out of R: {out.join('; ')}. Only reviewed trades with a known stop count.
            </p>
          )}
        </>
      )}
      {data && (
        <section aria-label="Accounts" className="space-y-2">
          <h3 className="text-base font-semibold">Accounts</h3>
          {data.accounts.length === 0 && (
            <p className="text-muted-foreground text-sm">No account figures yet.</p>
          )}
          {data.accounts.map((account) => (
            <Account key={`${account.broker} ${account.account}`} account={account} />
          ))}
        </section>
      )}
    </div>
  );
}

const VIEWS = {
  summary: 'Summary',
  weekly: 'Weekly',
  monthly: 'Monthly',
  equity: 'Equity',
  breakdowns: 'Breakdowns',
  mistakes: 'Mistakes',
  exits: 'Exit quality',
} as const;
type View = keyof typeof VIEWS;

export function StatisticsPage() {
  const [view, setView] = useState<View>('summary');
  return (
    <section aria-labelledby="statistics-heading" className="space-y-4">
      <h2 id="statistics-heading" className="text-2xl font-semibold tracking-tight">
        Statistics
      </h2>
      <div role="group" aria-label="View" className="flex flex-wrap gap-x-1 border-b">
        {(Object.keys(VIEWS) as View[]).map((name) => (
          <Button
            key={name}
            type="button"
            data-testid={`statistics-view-${name}`}
            variant="quiet"
            aria-pressed={view === name}
            className={cn(
              '-mb-px rounded-none border-b-2 px-3 py-2 hover:no-underline',
              view === name
                ? 'border-accent font-semibold'
                : 'text-muted-foreground hover:text-foreground border-transparent',
            )}
            onClick={() => setView(name)}
          >
            {VIEWS[name]}
          </Button>
        ))}
      </div>
      {view === 'summary' && <SummaryView />}
      {(view === 'weekly' || view === 'monthly') && <PeriodsView key={view} kind={view} />}
      {view === 'equity' && <EquityView />}
      {view === 'breakdowns' && <BreakdownsView />}
      {view === 'mistakes' && <MistakesView />}
      {view === 'exits' && <ExitQualityView />}
    </section>
  );
}
