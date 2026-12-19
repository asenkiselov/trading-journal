/** Groups of closed trades as the server sends them (PERF-P0-011, 012); nothing is worked out here. */
import { type ReactNode, useId } from 'react';
import { Amount } from '@/Amount';
import { percent } from '@/format';
import { CsvButton } from './CsvButton';
import { groupCsv } from './csv';
import type { GroupRow } from './types';

const NA = 'n/a';
const HEADS = [
  'Group',
  'Trades',
  'Wins / losses',
  'Win rate',
  'Net P&L',
  'Expectancy',
  'Average R',
];

export function GroupTable({
  title,
  rows,
  rowId,
  name = (row) => row.label,
  csv,
  children,
}: {
  title: string;
  rows: GroupRow[];
  rowId: string;
  name?: (row: GroupRow) => string;
  /** a Download CSV button: its test id, which table (data-id) and the file name */
  csv?: { testId: string; id: string; name: string };
  children?: ReactNode;
}) {
  const heading = useId();
  return (
    <section aria-labelledby={heading} className="space-y-2">
      <h3 id={heading} className="text-base font-semibold">
        {title}
      </h3>
      {children}
      <div
        className="bg-card overflow-x-auto rounded-md border"
        role="region"
        aria-label={`${title} table`}
        tabIndex={0}
      >
        <table className="w-full text-sm tabular-nums [&_td:not(:first-child)]:text-right [&_th:not(:first-child)]:text-right">
          <caption className="sr-only">{title}</caption>
          <thead>
            <tr className="text-muted-foreground border-b text-left">
              {HEADS.map((head) => (
                <th key={head} scope="col" className="px-2 py-1 font-medium whitespace-nowrap">
                  {head}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={String(row.key)} data-testid={rowId} className="border-b last:border-0">
                <td className="px-2 py-1">
                  {name(row)}
                  {row.small && (
                    <span data-testid="group-small" className="text-muted-foreground ml-2 text-xs">
                      small sample
                    </span>
                  )}
                </td>
                <td className="px-2 py-1">{row.trades}</td>
                <td className="px-2 py-1 whitespace-nowrap">{`${row.wins} / ${row.losses}`}</td>
                <td className="px-2 py-1">{row.winRate === null ? NA : percent(row.winRate)}</td>
                <td className="px-2 py-1">
                  <Amount value={row.net} />
                </td>
                <td className="px-2 py-1">
                  {row.expectancy === null ? NA : <Amount value={row.expectancy} />}
                </td>
                <td className="px-2 py-1 whitespace-nowrap">
                  {`${row.averageR.average ?? NA} (${row.averageR.counted} of ${row.averageR.of})`}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {csv && (
        <CsvButton
          testId={csv.testId}
          id={csv.id}
          name={csv.name}
          what={title}
          make={() => groupCsv(rows, name)}
        />
      )}
    </section>
  );
}
