/** How good the exits were (PERF-P1-002, D10c-4 to D10c-7): the best and worst price while
 * open and the move 10 trading days after the exit. The server works out every figure. */
import { DIRECTIONS, percent } from '@/format';
import { useLoad } from '@/useLoad';
import { CsvButton } from './CsvButton';
import { exitCsv } from './csv';
import { Provisional } from './Provisional';
import { useSummaryFilter } from './StatisticsPage';
import type { ExitAverage, ExitFigure, ExitQuality, ExitTrade } from './types';

const plus = (value: string) => (value.startsWith('-') ? value : `+${value}`);

function figure(f: ExitFigure, waitFor?: string) {
  if (f.state === 'no_data') return 'No data';
  if (f.state === 'not_yet') return waitFor ? `Not yet (${waitFor})` : 'Not yet';
  const parts = [plus(percent(f.percent))];
  if (f.r !== null) parts.push(`${f.r}R`);
  return `${f.price} (${parts.join(', ')})`;
}

function average(name: string, a: ExitAverage) {
  if (a.percent === null) return `${name}: no trades with prices.`;
  const r = a.r === null ? 'no trades with R' : `${a.r}R over ${a.withR}`;
  const trades = a.trades === 1 ? '1 trade' : `${a.trades} trades`;
  return `${name}: ${plus(percent(a.percent))} (${r}) over ${trades}.`;
}

function Row({ trade }: { trade: ExitTrade }) {
  return (
    <tr data-testid="exit-row" data-id={trade.id} className="border-b last:border-0">
      <td className="px-2 py-1 whitespace-nowrap">
        {trade.symbol}
        {trade.splitCheck && (
          <span
            className="text-warn ml-2 text-xs"
            title="A close is more than 40% from the entry: check whether the stock split."
          >
            Check: split?
          </span>
        )}
      </td>
      <td className="px-2 py-1">{DIRECTIONS[trade.direction]}</td>
      <td className="px-2 py-1 whitespace-nowrap">{trade.exitDate}</td>
      <td className="px-2 py-1">{figure(trade.best)}</td>
      <td className="px-2 py-1">{figure(trade.worst)}</td>
      <td className="px-2 py-1">{figure(trade.after, trade.afterDate)}</td>
    </tr>
  );
}

export function ExitQualityView() {
  const { path, bar } = useSummaryFilter('/api/statistics/exit-quality');
  const { data, error } = useLoad<ExitQuality>(path);
  const counts = data?.counts;
  return (
    <div className="space-y-6">
      {bar}
      {error && (
        <p data-testid="statistics-error" role="alert" className="text-loss">
          {error}
        </p>
      )}
      <Provisional state={data?.provisional} />
      {data && data.trades.length === 0 && (
        <p data-testid="exit-empty" className="text-muted-foreground">
          No closed trades for these filters.
        </p>
      )}
      {data && counts && data.trades.length > 0 && (
        <>
          <div data-testid="exit-averages" className="space-y-1 text-sm">
            <p>{average('Best while open', data.best)}</p>
            <p>{average('Worst while open', data.worst)}</p>
            <p>{average('10 trading days after the exit', data.after)}</p>
          </div>
          <p data-testid="exit-counts" className="text-muted-foreground text-xs">
            {`${counts.withData} ${counts.withData === 1 ? 'trade' : 'trades'} with prices while open. ` +
              `${counts.noData} with prices missing. ` +
              `${counts.notYet} still waiting for its 10th day.`}
          </p>
          <p className="text-muted-foreground text-xs">
            Every move is counted in the trade&apos;s favour: plus means the price went your way,
            for a short a fall. Percent is of the average entry, or of the average exit for the move
            after it. From daily prices, so the entry and exit days count their whole range. R only
            for trades with a confirmed stop.
          </p>
          <div
            className="overflow-auto rounded-md border"
            tabIndex={0}
            role="region"
            aria-label="Exit quality by trade"
          >
            <table className="w-full text-sm tabular-nums">
              <caption className="sr-only">Exit quality by trade</caption>
              <thead>
                <tr className="text-muted-foreground border-b text-left">
                  {[
                    'Symbol',
                    'Direction',
                    'Exit',
                    'Best while open',
                    'Worst while open',
                    'After 10 days',
                  ].map((name) => (
                    <th key={name} scope="col" className="px-2 py-1 font-medium whitespace-nowrap">
                      {name}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {data.trades.map((trade) => (
                  <Row key={trade.id} trade={trade} />
                ))}
              </tbody>
            </table>
          </div>
          <CsvButton
            testId="exit-quality-csv"
            name="exit-quality"
            what="exit quality by trade"
            make={() => exitCsv(data.trades)}
          />
        </>
      )}
    </div>
  );
}
